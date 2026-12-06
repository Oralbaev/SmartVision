from collections import deque
from dataclasses import dataclass
from enum import StrEnum
from queue import Full, Queue
from time import perf_counter

import numpy as np


class CaptureEnd(StrEnum):
    FIXED_DURATION = "fixed_duration"
    NO_SPEECH = "speech_start_timeout"
    SILENCE = "end_of_speech_silence"
    MAX_DURATION = "maximum_recording_duration"
    STREAM_STALLED = "input_stream_stalled"
    DEADLINE = "capture_deadline"


# The observed quiet-device floor was about 0.00023–0.00028 RMS.
# Suppression can reduce it to zero between frames.
NOISE_FLOOR = 0.00012
SPEECH_START_RMS = 0.00045
SPEECH_END_RMS = 0.00030
RESUME_SECONDS = 0.06


@dataclass(frozen=True)
class InputBlock:
    samples: np.ndarray
    end_at: float


class InputQueue:
    """Own a copy of each callback buffer and account for any frames lost."""

    def __init__(self, capacity: int = 64, *, rate: int = 16000) -> None:
        self.rate = rate
        self.blocks: Queue[InputBlock] = Queue(maxsize=capacity)
        self.overflow_events = 0
        self.dropped_frames = 0

    def callback(self, data, frames, timing, status) -> None:
        self.overflow_events += int(status.input_overflow)
        adc = timing.inputBufferAdcTime if timing else 0
        delay = timing.currentTime - adc - frames / self.rate if adc else 0
        at = perf_counter() - max(0, delay)
        try:
            self.blocks.put_nowait(InputBlock(data.copy(), at))
        except Full:
            self.dropped_frames += frames


class FrameWindow:
    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.frames = 0
        self.blocks: deque[np.ndarray] = deque()

    def append(self, block: np.ndarray) -> None:
        self.blocks.append(block)
        self.frames += len(block)
        while self.frames > self.limit:
            excess = self.frames - self.limit
            oldest = self.blocks.popleft()
            if excess < len(oldest):
                self.blocks.appendleft(oldest[excess:])
            self.frames -= min(excess, len(oldest))


@dataclass(frozen=True)
class VoiceCapture:
    start_timeout: float
    end_silence: float
    pre_roll: float
    minimum_rms: float | None
    minimum_speech: float = 0.18
    short_silence: float | None = None
    long_silence: float | None = None


class EnergyVad:
    """Track energy above the recent noise floor independently for each input channel."""

    def __init__(self, rate: int, voice: VoiceCapture) -> None:
        self.start_rms = max(SPEECH_START_RMS, voice.minimum_rms or 0)
        self.end_rms = max(SPEECH_END_RMS, self.start_rms * (2 / 3))
        self.calibration_frames = round(0.15 * rate)
        self.attack_frames = round(voice.minimum_speech * rate)
        self.background: deque[np.ndarray] = deque(maxlen=20)
        self.frames = 0
        self.above_threshold = np.empty(0, dtype=int)
        self.noise = np.empty(0)
        self.highest_rms = np.empty(0)
        self.peak = np.empty(0)
        self.started = False
        self.channel = 0

    def seed_background(self, noise: np.ndarray) -> None:
        self.noise = np.maximum(NOISE_FLOOR, noise)
        self.above_threshold = np.zeros_like(noise, dtype=int)
        self.background.extend([self.noise.copy()] * 5)

    def push(self, block: np.ndarray) -> bool:
        centered = block - block.mean(axis=0)
        rms = np.sqrt(np.mean(centered**2, axis=0, dtype=np.float64))
        peak = np.max(np.abs(centered), axis=0)
        self.highest_rms = np.maximum(self.highest_rms, rms) if self.highest_rms.size else rms
        self.peak = np.maximum(self.peak, peak) if self.peak.size else peak
        if self.started:
            noise = self.noise[self.channel]
            level = rms[self.channel]
            sustain = max(self.end_rms, noise * 1.6)
            if level > sustain:
                return True
            # Adapt slowly on quiet frames without training on digital zero or speech.
            if noise * 0.5 <= level < sustain:
                self.noise[self.channel] = max(NOISE_FLOOR, 0.98 * noise + 0.02 * level)
            return False
        self.frames += len(block)
        if not self.background:
            self.above_threshold = np.zeros_like(rms, dtype=int)
            self.background.append(rms)
            return False
        if self.frames <= self.calibration_frames and np.all(rms <= self.start_rms):
            self.background.append(rms)
            return False
        self.noise = np.maximum(NOISE_FLOOR, np.quantile(self.background, 0.25, axis=0))
        threshold = np.maximum(self.start_rms, self.noise * 2.5)
        strength = rms / threshold
        self.above_threshold = np.where(rms > threshold, self.above_threshold + len(block), 0)
        confirmed = self.above_threshold >= self.attack_frames
        if np.any(confirmed):
            self.started = True
            self.channel = int(np.argmax(np.where(confirmed, strength, 0)))
            return True
        # Let a changed background replace the old noise estimate while waiting.
        self.background.append(rms)
        return False


