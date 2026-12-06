"""Speech recognition contracts and shared audio preparation."""

import asyncio
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from queue import Empty, Full, Queue
from threading import Event

import numpy as np

from .audio import SAMPLE_RATE, Audio, resample
from .config import Settings
from .errors import SpeechError


@dataclass(frozen=True)
class Transcript:
    text: str
    language: str
    language_probability: float | None = None
    provider: str = "whisper"
    model: str = ""
    audio_seconds: float = 0
    cloud_requests: int = 0
    latency_ms: float | None = None
    first_partial_ms: float | None = None
    finalization_ms: float | None = None
    language_source: str = "engine"


@dataclass(frozen=True)
class PreparedAudio:
    resampled: Audio
    normalized: Audio
    gain: float


def prepare_audio(audio: Audio, max_gain: float = 1) -> PreparedAudio:
    samples = np.asarray(audio.samples, dtype=np.float32)
    if samples.ndim != 1 or audio.rate <= 0 or not np.isfinite(samples).all():
        raise SpeechError("Recognition requires finite mono audio and a valid sample rate.")
    converted = resample(Audio(samples, audio.rate), SAMPLE_RATE)
    if not converted.samples.size:
        return PreparedAudio(converted, converted, 1)
    centered = converted.samples - converted.samples.mean()
    gain = 1.0
    if max_gain > 1:
        level = float(np.quantile(np.abs(centered), 0.995))
        if level:
            gain = max(1.0, min(max_gain, 0.4 / level))
    return PreparedAudio(converted, Audio(np.clip(centered * gain, -1, 1), SAMPLE_RATE), gain)


class SpeechRecognizer:
    def transfer_usage(self) -> tuple[int, float]:
        return 0, 0.0

    async def warm_up(self) -> None:
        pass

    async def transcribe(self, audio: Audio) -> Transcript:
        raise NotImplementedError

    async def close(self) -> None:
        pass


class StreamingSpeechRecognizer(SpeechRecognizer):
    async def transcribe_stream(
        self, frames: AsyncIterator[Audio], on_partial: Callable[[str], None]
    ) -> Transcript:
        raise NotImplementedError


class AudioFeed:
    """One capture worker, one async consumer, bounded without blocking PortAudio."""

    def __init__(self, blocks: int = 192) -> None:
        self.queue: Queue[Audio] = Queue(maxsize=blocks)
        self.done = Event()
        self.dropped = Event()

    def push(self, audio: Audio) -> None:
        if self.done.is_set() or self.dropped.is_set():
            return
        try:
            self.queue.put_nowait(audio)
        except Full:
            self.dropped.set()

    def finish(self) -> None:
        self.done.set()

    def abort(self) -> None:
        self.dropped.set()
        self.done.set()

    async def frames(self) -> AsyncIterator[Audio]:
        while True:
            if self.dropped.is_set():
                raise SpeechError("Streaming audio could not keep up with the microphone.")
            try:
                audio = self.queue.get_nowait()
            except Empty:
                if self.done.is_set():
                    return
                await asyncio.sleep(0.01)
            else:
                yield audio


def make_recognizers(settings: Settings, trace=None):
    from .speech import FasterWhisper

    local = FasterWhisper(settings, trace)
    wake_settings = settings.model_copy(
        update={"whisper_model": settings.whisper_wake_model or settings.whisper_model}
    )
    wake = (
        local
        if wake_settings.whisper_model == settings.whisper_model
        else FasterWhisper(wake_settings, trace)
    )
    if settings.stt_provider == "whisper":
        return local, wake, None
    if not settings.allow_cloud_audio:
        raise SpeechError(
            "Cloud STT requires explicit consent. Enable SMARTVISION_ALLOW_CLOUD_AUDIO."
        )
    from .cloud_stt import GeminiBatchSTT, GeminiLiveSTT

    provider = GeminiBatchSTT if settings.stt_provider == "gemini" else GeminiLiveSTT
    return provider(settings), wake, local if settings.stt_fallback else None
