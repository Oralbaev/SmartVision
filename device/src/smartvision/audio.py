import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event
from typing import TYPE_CHECKING, Any

import numpy as np
import sounddevice as sd

from .capture import CaptureBuffer, CaptureEnd, InputQueue, VoiceCapture
from .config import Settings
from .errors import AudioError
from .input_ring import ACTIVATION_HZ, ACTIVATION_SECONDS, InputRing, remove_chirp
from .performance import current, ms

if TYPE_CHECKING:
    from .stt import AudioFeed

SAMPLE_RATE = 16000
BLOCK_SECONDS = 0.03
TONE_RATE = 24000
TONES = {
    "activation": (ACTIVATION_HZ,),
    "endpoint": (640,),
    "slow": (520,),
    "listening": (ACTIVATION_HZ,),
    "processing": (550, 550),
    "error": (330, 220),
    "cancel": (620, 310),
    "idle": (480, 360),
    "timer": (880, 660, 880),
    "ready": (440, 660),
}


@dataclass(frozen=True)
class Audio:
    samples: np.ndarray
    rate: int
    truncated: bool = False


async def worker(function: Callable[..., Any], *args):
    """Keep the worker owned until it releases its stream or inference session."""
    stop = Event()
    task = asyncio.create_task(asyncio.to_thread(function, stop, *args))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        stop.set()
        await asyncio.gather(task, return_exceptions=True)
        raise


def resample(audio: Audio, rate: int) -> Audio:
    if audio.rate == rate:
        return audio
    if not audio.samples.size:
        return Audio(audio.samples, rate)
    import av

    frame = av.AudioFrame.from_ndarray(
        np.ascontiguousarray(audio.samples.reshape(1, -1)),
        format="fltp",
        layout="mono",
    )
    frame.sample_rate = audio.rate
    converter = av.AudioResampler(format="fltp", layout="mono", rate=rate)
    frames = converter.resample(frame) + converter.resample(None)
    samples = (
        np.concatenate([item.to_ndarray().ravel() for item in frames])
        if frames
        else (np.empty(0, dtype=np.float32))
    )
    return Audio(samples, rate)


def decode_audio_file(path: Path) -> Audio:
    import av

    converter = av.AudioResampler(format="fltp", layout="mono", rate=SAMPLE_RATE)
    try:
        with av.open(str(path)) as source:
            frames = [
                chunk.to_ndarray().ravel()
                for frame in source.decode(audio=0)
                for chunk in converter.resample(frame)
            ]
        frames.extend(chunk.to_ndarray().ravel() for chunk in converter.resample(None))
    except (av.FFmpegError, OSError, IndexError, ValueError) as exc:
        raise AudioError(f"Could not decode audio file {path.name}.") from exc
    if not frames:
        raise AudioError(f"No audio samples in {path.name}.")
    return Audio(np.concatenate(frames), SAMPLE_RATE)


@dataclass(frozen=True)
class InputFormat:
    index: int
    name: str
    host: str
    native_rate: int
    rate: int
    channels: int

    def description(self) -> str:
        return (
            f"Microphone {self.index} {self.name} ({self.host}) · "
            f"default {self.native_rate} Hz, capture {self.rate} Hz, {self.channels} ch, float32"
        )


