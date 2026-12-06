import wave
from threading import Event, get_ident
from types import SimpleNamespace

import numpy as np
import pytest

from smartvision.audio import Audio, InputFormat, Recording, SoundDeviceAudio, resample
from smartvision.capture import CaptureBuffer, CaptureEnd, FrameWindow, InputQueue, VoiceCapture
from smartvision.config import Settings
from smartvision.mic_diagnostic import write_wav
from smartvision.speech import FasterWhisper

RATE = 48000
BLOCK = round(RATE * 0.03)


def signal(rms: float = 0, channels: int = 1) -> np.ndarray:
    # Use an AC signal with nonzero RMS but near-zero DC.
    block = np.sin(np.arange(BLOCK) * 2 * np.pi * 440 / RATE) * rms * np.sqrt(2)
    return np.tile(block.astype(np.float32)[:, None], (1, channels))


def endpoints(channels: int = 1, limit: float = 20) -> CaptureBuffer:
    return CaptureBuffer(RATE, channels, limit, VoiceCapture(8, 1.2, 0.5, None))


def push_many(buffer: CaptureBuffer, block: np.ndarray, count: int) -> None:
    for _ in range(count):
        buffer.push(block)


def test_callback_buffer_owns_data_and_counts_loss():
    queue = InputQueue(capacity=1)
    source = np.ones((8, 2), dtype=np.float32)
    queue.callback(source, 8, None, SimpleNamespace(input_overflow=False))
    source.fill(0)
    queue.callback(source, 8, None, SimpleNamespace(input_overflow=True))
    assert np.all(queue.blocks.get_nowait().samples == 1)
    assert queue.overflow_events == 1
    assert queue.dropped_frames == 8


def test_pre_roll_discards_old_frames_exactly():
    recent = FrameWindow(5)
    recent.append(np.arange(4))
    recent.append(np.arange(4, 7))
    assert recent.frames == 5
    assert np.concatenate(recent.blocks).tolist() == list(range(2, 7))


def test_fixed_capture_keeps_exactly_five_seconds_with_vad_off():
    capture = CaptureBuffer(RATE, 2, 5)
    first = np.zeros((100001, 2), np.float32)
    last = np.full((150000, 2), 0.1, np.float32)
    assert capture.push(first) is None
    assert capture.push(last) is CaptureEnd.FIXED_DURATION
    assert capture.speech_detected is None
    assert capture.samples().shape == (5 * RATE, 2)
    assert np.array_equal(capture.samples()[: len(first)], first)
    assert np.array_equal(capture.samples()[len(first) :], last[: 5 * RATE - len(first)])


def test_initial_silence_waits_full_start_budget():
    capture = endpoints()
    push_many(capture, signal(), 265)
    assert capture.reason is None
    assert not capture.speech_detected
    push_many(capture, signal(), 2)
    assert capture.reason is CaptureEnd.NO_SPEECH
    assert not len(capture.samples())


def test_quiet_speech_keeps_onset_and_survives_short_pause():
    capture = endpoints(2)
    background = signal(0.00024, 2)
    weak_first_sound = signal(0.00045, 2)
    vowel = signal(0.0009, 2)
    vowel[:, 0] = background[:, 0]  # Speech on the second channel only.
    push_many(capture, background, 120)
    assert capture.push(weak_first_sound) is None
    push_many(capture, vowel, 6)
    assert capture.speech_detected
    assert capture.vad.channel == 1
    assert any(
        np.array_equal(capture.samples()[i : i + BLOCK], weak_first_sound)
        for i in range(len(capture.samples()) - BLOCK + 1)
    )
    push_many(capture, background, 30)  # 0.9-second pause between words.
    assert capture.reason is None
    push_many(capture, vowel, 3)
    push_many(capture, background, 39)
    assert capture.reason is None
    assert capture.push(background) is CaptureEnd.SILENCE


def test_speech_starting_near_timeout_has_time_to_confirm():
    capture = endpoints()
    push_many(capture, signal(), 266)
    assert capture.push(signal(0.001)) is None
    push_many(capture, signal(0.001), 5)
    assert capture.speech_detected
    assert capture.reason is None


def test_calibration_rejects_steady_noise_and_short_impulse():
    capture = endpoints()
    background = signal(0.004)
    push_many(capture, background, 22)
    push_many(capture, signal(0.04), 2)  # Short sound, below the onset duration.
    push_many(capture, background, 18)
    assert not capture.speech_detected
    push_many(capture, signal(0.02), 6)
    assert capture.speech_detected


def test_windows_suppressed_tail_does_not_reset_the_silence_timer():
    capture = CaptureBuffer(RATE, 1, 20, VoiceCapture(5, 0.72, 0.5, None))
    push_many(capture, signal(), 17)
    push_many(capture, signal(0.004), 36)
    for index in range(24):
        # Windows suppression can alternate digital zero and quantization residue.
        capture.push(signal(0.00007) if index % 12 == 0 else signal())
    assert capture.reason is CaptureEnd.SILENCE
    assert capture.trailing_frames == round(0.72 * RATE)
    assert capture.vad.noise[0] > 0
    assert capture.recorded_frames < RATE * 2.5


