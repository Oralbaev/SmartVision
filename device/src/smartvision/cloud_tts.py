import asyncio
import base64
import binascii
import time

import numpy as np

from .audio import Audio
from .config import Settings
from .errors import SpeechError

MODEL = "gemini-3.8-flash-lite-tts"
LANGUAGES = {"kk": "Kazakh", "ru": "Russian", "en": "English"}
SAMPLE_RATE = 24000
MAX_PCM_BYTES = 180 * SAMPLE_RATE * 2


class GeminiSpeech:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = None
        self.latency_ms = 0.0

    async def synthesize(self, text: str, language: str) -> Audio:
        from google import genai

        key = self.settings.gemini_api_key
        if not key or language not in LANGUAGES:
            raise SpeechError("Gemini TTS has no API key or does not support this language.")
        started = time.perf_counter()
        try:
            if self.client is None:
                self.client = genai.Client(
                    api_key=key.get_secret_value(),
                    vertexai=False,
                    http_options={"api_version": "v1beta", "retry_options": {"attempts": 1}},
                )
            async with asyncio.timeout(self.settings.tts_timeout):
                response = await self.client.aio.interactions.create(
                    model=MODEL,
                    input=[
                        {
                            "type": "user_input",
                            "content": [{"type": "text", "text": text}],
                        }
                    ],
                    store=False,
                    automatic_continuation=False,
                    response_format={
                        "type": "audio",
                        "mime_type": "audio/l16",
                        "sample_rate": SAMPLE_RATE,
                    },
                    generation_config={
                        "speech_config": [{"voice": self.settings.gemini_tts_voice}]
                    },
                )
        except TimeoutError as exc:
            raise SpeechError("Gemini TTS timed out.") from exc
        except Exception as exc:
            status = getattr(exc, "code", None)
            label = f" (HTTP {status})" if isinstance(status, int) else ""
            raise SpeechError(f"Gemini TTS request failed{label}.") from exc
        finally:
            self.latency_ms = (time.perf_counter() - started) * 1000
        data = response.output_audio
        if not data or not data.data:
            raise SpeechError("Gemini TTS returned no audio.")
        mime = (data.mime_type or "").lower().replace(" ", "")
        if mime.split(";")[0] != "audio/l16":
            raise SpeechError("Gemini TTS returned an unexpected audio format.")
        if len(data.data) > (MAX_PCM_BYTES + 2) // 3 * 4:
            raise SpeechError("Gemini TTS audio exceeded the duration limit.")
        try:
            buffer = base64.b64decode(data.data, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise SpeechError("Gemini TTS returned invalid audio.") from exc
        if not buffer or len(buffer) % 2:
            raise SpeechError("Gemini TTS returned no complete PCM audio.")
        return Audio(np.frombuffer(buffer, dtype="<i2").astype(np.float32) / 32768, SAMPLE_RATE)

    async def close(self) -> None:
        if self.client is not None:
            client, self.client = self.client, None
            try:
                await client.aio.aclose()
            finally:
                client.close()
