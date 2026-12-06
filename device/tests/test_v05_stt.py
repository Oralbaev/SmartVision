import asyncio
import base64
import io
import wave
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import numpy as np
import pytest
from google.genai import types

from smartvision.audio import Audio
from smartvision.cloud_stt import GeminiBatchSTT, GeminiLiveSTT, PCMStream
from smartvision.config import Settings
from smartvision.errors import SpeechError
from smartvision.stt import AudioFeed, make_recognizers, prepare_audio

TEST_KEY = "private-fake-credential"


def signal(rate=16000, seconds=0.5):
    x = np.arange(round(rate * seconds))
    return Audio(np.float32(0.02 * np.sin(2 * np.pi * 310 * x / rate)), rate)


def client_factory():
    client = Mock()
    client.aio.aclose = AsyncMock()
    return client, Mock(return_value=client)


@pytest.mark.parametrize("provider", ["gemini", "gemini-live"])
async def test_cloud_needs_consent_for_factory_and_direct_use(provider):
    with pytest.raises(SpeechError, match="explicit consent"):
        make_recognizers(Settings(stt_provider=provider))
    _, factory = client_factory()
    recognizer = GeminiBatchSTT(Settings(gemini_api_key=TEST_KEY), factory)
    with pytest.raises(SpeechError, match="Cloud audio is disabled"):
        await recognizer.transcribe(signal())
    factory.assert_not_called()


async def test_missing_key_is_caught_before_audio_encoding():
    _, factory = client_factory()
    recognizer = GeminiBatchSTT(Settings(allow_cloud_audio=True), factory)
    with pytest.raises(SpeechError, match="GEMINI_API_KEY"):
        await recognizer.transcribe(signal())
    factory.assert_not_called()


async def test_batch_sends_only_inline_pcm_wav_and_verbatim_mode():
    client, factory = client_factory()
    client.aio.interactions.create = AsyncMock(
        return_value=SimpleNamespace(status="completed", output_text="Не меняй громкость.")
    )
    recognizer = GeminiBatchSTT(
        Settings(
            allow_cloud_audio=True,
            gemini_api_key=TEST_KEY,
            speech_language="ru",
            stt_vocabulary="Алматы|Астана|Алматы",
        ),
        factory,
    )
    try:
        result = await recognizer.transcribe(signal(48000))
        assert result.text == "Не меняй громкость." and result.language_source == "selection"
        assert result.provider == "gemini" and result.cloud_requests == 1
        request = client.aio.interactions.create.await_args.kwargs
        assert request["store"] is False
        assert request["generation_config"]["transcription_config"] == {
            "mode": {"type": "verbatim"},
            "language_codes": ["ru-RU"],
            "custom_vocabulary": ["Алматы", "Астана"],
        }
        assert len(request["input"]) == 1 and request["input"][0]["type"] == "audio"
        with wave.open(io.BytesIO(base64.b64decode(request["input"][0]["data"]))) as wav:
            assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (16000, 1, 2)
            assert wav.getnframes() == 8000
        client.aio.interactions.create.side_effect = RuntimeError(TEST_KEY)
        with pytest.raises(SpeechError) as failure:
            await recognizer.transcribe(signal())
        assert TEST_KEY not in str(failure.value)
        factory.assert_called_once()
    finally:
        await recognizer.close()
    client.aio.aclose.assert_awaited_once()


class LiveSession:
    def __init__(self, incomplete=False):
        self.closed = asyncio.Event()
        self.sent = []
        self.messages = asyncio.Queue()
        self.incomplete = incomplete

    async def send_realtime_input(self, **payload):
        self.sent.append(payload)
        if "activity_start" in payload:
            await self.messages.put({"interim_input_transcription": {"text": "Таймер на две"}})
        if "activity_end" in payload and not self.incomplete:
            await self.messages.put({"input_transcription": {"text": "Таймер на двадцать"}})
            await self.messages.put({"input_transcription": {"text": "Таймер на двадцать"}})
            await self.messages.put(
                {
                    "input_transcription": {
                        "text": "секунд.",
                        "finished": True,
                        "language_code": "ru-RU",
                    }
                }
            )
            await self.messages.put({"generation_complete": True})

    async def receive(self):
        while not self.closed.is_set():
            yield types.LiveServerMessage(server_content=await self.messages.get())