@dataclass(frozen=True)
class Recording:
    frames: np.ndarray
    source: InputFormat
    reason: CaptureEnd
    speech_detected: bool | None
    received_frames: int
    elapsed: float
    overflow_events: int
    dropped_frames: int
    channel: int
    background_rms: tuple[float, ...] = ()
    highest_rms: tuple[float, ...] = ()
    observed_peak: tuple[float, ...] = ()
    speech_start_frame: int | None = None
    last_speech_at: float | None = None
    trailing_frames: int = 0

    def mono(self) -> Audio:
        return Audio(np.ascontiguousarray(self.frames[:, self.channel]), self.source.rate)

    def utterance(self) -> Audio:
        mono = self.mono()
        trim = max(0, self.trailing_frames - round(0.20 * mono.rate))
        return Audio(
            mono.samples[: len(mono.samples) - trim],
            mono.rate,
            truncated=self.reason is CaptureEnd.MAX_DURATION,
        )

    @property
    def clean(self) -> bool:
        return not (
            self.overflow_events
            or self.dropped_frames
            or self.reason in {CaptureEnd.STREAM_STALLED, CaptureEnd.DEADLINE}
        )

    def summary(self) -> str:
        speech = {True: "yes", False: "no", None: "VAD disabled"}[self.speech_detected]
        report = (
            f"Recording ended ({self.reason.value}) after {self.elapsed:.2f}s. "
            f"Received {self.received_frames} frames, kept {len(self.frames)} "
            f"({len(self.frames) / self.source.rate:.2f}s) at {self.source.rate} Hz. "
            f"Speech detected {speech}. PortAudio overflow events {self.overflow_events}, "
            f"queue-dropped frames {self.dropped_frames}."
        )
        if self.background_rms:
            # These levels include the waiting period, even when no speech was retained.
            levels = " · ".join(
                f"ch {index + 1} background RMS {noise:.6f}, "
                f"highest block RMS {rms:.6f}, peak {peak:.6f}"
                for index, (noise, rms, peak) in enumerate(
                    zip(self.background_rms, self.highest_rms, self.observed_peak, strict=True)
                )
            )
            report += f"\nVAD levels {levels}."
        if not len(self.frames):
            return report
        centered = self.frames - self.frames.mean(axis=0)
        rms = np.sqrt(np.mean(centered**2, axis=0))
        peak = np.max(np.abs(centered), axis=0)
        levels = " · ".join(
            f"ch {index + 1} RMS {level:.6f}, peak {top:.6f}"
            for index, (level, top) in enumerate(zip(rms, peak, strict=True))
        )
        return f"{report}\n{levels}. Mono uses channel {self.channel + 1}."


