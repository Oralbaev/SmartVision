"""Streaming adapter for the ONNX VAD bundled with Faster Whisper 1.2."""

import numpy as np

from .capture import NOISE_FLOOR, EnergyVad, VoiceCapture


class SileroVad(EnergyVad):
    def __init__(self, rate: int, voice: VoiceCapture) -> None:
        import av
        from faster_whisper.vad import get_vad_model

        super().__init__(rate, voice)
        self.rate = rate
        self.session = get_vad_model().session
        if {item.name for item in self.session.get_inputs()} != {"input", "h", "c"}:
            raise RuntimeError("Unsupported bundled Silero model signature.")
        self.resampler = av.AudioResampler(format="fltp", layout="mono", rate=16000)
        self.pending = np.empty(0, dtype=np.float32)
        self.context = np.zeros(64, dtype=np.float32)
        self.h = np.zeros((1, 1, 128), dtype=np.float32)
        self.c = np.zeros_like(self.h)
        self.probability = 0.0
        self.candidate_frames = 0

    def _score(self, waveform: np.ndarray) -> float:
        if self.rate == 16000:
            samples = waveform
        else:
            import av

            frame = av.AudioFrame.from_ndarray(
                np.ascontiguousarray(waveform[None]),
                format="fltp",
                layout="mono",
            )
            frame.sample_rate = self.rate
            chunks = self.resampler.resample(frame)
            samples = (
                np.concatenate([chunk.to_ndarray().ravel() for chunk in chunks])
                if chunks
                else np.empty(0, dtype=np.float32)
            )
        self.pending = np.concatenate((self.pending, samples))
        while len(self.pending) >= 512:
            chunk, self.pending = self.pending[:512], self.pending[512:]
            vector = np.concatenate((self.context, chunk))[None]
            score, self.h, self.c = self.session.run(
                None,
                {"input": vector, "h": self.h, "c": self.c},
            )
            self.context = chunk[-64:]
            self.probability = float(np.asarray(score).ravel()[0])
        return self.probability

    def push(self, block: np.ndarray) -> bool:
        centered = block - block.mean(axis=0)
        rms = np.sqrt(np.mean(centered**2, axis=0, dtype=np.float64))
        peak = np.max(np.abs(centered), axis=0)
        self.highest_rms = np.maximum(self.highest_rms, rms) if self.highest_rms.size else rms
        self.peak = np.maximum(self.peak, peak) if self.peak.size else peak
        if not self.started:
            if not self.background:
                self.noise = np.maximum(NOISE_FLOOR, rms)
            if np.max(rms) < 0.002 and self.candidate_frames == 0:
                self.background.append(rms)
                self.noise = np.maximum(NOISE_FLOOR, np.quantile(self.background, 0.25, axis=0))
        channel = self.channel if self.started else int(np.argmax(rms / self.noise))
        level = rms[channel]
        gain = max(1, min(20, 0.04 / level)) if level else 1
        waveform = np.clip(centered[:, channel] * gain, -1, 1).astype(np.float32, copy=False)
        score = self._score(waveform)
        if self.started:
            return bool(score >= 0.36 and level > NOISE_FLOOR)
        voiced = score >= 0.54 and level > max(NOISE_FLOOR * 1.5, self.start_rms * 0.5)
        self.candidate_frames = self.candidate_frames + len(block) if voiced else 0
        self.above_threshold = np.zeros(len(rms), dtype=int)
        self.above_threshold[channel] = self.candidate_frames
        if self.candidate_frames >= self.attack_frames:
            self.started = True
            self.channel = channel
        return self.started