async def test_live_interim_is_display_only_and_final_is_deduplicated_and_complete():
    client, factory = client_factory()
    sessions = []

    @asynccontextmanager
    async def connect(**options):
        assert options["config"].input_audio_transcription.mode == "VERBATIM"
        session = LiveSession()
        sessions.append(session)
        try:
            yield session
        finally:
            session.closed.set()

    client.aio.live.connect = connect
    recognizer = GeminiLiveSTT(Settings(allow_cloud_audio=True, gemini_api_key=TEST_KEY), factory)
    feed = AudioFeed()
    preview = []
    task = asyncio.create_task(recognizer.transcribe_stream(feed.frames(), preview.append))
    await asyncio.sleep(0.03)
    factory.assert_not_called()
    feed.push(signal(48000, 0.2))
    async with asyncio.timeout(2):
        while not preview:
            await asyncio.sleep(0.01)
    assert not task.done()
    feed.push(signal(48000, 0.35))
    feed.finish()
    result = await task
    assert preview == ["Таймер на две"]
    assert result.text == "Таймер на двадцать секунд."
    assert result.language == "ru" and result.language_source == "engine"
    assert result.audio_seconds == pytest.approx(0.55, abs=0.002)
    assert result.finalization_ms >= 0
    first = sessions[0]
    assert first.closed.is_set()
    assert "activity_start" in first.sent[0] and "activity_end" in first.sent[-1]
    assert all("audio/pcm;rate=16000" == item["audio"].mime_type for item in first.sent[1:-1])
    assert (await recognizer.transcribe(signal())).text == result.text
    assert len(sessions) == 2
    factory.assert_called_once()
    await recognizer.close()


async def test_stream_cancellation_closes_session_and_next_session_can_open():
    client, factory = client_factory()
    sessions = []

    @asynccontextmanager
    async def connect(**_options):
        session = LiveSession(incomplete=not sessions)
        sessions.append(session)
        try:
            yield session
        finally:
            session.closed.set()

    client.aio.live.connect = connect
    recognizer = GeminiLiveSTT(Settings(allow_cloud_audio=True, gemini_api_key=TEST_KEY), factory)
    task = asyncio.create_task(recognizer.transcribe(signal()))
    async with asyncio.timeout(2):
        while not sessions or len(sessions[0].sent) < 2:
            await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert sessions[0].closed.is_set()
    assert (await recognizer.transcribe(signal())).text.endswith("секунд.")
    assert sessions[1].closed.is_set()
    await recognizer.close()


async def test_feed_overflow_rejects_the_incomplete_stream():
    feed = AudioFeed(blocks=1)
    feed.push(signal())
    feed.push(signal())
    frame_iterator = feed.frames()
    with pytest.raises(SpeechError, match="keep up"):
        await anext(frame_iterator)


def test_formats_and_normalization_are_measurable():
    audio = signal(44100)
    prepared = prepare_audio(audio, 12)
    assert prepared.gain > 1
    assert prepared.normalized.rate == 16000 and len(prepared.normalized.samples) == 8000
    assert np.max(np.abs(prepared.normalized.samples)) > np.max(np.abs(prepared.resampled.samples))
    with pytest.raises(SpeechError, match="finite mono"):
        prepare_audio(Audio(np.zeros((400, 2)), 16000))
    with pytest.raises(SpeechError, match="finite mono"):
        prepare_audio(Audio(np.asarray([float("nan")]), 16000))
    source = PCMStream(44100)
    with pytest.raises(SpeechError, match="one sample rate"):
        source.push(signal(48000))