def test_single_noise_blocks_do_not_resume_speech():
    capture = CaptureBuffer(RATE, 1, 20, VoiceCapture(5, 0.72, 0.5, None))
    push_many(capture, signal(), 20)
    push_many(capture, signal(0.006), 30)
    for index in range(24):
        capture.push(signal(0.0008) if index in {4, 15} else signal())
    assert capture.reason is CaptureEnd.SILENCE


def test_normal_pause_does_not_end_before_next_word():
    capture = CaptureBuffer(RATE, 1, 20, VoiceCapture(5, 0.72, 0.5, None))
    push_many(capture, signal(0.00023), 24)
    push_many(capture, signal(0.003), 12)
    push_many(capture, signal(), 22)
    push_many(capture, signal(0.002), 12)
    assert capture.reason is None
    assert capture.trailing_frames == 0
    push_many(capture, signal(), 24)
    assert capture.reason is CaptureEnd.SILENCE


def test_maximum_duration_limits_continuous_signal_exactly():
    capture = endpoints(limit=2)
    push_many(capture, signal(), 10)
    push_many(capture, signal(0.01), 100)
    assert capture.reason is CaptureEnd.MAX_DURATION
    assert len(capture.samples()) == 2 * RATE


def test_recording_keeps_a_channel_even_when_stereo_would_cancel(tmp_path):
    samples = signal(0.05, 2)
    samples[:, 1] = -samples[:, 0]
    metadata = InputFormat(3, "Test", "WASAPI", RATE, RATE, 2)
    recording = Recording(
        samples,
        metadata,
        CaptureEnd.FIXED_DURATION,
        None,
        len(samples),
        0.03,
        0,
        0,
        1,
    )
    assert np.max(np.abs(recording.mono().samples)) > 0.05
    path = tmp_path / "capture.wav"
    write_wav(path, recording)
    with wave.open(str(path), "rb") as wav:
        assert (wav.getframerate(), wav.getnchannels(), wav.getnframes()) == (RATE, 2, BLOCK)


@pytest.mark.parametrize("rate", [44100, 48000])
def test_native_rate_resampling_keeps_the_complete_duration(rate):
    source = np.sin(2 * np.pi * 440 * np.arange(rate * 5) / rate).astype(np.float32)
    output = resample(Audio(source, rate), 16000)
    assert output.rate == 16000
    assert output.samples.shape == (80000,)
    assert output.samples.dtype == np.float32
    assert np.std(output.samples[-320:]) > 0.6


async def test_input_stream_opens_and_closes_on_the_event_loop_thread(monkeypatch):
    owner = get_ident()
    lifecycle = []
    audio = SoundDeviceAudio(Settings())
    source = InputFormat(24, "Test", "WASAPI", RATE, RATE, 2)
    monkeypatch.setattr(audio, "input_format", lambda: source)

    class Stream:
        def __init__(self, *, callback, **kwargs):
            assert get_ident() == owner
            self.callback = callback
            lifecycle.append("open")

        def __enter__(self):
            assert get_ident() == owner
            lifecycle.append("start")
            for _ in range(5):
                self.callback(signal(0.01, 2), BLOCK, None, SimpleNamespace(input_overflow=False))
            return self

        def __exit__(self, *exc):
            assert get_ident() == owner
            lifecycle.append("close")

    monkeypatch.setattr("smartvision.audio.sd.InputStream", Stream)
    result = await audio.record_fixed(0.12)
    assert result.clean
    assert len(result.frames) == round(0.12 * RATE)
    assert lifecycle == ["open", "start", "close"]


def test_whisper_consumes_all_segments_and_uses_same_audio_for_comparison():
    calls = []

    class Model:
        def transcribe(self, samples, **kwargs):
            calls.append((samples, kwargs))
            segments = iter([SimpleNamespace(text=" первый "), SimpleNamespace(text=" второй ")])
            return segments, SimpleNamespace(language="ru", language_probability=1.0)

    recognizer = FasterWhisper(Settings(speech_language="ru"))
    recognizer.model = Model()
    source = Audio(np.tile(signal(0.001).ravel(), 10) + 0.02, RATE)
    for internal_vad in [False, True]:
        text = recognizer._transcribe(Event(), source, internal_vad)
        assert (text.text, text.language) == ("первый второй", "ru")
    assert calls[0][1]["language"] == "ru"
    assert calls[0][1]["vad_filter"] is False
    assert calls[1][1]["vad_filter"] is True
    assert calls[0][0].shape == (4800,)
    assert np.array_equal(calls[0][0], calls[1][0])
    assert abs(calls[0][0].mean()) < 0.00001

    recognizer.settings = Settings(speech_language="auto")
    recognizer._transcribe(Event(), source, False)
    assert calls[-1][1]["language"] is None
    assert calls[-1][1]["hotwords"] is None
    recognizer._transcribe(Event(), source, False, wake=True)
    assert "SmartVision" in calls[-1][1]["hotwords"]
    assert calls[-1][1]["beam_size"] == Settings().whisper_wake_beam_size
    combined = Audio(np.tile(source.samples, 11), source.rate)
    recognizer._transcribe(Event(), combined, False, wake=True)
    assert calls[-1][1]["hotwords"] is None


def test_whisper_does_not_decode_digital_silence_with_small_residual():
    recognizer = FasterWhisper(Settings())
    recognizer.model = object()  # There must be no call to transcribe.
    result = recognizer._transcribe(
        Event(), Audio(np.tile(signal(0.00005).ravel(), 20), RATE), False
    )
    assert result.text == ""
