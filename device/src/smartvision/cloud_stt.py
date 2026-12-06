"""Opt-in specialized Gemini Developer API speech recognition."""

import asyncio
import base64
import io
import time
import wave
from collections.abc import AsyncIterator, Callable
from contextlib import AsyncExitStack, aclosing

import numpy as np
from google import genai
from google.genai import errors, types
from websockets.exceptions import WebSocketException

from .audio import SAMPLE_RATE, Audio
from .config import Settings
from .errors import SpeechError
from .language import visible_language
from .stt import SpeechRecognizer, StreamingSpeechRecognizer, Transcript, prepare_audio

LANGUAGE_CODES = {"ru": "ru-RU", "en": "en-US", "kk": "kk-KZ"}
FRAME_SAMPLES = 1600


def pcm_bytes(samples: np.ndarray) -> bytes:
    return np.rint(np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()


def wav_bytes(audio: Audio) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as target:
        target.setparams((1, 2, audio.rate, 0, "NONE", "not compressed"))
        target.writeframes(pcm_bytes(audio.samples))
    return buffer.getvalue()


def language_hint(settings: Settings) -> list[str]:
    language = settings.speech_language
    return (
        list(LANGUAGE_CODES.values())
        if language == "auto"
        else [LANGUAGE_CODES.get(language, language)]
    )


def transcript_language(text: str, code: str | None, settings: Settings) -> tuple[str, str]:
    if code:
        return code.split("-")[0].lower(), "engine"
    if settings.speech_language != "auto":
        return settings.speech_language, "selection"
    language = visible_language(text)
    return (language, "script") if language else (settings.default_language, "default")


class CloudSTT(SpeechRecognizer):
    def __init__(self, settings: Settings, client_factory=genai.Client) -> None:
        self.settings = settings
        self.client_factory = client_factory
        self._opening: asyncio.Task | None = None
        self._transfers = 0
        self._audio_frames = 0

    def transfer_usage(self) -> tuple[int, float]:
        return self._transfers, self._audio_frames / SAMPLE_RATE

    def _check_access(self) -> str:
        if not self.settings.allow_cloud_audio:
            raise SpeechError(
                "Cloud audio is disabled. Enable SMARTVISION_ALLOW_CLOUD_AUDIO explicitly."
            )
        secret = self.settings.gemini_api_key
        key = secret.get_secret_value().strip() if secret else ""
        if not key:
            raise SpeechError("Cloud STT needs GEMINI_API_KEY in the local configuration.")
        return key

    def _open(self, key):
        return self.client_factory(
            api_key=key,
            vertexai=False,
            http_options=types.HttpOptions(
                api_version="v1beta",
                base_url="https://generativelanguage.googleapis.com/",
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    async def client(self):
        key = self._check_access()
        if self._opening is None:
            self._opening = asyncio.create_task(asyncio.to_thread(self._open, key))
        opening = self._opening
        try:
            return await asyncio.shield(opening)
        except Exception:  # noqa: BLE001 - Do not expose SDK credentials or transport diagnostics.
            if self._opening is opening:
                self._opening = None
            raise SpeechError("Could not initialize the cloud speech client.") from None

    async def warm_up(self) -> None:
        self._check_access()

    async def close(self) -> None:
        task, self._opening = self._opening, None
        if task is None:
            return
        try:
            client = await asyncio.shield(task)
            try:
                await client.aio.aclose()
            finally:
                client.close()
        except Exception:  # noqa: BLE001 - SDK cleanup never exposes connection metadata.
            return

    def vocabulary(self) -> list[str]:
        return list(
            dict.fromkeys(
                word.strip() for word in self.settings.stt_vocabulary.split("|") if word.strip()
            )
        )[:12]

    @staticmethod
    def failure(exc: Exception) -> SpeechError:
        if isinstance(exc, TimeoutError):
            return SpeechError("Cloud speech recognition timed out.")
        if isinstance(exc, errors.APIError):
            if exc.code == 429:
                return SpeechError("The Gemini project speech quota was reached.")
            if exc.code in {401, 403}:
                return SpeechError(
                    "Gemini denied access to the speech model. Check the key and project."
                )
            if exc.code in {400, 404}:
                return SpeechError(
                    "The configured Gemini speech model or parameters were rejected."
                )
            if exc.code >= 500:
                return SpeechError("The Gemini speech service is temporarily unavailable.")
        if isinstance(exc, WebSocketException):
            return SpeechError("The Gemini Live speech connection closed or was rejected.")
        return SpeechError("The cloud speech request could not be completed.")


class GeminiBatchSTT(CloudSTT):
    async def transcribe(self, audio: Audio) -> Transcript:
        self._check_access()
        started = time.perf_counter()
        prepared = await asyncio.to_thread(prepare_audio, audio)
        seconds = len(prepared.normalized.samples) / SAMPLE_RATE
        model = self.settings.gemini_stt_model
        if not seconds:
            return Transcript("", self.settings.default_language, provider="gemini", model=model)
        if seconds > self.settings.max_record_seconds + 1:
            raise SpeechError("The speech recording exceeds the configured maximum duration.")
        config: dict = {
            "mode": {"type": "verbatim"},
            "language_codes": language_hint(self.settings),
        }
        if vocab := self.vocabulary():
            config["custom_vocabulary"] = vocab
        try:
            async with asyncio.timeout(self.settings.stt_timeout):
                client = await self.client()
                self._transfers += 1
                self._audio_frames += len(prepared.normalized.samples)
                response = await client.aio.interactions.create(
                    model=model,
                    input=[
                        {
                            "type": "audio",
                            "mime_type": "audio/wav",
                            "data": base64.b64encode(wav_bytes(prepared.normalized)).decode(
                                "ascii"
                            ),
                        }
                    ],
                    generation_config={"transcription_config": config},
                    store=False,
                    automatic_continuation=False,
                )
        except SpeechError:
            raise
        except Exception as exc:  # noqa: BLE001 - SDK exceptions can contain a request body.
            raise self.failure(exc) from None
        transcript = getattr(response, "output_text", None)
        if getattr(response, "status", None) != "completed" or not isinstance(transcript, str):
            raise SpeechError("Gemini did not return a complete transcript.")
        text = transcript.strip()
        if not text:
            raise SpeechError("Gemini returned an empty transcript.")
        language, source = transcript_language(text, None, self.settings)
        return Transcript(
            text,
            language,
            provider="gemini",
            model=model,
            audio_seconds=seconds,
            cloud_requests=1,
            latency_ms=(time.perf_counter() - started) * 1000,
            language_source=source,
        )


class PCMStream:
    def __init__(self, rate: int) -> None:
        import av

        if rate <= 0:
            raise SpeechError("Invalid microphone sample rate.")
        self.av = av
        self.rate = rate
        self.converter = av.AudioResampler(format="fltp", layout="mono", rate=SAMPLE_RATE)
        self.pending = bytearray()

    def push(self, audio: Audio | None) -> list[bytes]:
        frame = None
        if audio is not None:
            data = np.asarray(audio.samples, dtype=np.float32)
            if audio.rate != self.rate or data.ndim != 1 or not np.isfinite(data).all():
                raise SpeechError(
                    "Streaming requires finite, ordered mono audio at one sample rate."
                )
            if not data.size:
                return []
            frame = self.av.AudioFrame.from_ndarray(data[None].copy(), format="fltp", layout="mono")
            frame.sample_rate = self.rate
        for chunk in self.converter.resample(frame):
            self.pending.extend(pcm_bytes(chunk.to_ndarray().ravel()))
        chunk_bytes = FRAME_SAMPLES * 2
        complete = len(self.pending) // chunk_bytes * chunk_bytes if frame else len(self.pending)
        chunks = [
            bytes(self.pending[i : min(complete, i + chunk_bytes)])
            for i in range(0, complete, chunk_bytes)
        ]
        del self.pending[:complete]
        return chunks


class GeminiLiveSTT(CloudSTT, StreamingSpeechRecognizer):
    async def transcribe(self, audio: Audio) -> Transcript:
        async def blocks():
            size = max(1, audio.rate // 10)
            for offset in range(0, len(audio.samples), size):
                yield Audio(audio.samples[offset : offset + size], audio.rate)

        return await self.transcribe_stream(blocks(), lambda _: None)

    async def transcribe_stream(
        self, frames: AsyncIterator[Audio], on_partial: Callable[[str], None]
    ) -> Transcript:
        self._check_access()
        model = self.settings.gemini_streaming_stt_model
        async with aclosing(frames):
            first = await anext(frames, None)
            if first is None:
                return Transcript(
                    "", self.settings.default_language, provider="gemini-live", model=model
                )
            started = time.perf_counter()
            config = types.LiveConnectConfig(
                response_modalities=["TEXT"],
                realtime_input_config=types.RealtimeInputConfig(
                    automatic_activity_detection=types.AutomaticActivityDetection(disabled=True)
                ),
                input_audio_transcription=types.AudioTranscriptionConfig(
                    mode="VERBATIM",
                    language_codes=language_hint(self.settings),
                    custom_vocabulary=self.vocabulary() or None,
                ),
            )
            try:
                async with AsyncExitStack() as stack:
                    async with asyncio.timeout(self.settings.stt_connect_timeout):
                        client = await self.client()
                        self._transfers += 1
                        session = await stack.enter_async_context(
                            client.aio.live.connect(model=model, config=config)
                        )
                    return await self._turn(session, model, first, frames, on_partial, started)
            except SpeechError:
                raise
            except Exception as exc:  # noqa: BLE001 - Strip SDK/transport details from user output.
                raise self.failure(exc) from None

    async def _turn(self, session, model, first, frames, on_partial, started) -> Transcript:
        pcm = PCMStream(first.rate)
        sent = 0
        ended_at = None
        first_partial = None

        async def send(audio):
            nonlocal sent
            for chunk in pcm.push(audio):
                sent += len(chunk) // 2
                if sent > SAMPLE_RATE * (self.settings.max_record_seconds + 1):
                    raise SpeechError("The streamed audio exceeds the configured maximum duration.")
                async with asyncio.timeout(self.settings.stt_connect_timeout):
                    await session.send_realtime_input(
                        audio=types.Blob(data=chunk, mime_type="audio/pcm;rate=16000")
                    )
                    self._audio_frames += len(chunk) // 2

        async def transmit():
            nonlocal ended_at
            async with asyncio.timeout(self.settings.stt_connect_timeout):
                await session.send_realtime_input(activity_start=types.ActivityStart())
            await send(first)
            async for audio in frames:
                await send(audio)
            await send(None)
            ended_at = time.perf_counter()
            async with asyncio.timeout(self.settings.stt_connect_timeout):
                await session.send_realtime_input(activity_end=types.ActivityEnd())

        async def receive():
            nonlocal first_partial
            pieces = []
            last_key = None
            language_code = None
            previous_preview = ""
            async for event in session.receive():
                content = event.server_content
                if not content:
                    continue
                if content.interrupted:
                    raise SpeechError("Gemini Live interrupted speech recognition.")
                partial = content.interim_input_transcription
                if partial and partial.text and partial.text != previous_preview:
                    if first_partial is None:
                        first_partial = time.perf_counter()
                    previous_preview = partial.text
                    on_partial(partial.text)
                final = content.input_transcription
                if final and final.text and final.finished is not False:
                    key = (final.text, final.start_offset, final.end_offset)
                    if key != last_key:
                        pieces.append(final.text.strip())
                        last_key = key
                        language_code = final.language_code or language_code
                if content.generation_complete or content.turn_complete:
                    if ended_at is None:
                        raise SpeechError("Gemini Live ended before local capture completed.")
                    text = " ".join(filter(None, pieces))
                    if not text:
                        raise SpeechError("Gemini Live returned no final transcript.")
                    return text, language_code
            raise SpeechError("Gemini Live closed without a final transcript.")

        sender = asyncio.create_task(transmit())
        receiver = asyncio.create_task(receive())
        try:
            await asyncio.wait({sender, receiver}, return_when=asyncio.FIRST_COMPLETED)
            if receiver.done():
                receiver.result()
            await sender
            async with asyncio.timeout(self.settings.stt_timeout):
                text, code = await receiver
        finally:
            for task in (sender, receiver):
                task.cancel()
            await asyncio.gather(sender, receiver, return_exceptions=True)
        now = time.perf_counter()
        language, source = transcript_language(text, code, self.settings)
        return Transcript(
            text,
            language,
            provider="gemini-live",
            model=model,
            audio_seconds=sent / SAMPLE_RATE,
            cloud_requests=1,
            latency_ms=(now - started) * 1000,
            first_partial_ms=(first_partial - started) * 1000 if first_partial else None,
            finalization_ms=(now - ended_at) * 1000,
            language_source=source,
        )