class CaptureBuffer:
    """Endpoint a stream using frames, independent of callback scheduling jitter."""

    def __init__(
        self,
        rate: int,
        channels: int,
        duration: float,
        voice: VoiceCapture | None = None,
        detector=None,
    ) -> None:
        self.rate = rate
        self.channels = channels
        self.limit = round(rate * duration)
        self.voice = voice
        self.vad = detector or (EnergyVad(rate, voice) if voice else None)
        self.pre_roll = FrameWindow(round(rate * voice.pre_roll)) if voice else None
        self.wait_frames = round(rate * voice.start_timeout) if voice else 0
        self.end_silence_frames = round(rate * voice.end_silence) if voice else 0
        self.short_silence_frames = (
            round(rate * voice.short_silence) if voice and voice.short_silence else 0
        )
        self.long_silence_frames = (
            round(rate * voice.long_silence) if voice and voice.long_silence else 0
        )
        self.total_frames = 0
        self.recorded_frames = 0
        self.trailing_frames = 0
        self.resume_frames = 0
        self.resume_required = round(rate * RESUME_SECONDS)
        self.speech_start_frame: int | None = None
        self.speech_confirmed_frame: int | None = None
        self.last_speech_at: float | None = None
        self.blocks: list[np.ndarray] = []
        self.reason: CaptureEnd | None = None

    @property
    def speech_detected(self) -> bool | None:
        return self.vad.started if self.vad else None

    def _store(self, data: np.ndarray) -> None:
        retained = data[: self.limit - self.recorded_frames]
        if len(retained):
            self.blocks.append(retained)
            self.recorded_frames += len(retained)

    def push(self, data: np.ndarray, end_at: float | None = None) -> CaptureEnd | None:
        if self.reason is not None or not len(data):
            return self.reason
        self.total_frames += len(data)
        if self.vad is None:
            self._store(data)
            if self.recorded_frames == self.limit:
                self.reason = CaptureEnd.FIXED_DURATION
            return self.reason

        had_speech = self.vad.started
        voiced = self.vad.push(data)
        if not had_speech:
            self.pre_roll.append(data)
            if self.vad.started:
                self.speech_confirmed_frame = self.total_frames
                self.speech_start_frame = self.total_frames - int(
                    self.vad.above_threshold[self.vad.channel]
                )
                self.last_speech_at = end_at
                self.resume_frames = self.resume_required
                for block in self.pre_roll.blocks:
                    self._store(block)
                self.pre_roll.blocks.clear()
                if self.recorded_frames == self.limit:
                    self.reason = CaptureEnd.MAX_DURATION
            elif self.total_frames >= self.wait_frames and (
                not self.vad.above_threshold.any()
                or self.total_frames >= self.wait_frames + self.vad.attack_frames
            ):
                self.reason = CaptureEnd.NO_SPEECH
            return self.reason

        self.resume_frames = self.resume_frames + len(data) if voiced else 0
        if self.resume_frames >= self.resume_required:
            self.trailing_frames = 0
            self.last_speech_at = end_at
        else:
            self.trailing_frames += len(data)
        self._store(data)
        if self.recorded_frames == self.limit:
            self.reason = CaptureEnd.MAX_DURATION
        elif self.trailing_frames >= self.endpoint_frames and not self.resume_frames:
            self.reason = CaptureEnd.SILENCE
        return self.reason

    @property
    def endpoint_frames(self) -> int:
        if self.speech_start_frame is None:
            return self.end_silence_frames
        voiced_span = self.total_frames - self.trailing_frames - self.speech_start_frame
        if self.short_silence_frames and voiced_span <= round(self.rate * 0.45):
            return min(self.end_silence_frames, self.short_silence_frames)
        if self.long_silence_frames and voiced_span >= self.rate * 5:
            return max(self.end_silence_frames, self.long_silence_frames)
        return self.end_silence_frames

    def samples(self) -> np.ndarray:
        if not self.blocks:
            return np.empty((0, self.channels), dtype=np.float32)
        return np.concatenate(self.blocks, axis=0)
