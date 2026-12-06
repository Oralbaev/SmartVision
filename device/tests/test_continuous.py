import asyncio
from threading import get_ident
from types import SimpleNamespace

import numpy as np
import pytest

from smartvision.audio import Audio, InputFormat, SoundDeviceAudio
from smartvision.capture import CaptureEnd, EnergyVad
from smartvision.config import Settings
from smartvision.input_ring import ACTIVATION_HZ, InputRing, remove_chirp

RATE = 16000
BLOCK = 480
OK = SimpleNamespace(input_overflow=False)


def wave(frequency, gain):
    return (gain * np.sin(np.arange(BLOCK) * 2 * np.pi * frequency / RATE)).astype(np.float32)[
        :, None
    ]


def test_ring_is_bounded_and_reports_an_overrun():
    ring = InputRing(RATE, BLOCK, seconds=0.09)
    for index in range(7):
        ring.callback(np.full((BLOCK, 1), index, np.float32), BLOCK, None, OK)
    assert len(ring.slots) == 3
    assert [ring.read().seq for _ in range(3)] == [4, 5, 6]
    assert ring.lost_frames == 4 * BLOCK
    assert ring.read() is None


def test_activation_filter_preserves_speech_band():
    voice = wave(330, 0.004)
    cue = wave(ACTIVATION_HZ, 0.22)
    output = remove_chirp(voice + cue, RATE)
    assert np.linalg.norm(output - voice) < np.linalg.norm(voice) * 0.06
    assert np.max(np.abs(remove_chirp(cue, RATE))) < 0.00001


@pytest.fixture
def microphone(monkeypatch):
    audio = SoundDeviceAudio(Settings(playback_cooldown=0))
    owner = get_ident()
    source = InputFormat(0, "Test microphone", "WASAPI", RATE, RATE, 1)
    monkeypatch.setattr(audio, "input_format", lambda: source)
    events = []
    callbacks = []

    class Stream:
        def __init__(self, *, callback, **kwargs):
            assert get_ident() == owner
            callbacks.append(callback)
            events.append("open")

        def start(self):
            assert get_ident() == owner
            events.append("start")

        def abort(self):
            assert get_ident() == owner
            events.append("abort")

        def close(self):
            assert get_ident() == owner
            events.append("close")

    monkeypatch.setattr("smartvision.audio.sd.InputStream", Stream)

    def feed(block, count):
        for _ in range(count):
            callbacks[-1](block, BLOCK, None, OK)

    return audio, feed, events


async def test_wake_to_command_keeps_frames_captured_during_chirp(monkeypatch, microphone):
    audio, feed, events = microphone
    silence = wave(330, 0)
    voice = wave(330, 0.004)
    audio.start_input()
    try:
        feed(silence, 10)
        feed(voice, 12)
        feed(silence, 14)
        first = await audio.record_utterance(2, 5, 0.42, wake=True)
        assert first.reason is CaptureEnd.SILENCE

        def play(stop, clip, volume):
            assert round(len(clip.samples) / clip.rate, 2) == 0.12
            feed(voice + wave(ACTIVATION_HZ, 0.10), 8)
            feed(voice, 12)
            feed(silence, 24)

        monkeypatch.setattr(audio, "_play", play)
        await audio.cue("activation", 0.5)
        second = await audio.record_utterance(2, 5, 0.62)
        assert second.reason is CaptureEnd.SILENCE
        assert second.clean
        assert np.max(np.abs(second.frames[:BLOCK])) > 0.003
        assert np.max(np.abs(second.frames)) < 0.01
        assert events == ["open", "start"]
    finally:
        audio.close_input()
    assert events == ["open", "start", "abort", "close"]


async def test_silero_failure_replays_onset_with_rms(monkeypatch, microphone):
    audio, feed, _ = microphone
    audio.settings.vad_backend = "silero"

    class InterruptedDetector(EnergyVad):
        def push(self, block):
            if np.max(np.abs(block)) > 0.001:
                raise RuntimeError("ONNX inference stopped")
            return super().push(block)

    monkeypatch.setattr("smartvision.silero.SileroVad", InterruptedDetector)
    audio.start_input()
    try:
        feed(wave(330, 0), 6)
        feed(wave(330, 0.004), 12)
        feed(wave(330, 0), 24)
        recording = await audio.record_utterance(2, 5, 0.62)
        assert recording.reason is CaptureEnd.SILENCE
        assert recording.clean
        assert recording.speech_start_frame == 6 * BLOCK
        assert audio._silero_disabled
    finally:
        audio.close_input()


async def test_stalled_microphone_closes_and_reopens_on_the_owner(microphone):
    audio, feed, events = microphone
    audio.start_input()
    try:
        stalled = await audio.record_utterance(0.5, 2, 0.62)
        assert stalled.reason is CaptureEnd.STREAM_STALLED
        assert events == ["open", "start", "abort", "close"]

        next_window = asyncio.create_task(audio.record_utterance(0.5, 2, 0.62))
        await asyncio.sleep(0)
        feed(wave(330, 0), 24)
        restored = await next_window
        assert restored.reason is CaptureEnd.NO_SPEECH
        assert restored.clean
        assert events[-2:] == ["open", "start"]
    finally:
        audio.close_input()


async def test_playback_is_gated_while_stream_stays_open(monkeypatch, microphone):
    audio, feed, events = microphone
    audio.start_input()
    try:
        feed(wave(400, 0.03), 5)
        before = audio._ring.next_seq

        def play(stop, clip, volume):
            feed(wave(400, 0.4), 20)

        monkeypatch.setattr(audio, "_play", play)
        await audio.play(Audio(np.ones(600, np.float32), RATE), 0.5)
        assert audio._ring.next_seq == before
        assert audio._ring.cursor == before
        assert audio._ring.discarded_frames == 20 * BLOCK
        assert events == ["open", "start"]
    finally:
        audio.close_input()
