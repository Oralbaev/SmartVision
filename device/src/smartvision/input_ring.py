"""Single-producer microphone ring shared with one segmentation worker."""

from dataclasses import dataclass
from time import perf_counter

import numpy as np

from .capture import InputBlock

ACTIVATION_HZ = 960
ACTIVATION_SECONDS = 0.12


@dataclass(frozen=True)
class Entry:
    seq: int
    block: InputBlock
    overflow: bool
    chirp: bool


class InputRing:
    def __init__(self, rate: int, block_frames: int, seconds: float = 12) -> None:
        self.rate = rate
        self.block_frames = block_frames
        self.slots: list[Entry | None] = [None] * max(1, round(seconds * rate / block_frames))
        self.next_seq = 0
        self.cursor = 0
        self.minimum_seq = 0
        self.lost_frames = 0
        self.discarded_frames = 0
        self.mute_until = 0.0
        self.chirp_until = 0.0

    def callback(self, data, frames, timing, status) -> None:
        adc = timing.inputBufferAdcTime if timing else 0
        delay = timing.currentTime - adc - frames / self.rate if adc else 0
        end_at = perf_counter() - max(0, delay)
        start_at = end_at - frames / self.rate
        if start_at < self.mute_until:
            self.discarded_frames += frames
            return
        seq = self.next_seq
        self.slots[seq % len(self.slots)] = Entry(
            seq,
            InputBlock(data.copy(), end_at),
            bool(status.input_overflow),
            start_at < self.chirp_until,
        )
        self.next_seq = seq + 1

    def read(self) -> Entry | None:
        floor = max(self.minimum_seq, self.next_seq - len(self.slots))
        if self.cursor < floor:
            self.lost_frames += (floor - self.cursor) * self.block_frames
            self.cursor = floor
        if self.cursor >= self.next_seq:
            return None
        entry = self.slots[self.cursor % len(self.slots)]
        if entry is None or entry.seq != self.cursor:
            return None  # The producer overwrote the slot. Recheck the floor.
        self.cursor += 1
        return entry

    def use_recent(self, seconds: float) -> None:
        frames = round(seconds * self.rate)
        self.cursor = max(
            self.cursor, self.minimum_seq, self.next_seq - frames // self.block_frames
        )

    def discard(self) -> int:
        count = (self.next_seq - max(self.cursor, self.minimum_seq)) * self.block_frames
        self.cursor = self.minimum_seq = self.next_seq
        return max(0, count)


def remove_chirp(samples: np.ndarray, rate: int) -> np.ndarray:
    """Remove the one known local cue band. Leave the rest of the audio intact."""
    out = samples.copy()
    width = max(1, round(rate * 0.01))
    for offset in range(0, len(samples), width):
        segment = out[offset : offset + width]
        if len(segment) < 4:
            continue
        phase = 2 * np.pi * ACTIVATION_HZ * np.arange(len(segment)) / rate
        tones = np.stack((np.sin(phase), np.cos(phase)), axis=1)
        fit, _, _, _ = np.linalg.lstsq(tones, segment, rcond=None)
        segment -= tones @ fit
    return out
