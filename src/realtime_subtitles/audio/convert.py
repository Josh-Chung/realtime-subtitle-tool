"""The tool's own copy of the audio, converted for the recognizer (CA2, CA3).

A device delivers interleaved float32 frames at its own rate and channel
count; nothing here touches the device. The result is mono float32.
"""

from math import ceil, floor, gcd, pi

import numpy as np

RECOGNIZER_RATE = 16000  # samples per second the recognizer reads

# Low-pass filter for resampling: pass speech up to 45% of the lower rate
# (7.2 kHz for 16 kHz) and stop what that rate cannot hold. FILTER_ZEROS sets
# its length: more zeros, a sharper cut-off, more work per sample.
CUTOFF_FRACTION = 0.45
FILTER_ZEROS = 8
BLOCK_SAMPLES = 2**15  # inputs per step: the weights are gathered per output, so memory grows with the step

# Which channels of a device become the mono signal (Settings Contract
# `[microphone] input_channel`; PC audio always uses ALL_CHANNELS).
INPUT_1 = "input1"
INPUT_2 = "input2"
BOTH = "both"
ALL_CHANNELS = "all"


def to_mono(frames: np.ndarray, channels: int, choice: str) -> np.ndarray:
    """Pick or mix channels from interleaved frames.

    Never averages channels the user did not choose: a voice on Input 1
    averaged with an empty Input 2 would lose half its level (CA2).
    """
    per_channel = np.asarray(frames, dtype=np.float32).reshape(-1, channels)
    if channels == 1:
        return per_channel[:, 0].copy()
    if choice == INPUT_1:
        return per_channel[:, 0].copy()
    if choice == INPUT_2:
        return per_channel[:, 1].copy()
    if choice == BOTH:
        return per_channel[:, :2].mean(axis=1, dtype=np.float32)
    if choice == ALL_CHANNELS:
        return per_channel.mean(axis=1, dtype=np.float32)
    raise ValueError(f"unknown input channel choice: {choice!r}")


class Resampler:
    """Converts one stream to 16 kHz, chunk by chunk (CA3).

    Each output sample is a weighted sum of the input samples around its
    time. The weights are a low-pass filter (a sinc shaped by a Hann window),
    so sound the lower rate cannot hold is removed instead of folding down
    as a false tone (aliasing). Feeding audio in chunks gives the same output
    as feeding it all at once.
    """

    def __init__(self, rate_in: int):
        self._passthrough = rate_in == RECOGNIZER_RATE
        self._received = 0  # input samples received
        self._emitted = 0  # output samples produced
        if self._passthrough:
            return
        divisor = gcd(rate_in, RECOGNIZER_RATE)
        # Output sample n sits at input position n * down / up; the weights
        # repeat every `up` outputs, so one weight row per phase is enough.
        self._up, self._down = RECOGNIZER_RATE // divisor, rate_in // divisor
        cutoff = CUTOFF_FRACTION * min(rate_in, RECOGNIZER_RATE)
        half_width = FILTER_ZEROS / (2 * cutoff)  # seconds on each side
        firsts, rows = [], []
        for phase in range(self._up):
            t = phase / RECOGNIZER_RATE
            first = ceil((t - half_width) * rate_in)
            last = floor((t + half_width) * rate_in)
            tau = t - np.arange(first, last + 1) / rate_in
            window = 0.5 + 0.5 * np.cos(pi * tau / half_width)
            rows.append(2 * cutoff * np.sinc(2 * cutoff * tau) * window / rate_in)
            firsts.append(first)
        self._width = max(len(row) for row in rows)
        self._weights = np.zeros((self._up, self._width))
        for phase, row in enumerate(rows):
            self._weights[phase, : len(row)] = row
        self._firsts = np.array(firsts)
        # Silence before the stream starts, so the first outputs have inputs.
        self._buffer_start = min(0, firsts[0])  # input index of _buffer[0]
        self._buffer = np.zeros(-self._buffer_start, dtype=np.float32)

    def process(self, samples: np.ndarray) -> np.ndarray:
        """Take the next mono chunk; return every output it completes."""
        samples = np.asarray(samples, dtype=np.float32)
        if len(samples) > BLOCK_SAMPLES:  # a whole recording at once: step through it
            steps = range(0, len(samples), BLOCK_SAMPLES)
            return np.concatenate([self.process(samples[i : i + BLOCK_SAMPLES]) for i in steps])
        self._received += len(samples)
        if self._passthrough:
            return samples.copy()
        self._buffer = np.concatenate([self._buffer, samples])
        return self._emit(limit=None)

    def flush(self) -> np.ndarray:
        """End of the stream: return the outputs still waiting for input."""
        if self._passthrough:
            return np.zeros(0, dtype=np.float32)
        total = -(-self._received * self._up // self._down)  # ceiling division
        self._buffer = np.concatenate([self._buffer, np.zeros(self._width, dtype=np.float32)])
        return self._emit(limit=total)

    def _first_input(self, outputs: np.ndarray) -> np.ndarray:
        return (outputs // self._up) * self._down + self._firsts[outputs % self._up]

    def _emit(self, limit: int | None) -> np.ndarray:
        buffer_end = self._buffer_start + len(self._buffer)
        upper = buffer_end * self._up // self._down + 2
        if limit is not None:
            upper = min(upper, limit)
        outputs = np.arange(self._emitted, max(self._emitted, upper))
        firsts = self._first_input(outputs)
        ready = firsts + self._width <= buffer_end
        outputs, firsts = outputs[ready], firsts[ready]
        if len(outputs) == 0:
            return np.zeros(0, dtype=np.float32)
        positions = (firsts - self._buffer_start)[:, None] + np.arange(self._width)
        result = np.einsum("ij,ij->i", self._buffer[positions], self._weights[outputs % self._up])
        self._emitted = int(outputs[-1]) + 1
        keep_from = int(self._first_input(np.array([self._emitted]))[0])
        self._buffer = self._buffer[keep_from - self._buffer_start :]
        self._buffer_start = keep_from
        return result.astype(np.float32)