class SoundDeviceAudio:
    def __init__(self, settings: Settings, trace: Callable[[str], None] | None = None) -> None:
        self.settings = settings
        self.trace = trace
        self.input_device = settings.device(settings.input_device)
        self.output_device = settings.device(settings.output_device)
        self._continuous = False
        self._stream = None
        self._source: InputFormat | None = None
        self._ring: InputRing | None = None
        self._silero_disabled = False
        self._background: np.ndarray | None = None
        self.level: Callable[[float], None] | None = None

    def start_input(self) -> None:
        """Open/start PortAudio on the event-loop thread, including on WASAPI."""
        self._continuous = True
        if self._stream is not None:
            return
        source = self.input_format()
        block_frames = round(source.rate * BLOCK_SECONDS)
        ring = InputRing(source.rate, block_frames)
        stream = None
        try:
            stream = sd.InputStream(
                device=source.index,
                samplerate=source.rate,
                channels=source.channels,
                dtype="float32",
                latency="high",
                blocksize=block_frames,
                callback=ring.callback,
            )
            stream.start()
        except (sd.PortAudioError, ValueError) as exc:
            if stream is not None:
                stream.close()
            raise AudioError(f"Could not start microphone {source.index}.") from exc
        self._stream, self._source, self._ring = stream, source, ring
        if self.trace:
            self.trace(f"{source.description()} · continuous capture started.")

    def close_input(self) -> None:
        stream, self._stream = self._stream, None
        self._ring = self._source = None
        self._background = None
        if stream is not None:
            try:
                stream.abort()
            except sd.PortAudioError:
                pass
            try:
                stream.close()
            except sd.PortAudioError:
                pass

    def begin_command(self) -> None:
        if self._ring:
            self._ring.use_recent(self.settings.pre_roll_seconds)

    def discard_input(self, reason: str) -> None:
        if self._ring is None:
            return
        frames = self._ring.discard()
        if (perf := current.get()) and frames:
            perf.data.setdefault("input_discards", []).append({"frames": frames, "reason": reason})
        if self.trace and frames:
            self.trace(f"Discarded {frames} pending input frames ({reason}).")

    @staticmethod
    def input_catalog() -> list[dict]:
        hosts = sd.query_hostapis()
        default = sd.default.device[0]
        return [
            info | {"host": hosts[info["hostapi"]]["name"], "default": info["index"] == default}
            for info in sd.query_devices()
            if info["max_input_channels"]
        ]

    def input_format(self) -> InputFormat:
        try:
            info = sd.query_devices(self.input_device, "input")
            native_rate = round(info["default_samplerate"])
            channels = min(2, info["max_input_channels"])
            for rate in dict.fromkeys((native_rate, SAMPLE_RATE)):
                for count in range(channels, 0, -1):
                    try:
                        sd.check_input_settings(
                            device=info["index"],
                            channels=count,
                            samplerate=rate,
                            dtype="float32",
                        )
                    except sd.PortAudioError:
                        continue
                    host = sd.query_hostapis(info["hostapi"])["name"]
                    return InputFormat(info["index"], info["name"], host, native_rate, rate, count)
        except (sd.PortAudioError, ValueError) as exc:
            raise AudioError("No usable microphone. Run 'smartvision mic --list'.") from exc
        raise AudioError("No supported float32 input format for the selected microphone.")

    @staticmethod
    def _format(device, kind: str, preferred_rate: int) -> tuple[int, int]:
        info = sd.query_devices(device, kind)
        check = sd.check_input_settings if kind == "input" else sd.check_output_settings
        rates = tuple(dict.fromkeys((preferred_rate, int(info["default_samplerate"]))))
        for rate in rates:
            for channels in range(1, min(2, info[f"max_{kind}_channels"]) + 1):
                try:
                    check(device=device, channels=channels, samplerate=rate, dtype="float32")
                    return rate, channels
                except sd.PortAudioError:
                    continue
        raise AudioError(f"No supported format for the selected {kind} device.")

    def device_info(self, kind: str) -> dict:
        if kind == "input":
            source = self.input_format()
            return {"name": source.name, "rate": source.rate, "channels": source.channels}
        try:
            info = sd.query_devices(self.output_device, kind)
            rate, channels = self._format(self.output_device, kind, SAMPLE_RATE)
        except (sd.PortAudioError, ValueError) as exc:
            raise AudioError("No usable output device. Run 'smartvision devices'.") from exc
        return {"name": info["name"], "rate": rate, "channels": channels}

    async def capture(
        self,
        wait: float,
        maximum: float,
        silence: float,
        *,
        wake: bool = False,
        feed: "AudioFeed | None" = None,
    ) -> Audio | None:
        recording = await self.record_utterance(wait, maximum, silence, wake=wake, feed=feed)
        if not recording.clean:
            raise AudioError("The microphone stream stalled or lost frames. Run 'smartvision mic'.")
        if not recording.speech_detected:
            return None
        return recording.utterance()

    async def record_utterance(
        self,
        wait: float,
        maximum: float,
        silence: float,
        *,
        wake: bool = False,
        feed: "AudioFeed | None" = None,
    ) -> Recording:
        voice = VoiceCapture(
            wait,
            silence,
            self.settings.pre_roll_seconds,
            self.settings.vad_min_rms,
            self.settings.vad_min_speech_seconds,
            None if wake else self.settings.short_silence_timeout,
            None if wake else self.settings.long_silence_timeout,
        )
        if self._continuous:
            return await self._record_ring(maximum, voice, feed)
        if feed is not None:
            raise AudioError("Streaming requires continuous microphone capture.")
        return await self._record(maximum, voice)

    async def record_fixed(self, duration: float = 5) -> Recording:
        return await self._record(duration)

    async def _record(self, duration: float, voice: VoiceCapture | None = None) -> Recording:
        source = self.input_format()
        input_queue = InputQueue(rate=source.rate)
        if self.trace:
            self.trace(source.description())
        try:
            # WASAPI on Windows needs stream start/stop on the owning main thread.
            # PortAudio calls the callback, and the worker handles frame processing.
            with sd.InputStream(
                device=source.index,
                samplerate=source.rate,
                channels=source.channels,
                dtype="float32",
                latency="high",
                blocksize=round(source.rate * BLOCK_SECONDS),
                callback=input_queue.callback,
            ):
                start = time.perf_counter()
                if self.trace:
                    self.trace("Recording started. Speak now.")
                buffer = await worker(self._collect, input_queue, source, duration, voice, start)
        except (sd.PortAudioError, ValueError) as exc:
            if self.trace:
                self.trace(str(exc))
            raise AudioError(
                f"Could not record from microphone {source.index}. "
                "Check Windows microphone access and the selected input."
            ) from exc
        return self._recording(
            buffer, source, start, input_queue.overflow_events, input_queue.dropped_frames
        )

    async def _record_ring(
        self, duration: float, voice: VoiceCapture, feed: "AudioFeed | None" = None
    ) -> Recording:
        self.start_input()
        ring, source = self._ring, self._source
        start = time.perf_counter()
        loss = ring.lost_frames
        discarded = ring.discarded_frames
        backlog = max(0, ring.next_seq - ring.cursor)
        try:
            buffer, overflows = await worker(
                self._collect_ring, ring, source, duration, voice, feed
            )
        except asyncio.CancelledError:
            self.discard_input("cancelled capture")
            raise
        if buffer.reason == CaptureEnd.STREAM_STALLED:
            self.close_input()
        elif buffer.vad is not None and buffer.vad.noise.size:
            self._background = buffer.vad.noise.copy()
        if perf := current.get():
            perf.data.setdefault("capture_gaps", []).append(
                {
                    "lost_frames": ring.lost_frames - loss,
                    "muted_frames": ring.discarded_frames - discarded,
                    "buffered_blocks_at_start": backlog,
                }
            )
        return self._recording(buffer, source, start, overflows, ring.lost_frames - loss)

    def _make_buffer(self, source: InputFormat, duration: float, voice: VoiceCapture | None):
        detector = None
        if voice and self.settings.vad_backend == "silero" and not self._silero_disabled:
            try:
                from .silero import SileroVad

                detector = SileroVad(source.rate, voice)
            except Exception as exc:  # noqa: BLE001 - ORT has backend-specific exceptions.
                self._silero_disabled = True
                if self.trace:
                    self.trace(f"Silero unavailable ({type(exc).__name__}); using RMS VAD.")
        buffer = CaptureBuffer(source.rate, source.channels, duration, voice, detector)
        if self._background is not None and buffer.vad is not None:
            buffer.vad.seed_background(self._background)
        return buffer

    def _collect_ring(
        self,
        stop: Event,
        ring: InputRing,
        source: InputFormat,
        duration: float,
        voice: VoiceCapture,
        feed: "AudioFeed | None" = None,
    ) -> tuple[CaptureBuffer, int]:
        cursor = ring.cursor
        next_meter_update = 0.0
        for backend_attempt in range(2):
            buffer = self._make_buffer(source, duration, voice)
            started = last_frame = time.perf_counter()
            overflows = 0
            emitted_blocks = 0
            try:
                while not stop.is_set() and buffer.reason is None:
                    now = time.perf_counter()
                    if now - started >= duration + voice.start_timeout + 2:
                        buffer.reason = CaptureEnd.DEADLINE
                        break
                    entry = ring.read()
                    if entry is None:
                        if now - last_frame >= 2 + self.settings.playback_cooldown:
                            buffer.reason = CaptureEnd.STREAM_STALLED
                        stop.wait(0.01)
                        continue
                    last_frame = now
                    overflows += int(entry.overflow)
                    samples = entry.block.samples
                    if entry.chirp:
                        samples = remove_chirp(samples, source.rate)
                    buffer.push(samples, end_at=entry.block.end_at)
                    if self.level is not None and now >= next_meter_update:
                        self.level(float(np.sqrt(np.mean(samples**2))))
                        next_meter_update = now + 0.125
                    if feed is not None and buffer.speech_detected:
                        channel = buffer.vad.channel
                        for block in buffer.blocks[emitted_blocks:]:
                            feed.push(Audio(block[:, channel], source.rate))
                        emitted_blocks = len(buffer.blocks)
                return buffer, overflows
            except Exception as exc:
                if (
                    backend_attempt
                    or self.settings.vad_backend != "silero"
                    or self._silero_disabled
                ):
                    raise
                self._silero_disabled = True
                if feed is not None and emitted_blocks:
                    feed.abort()
                    feed = None
                ring.cursor = cursor
                if self.trace:
                    self.trace(
                        f"Silero failed ({type(exc).__name__}); replaying input with RMS VAD."
                    )
        raise AudioError("Input segmentation failed.")

    def _recording(
        self,
        buffer: CaptureBuffer,
        source: InputFormat,
        start: float,
        overflow_events: int,
        dropped_frames: int,
    ) -> Recording:
        frames = buffer.samples()
        if buffer.speech_detected:
            channel = buffer.vad.channel
        else:
            channel = int(np.argmax(np.std(frames, axis=0))) if len(frames) else 0
        recording = Recording(
            frames,
            source,
            buffer.reason or CaptureEnd.DEADLINE,
            buffer.speech_detected,
            buffer.total_frames,
            time.perf_counter() - start,
            overflow_events,
            dropped_frames,
            channel,
            tuple(buffer.vad.noise) if buffer.vad else (),
            tuple(buffer.vad.highest_rms) if buffer.vad else (),
            tuple(buffer.vad.peak) if buffer.vad else (),
            buffer.speech_start_frame,
            buffer.last_speech_at,
            buffer.trailing_frames,
        )
        if perf := current.get():
            entry = {"capture_ms": ms(recording.elapsed), "end": recording.reason.value}
            if recording.speech_start_frame is not None:
                elapsed_frames = recording.received_frames - recording.trailing_frames
                entry["wait_ms"] = ms(recording.speech_start_frame / source.rate)
                if buffer.speech_confirmed_frame is not None:
                    entry["speech_confirm_ms"] = ms(
                        (buffer.speech_confirmed_frame - recording.speech_start_frame) / source.rate
                    )
                entry["utterance_ms"] = ms(
                    (elapsed_frames - recording.speech_start_frame) / source.rate
                )
                entry["endpoint_ms"] = ms(recording.trailing_frames / source.rate)
                perf.last_speech_at = recording.last_speech_at
            perf.data.setdefault("recordings", []).append(entry)
        if self.trace:
            self.trace(recording.summary())
        return recording

    def _collect(
        self,
        stop: Event,
        input_queue: InputQueue,
        source: InputFormat,
        duration: float,
        voice: VoiceCapture | None,
        start: float,
    ) -> CaptureBuffer:
        buffer = self._make_buffer(source, duration, voice)
        last_block = start
        # Cap wall time as well as sample counts so a slow or silent driver cannot hang.
        deadline = start + duration + (voice.start_timeout if voice else 0) + 2
        while not stop.is_set() and buffer.reason is None:
            now = time.perf_counter()
            if now >= deadline:
                buffer.reason = CaptureEnd.DEADLINE
                break
            try:
                block = input_queue.blocks.get(timeout=0.05)
            except Empty:
                if now - last_block >= 2:
                    buffer.reason = CaptureEnd.STREAM_STALLED
                continue
            last_block = time.perf_counter()
            buffer.push(block.samples, end_at=block.end_at)
        return buffer

    async def play_chunks(self, produce: Callable, volume: float) -> tuple[float | None, float]:
        queue: Queue[Audio] = Queue(maxsize=3)
        finished = Event()

        def write(stop: Event) -> None:
            def send(chunk: Audio) -> None:
                while not stop.is_set():
                    try:
                        queue.put(chunk, timeout=0.05)
                        return
                    except Full:
                        continue

            try:
                produce(stop, send)
            finally:
                finished.set()

        ring = self._ring
        if ring:
            ring.mute_until = float("inf")
            self.discard_input("streaming playback")
        producer = asyncio.create_task(worker(write))
        player = asyncio.create_task(worker(self._play_chunks, queue, finished, volume))
        try:
            _, playback = await asyncio.gather(producer, player)
            return playback
        finally:
            for task in (producer, player):
                if not task.done() and not task.cancelling():
                    task.cancel()
            try:
                await asyncio.gather(producer, player, return_exceptions=True)
            finally:
                if ring:
                    ring.mute_until = time.perf_counter() + self.settings.playback_cooldown

    def _play_chunks(
        self,
        stop: Event,
        queue: Queue[Audio],
        finished: Event,
        volume: float,
    ) -> tuple[float | None, float]:
        def chunks():
            while not stop.is_set():
                try:
                    yield queue.get(timeout=0.03)
                except Empty:
                    if finished.is_set() and queue.empty():
                        return

        first_audible = None
        duration = 0.0
        source = chunks()
        first = next(source, None)
        if first is None:
            return first_audible, duration
        from itertools import chain

        try:
            rate, channels = self._format(self.output_device, "output", first.rate)
            with sd.OutputStream(
                samplerate=rate,
                channels=channels,
                dtype="float32",
                device=self.output_device,
            ) as stream:
                for audio in chain((first,), source):
                    duration += audio.samples.size / audio.rate
                    samples = np.clip(resample(audio, rate).samples * volume, -1, 1)
                    for offset in range(0, samples.size, max(1, rate // 20)):
                        if stop.is_set():
                            stream.abort()
                            return first_audible, duration
                        section = samples[offset : offset + max(1, rate // 20)]
                        frames = np.ascontiguousarray(
                            np.broadcast_to(section[:, None], (section.size, channels))
                        )
                        if first_audible is None and volume > 0:
                            first_audible = time.perf_counter() + stream.latency
                        stream.write(frames)
        except (sd.PortAudioError, ValueError) as exc:
            raise AudioError(
                "Could not play streamed audio on the selected output device."
            ) from exc
        return first_audible, duration

    async def play(self, audio: Audio, volume: float) -> float | None:
        if not audio.samples.size or volume <= 0:
            self.discard_input("muted playback")
            return None
        ring = self._ring
        if ring:
            ring.mute_until = float("inf")
            before = ring.discarded_frames
            self.discard_input("playback")
        try:
            return await worker(self._play, audio, volume)
        finally:
            if ring:
                ring.mute_until = time.perf_counter() + self.settings.playback_cooldown
                if perf := current.get():
                    perf.data["playback_muted_frames"] = (
                        perf.data.get("playback_muted_frames", 0) + ring.discarded_frames - before
                    )

    def _play(self, stop: Event, audio: Audio, volume: float) -> float | None:
        finished = Event()
        offset = 0
        first_dac = None
        try:
            rate, channels = self._format(self.output_device, "output", audio.rate)
            samples = np.clip(resample(audio, rate).samples * volume, -1, 1)

            def on_output(out, frames, timing, _status) -> None:
                nonlocal offset, first_dac
                if not offset and volume > 0 and timing.outputBufferDacTime:
                    first_dac = time.perf_counter() + max(
                        0, timing.outputBufferDacTime - timing.currentTime
                    )
                out.fill(0)
                count = min(frames, samples.size - offset)
                out[:count] = samples[offset : offset + count, None]
                offset += count
                if offset == samples.size:
                    raise sd.CallbackStop

            with sd.OutputStream(
                samplerate=rate,
                channels=channels,
                dtype="float32",
                device=self.output_device,
                callback=on_output,
                finished_callback=finished.set,
            ) as stream:
                deadline = time.monotonic() + samples.size / rate + 5
                while not finished.wait(0.025):
                    if stop.is_set():
                        stream.abort()
                        return first_dac
                    if time.monotonic() >= deadline:
                        stream.abort()
                        raise AudioError("Audio playback did not finish.")
            return first_dac
        except (sd.PortAudioError, ValueError) as exc:
            raise AudioError("Could not play audio on the selected output device.") from exc

    async def cue(self, name: str, volume: float) -> float | None:
        length = ACTIVATION_SECONDS if name == "activation" else 0.055
        t = np.arange(round(TONE_RATE * length), dtype=np.float32) / TONE_RATE
        envelope = np.sin(np.pi * t / length) ** 2
        tones = [0.22 * np.sin(2 * np.pi * freq * t) * envelope for freq in TONES[name]]
        audio = Audio(np.concatenate(tones).astype(np.float32), TONE_RATE)
        ring = self._ring
        if name in {"activation", "listening"} and volume <= 0:
            return None
        if name in {"activation", "listening"} and ring:
            ring.chirp_until = float("inf")
            try:
                return await worker(self._play, audio, volume)
            finally:
                ring.chirp_until = time.perf_counter() + self.settings.playback_cooldown
        return await self.play(audio, volume)
