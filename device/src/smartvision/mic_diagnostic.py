import argparse
import tempfile
import wave
from pathlib import Path

import numpy as np

from .audio import Audio, InputFormat, Recording, SoundDeviceAudio
from .capture import CaptureBuffer, CaptureEnd, VoiceCapture
from .config import Settings
from .speech import FasterWhisper
from .stt import prepare_audio


def show_inputs(audio: SoundDeviceAudio) -> None:
    print("Available microphone inputs")
    for device in audio.input_catalog():
        default = " [PortAudio default]" if device["default"] else ""
        print(
            f"  {device['index']:2}  {device['name']} ({device['host']}) · "
            f"{device['max_input_channels']} ch, {device['default_samplerate']:.0f} Hz"
            f"{default}"
        )


def write_wav(path: Path, recording: Recording) -> None:
    pcm = (np.clip(recording.frames, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as output:
        output.setnchannels(recording.source.channels)
        output.setsampwidth(2)
        output.setframerate(recording.source.rate)
        output.writeframes(pcm.tobytes())


def segment_audio(frames: np.ndarray, rate: int, settings: Settings, backend: str) -> Recording:
    voice = VoiceCapture(
        settings.listen_timeout,
        settings.silence_timeout,
        settings.pre_roll_seconds,
        settings.vad_min_rms,
        settings.vad_min_speech_seconds,
        settings.short_silence_timeout,
        settings.long_silence_timeout,
    )
    detector = None
    if backend == "silero":
        from .silero import SileroVad

        detector = SileroVad(rate, voice)
    capture = CaptureBuffer(rate, frames.shape[1], settings.max_record_seconds, voice, detector)
    step = round(rate * 0.03)
    for start in range(0, len(frames), step):
        if capture.push(frames[start : start + step]):
            break
    return Recording(
        capture.samples(),
        InputFormat(-1, "Replay", "local", rate, rate, frames.shape[1]),
        capture.reason or CaptureEnd.FIXED_DURATION,
        capture.speech_detected,
        capture.total_frames,
        capture.total_frames / rate,
        0,
        0,
        capture.vad.channel if capture.speech_detected else 0,
        speech_start_frame=capture.speech_start_frame,
        trailing_frames=capture.trailing_frames,
    )


def levels(label: str, samples: np.ndarray, rate: int) -> str:
    channels = samples.shape[1] if samples.ndim > 1 else 1
    if not len(samples):
        return f"{label} · no samples"
    data = samples.reshape(-1, channels)
    rms = np.sqrt(np.mean(data**2, axis=0))
    peak = np.max(np.abs(data), axis=0)
    clipped = 100 * np.mean(np.abs(data) >= 0.999, axis=0)
    details = " | ".join(
        f"channel {i} RMS {r:.6f}, peak {p:.6f}, clipping {c:.3f}%"
        for i, (r, p, c) in enumerate(zip(rms, peak, clipped, strict=True), 1)
    )
    return f"{label} · {len(data) / rate:.3f}s · {rate} Hz · {channels} ch · {details}"


async def diagnose_microphone(args: argparse.Namespace, settings: Settings) -> int:
    def trace(message: str) -> None:
        print(message, flush=True)

    audio = SoundDeviceAudio(settings, trace=trace)
    show_inputs(audio)
    if args.list:
        return 0

    stt = FasterWhisper(settings, trace=trace)
    await stt.warm_up()
    stages = args.stages or args.play_stage
    if args.vad and not stages:
        trace("Recording one utterance with SmartVision VAD.")
        recording = await audio.record_utterance(
            settings.listen_timeout, settings.max_record_seconds, settings.silence_timeout
        )
    else:
        trace("Recording five seconds with capture VAD disabled.")
        recording = await audio.record_fixed()
    if not len(recording.frames) or not recording.clean:
        trace("The microphone produced no usable audio or capture contained gaps.")
        return 1

    path = None
    retained = False
    try:
        if args.keep_wav or args.temp_wav:
            with tempfile.NamedTemporaryFile(
                prefix="smartvision-mic-", suffix=".wav", delete=False
            ) as file:
                path = Path(file.name)
            write_wav(path, recording)
            retained = args.keep_wav
            trace(f"{'Saved' if retained else 'Temporary'} diagnostic WAV {path}")
        if stages:
            segmented = segment_audio(
                recording.frames, recording.source.rate, settings, settings.vad_backend
            )
            start = segmented.speech_start_frame
            if start is not None:
                rate = segmented.source.rate
                end = (segmented.received_frames - segmented.trailing_frames) / rate
                trace(f"Speech start {start / rate:.3f}s. Estimated end {end:.3f}s.")
            else:
                trace("Speech start/end unavailable. VAD did not confirm speech.")
            trace(
                f"Replay endpoint {segmented.reason.value}. Dropped frames {recording.dropped_frames}."
            )
            source = segmented.utterance()
            prepared = prepare_audio(source, settings.whisper_max_gain)
            trace(levels("Original", recording.frames, recording.source.rate))
            trace(levels("Segmented", source.samples, source.rate))
            trace(levels("Resampled", prepared.resampled.samples, prepared.resampled.rate))
            trace(
                levels(
                    "Normalized recognizer input",
                    prepared.normalized.samples,
                    prepared.normalized.rate,
                )
            )
            trace(
                f"Normalization gain {prepared.gain:.2f}x. Selected playback channel {segmented.channel + 1}."
            )
            playable = {
                "original": Audio(
                    recording.frames[:, segmented.channel].copy(), recording.source.rate
                ),
                "segmented": source,
                "resampled": prepared.resampled,
                "recognizer": prepared.normalized,
                "normalized": prepared.normalized,
            }
            for stage in args.play_stage or []:
                if len(playable[stage].samples):
                    trace(f"Playing {stage}.")
                    await audio.play(playable[stage], settings.volume)
            trace("Recognizing the same original clip, before SmartVision segmentation.")
            await stt.transcribe(playable["original"], vad_filter=False)
            trace("Recognizing the segmented clip.")
        else:
            source = recording.utterance() if args.vad else recording.mono()
        if not len(source.samples):
            return 1
        transcript = await stt.transcribe(source, vad_filter=False)
        if args.compare_vad:
            trace("Comparing Whisper internal VAD on the same input.")
            await stt.transcribe(source, vad_filter=True)
        if args.play:
            await audio.play(source, settings.volume)
        return int(not transcript.text)
    finally:
        if path and not retained:
            path.unlink(missing_ok=True)
