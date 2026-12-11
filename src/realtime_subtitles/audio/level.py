"""The microphone level meter's arithmetic (CA2): a level in dBFS and a hint for the gain knob.

dBFS is decibels below full scale: 0 is the loudest a sample can be, -6 is
half of it. The hint looks back over a hold time, so a pause between words
is not "too quiet" and one clipped peak stays visible long enough to read.
The thresholds are this tool's own working values, not a standard: speech
that peaks above -30 dBFS recognizes well, and a sample within 1% of full
scale has most likely been cut off by the interface's converter.
"""

import math
from collections import deque

import numpy as np

FLOOR_DBFS = -60.0  # the bottom of the meter: quieter counts as silence
QUIET_DBFS = -30.0  # the loudest peak in the hold time below this: too quiet
CLIP_LEVEL = 0.99  # a sample this close to full scale counts as clipping
HOLD_SECONDS = 2.0
GOOD, QUIET, CLIPPING = "good", "quiet", "clipping"


def dbfs(peak: float) -> float:
    return max(FLOOR_DBFS, 20 * math.log10(peak)) if peak > 0 else FLOOR_DBFS


class LevelMeter:
    """Fed blocks of mono samples, oldest first; answers for the newest."""

    def __init__(self, hold_seconds: float = HOLD_SECONDS):
        self._hold = hold_seconds
        self._peaks: deque[tuple[float, float]] = deque()  # (time, peak) of each block in the hold time
        self._level = FLOOR_DBFS

    def add(self, mono: np.ndarray, now: float) -> None:
        if len(mono) == 0:
            return
        peak = float(np.max(np.abs(mono)))
        self._level = dbfs(peak)
        self._peaks.append((now, peak))

    def level(self) -> float:
        """The newest block's peak, in dBFS."""
        return self._level

    def hint(self, now: float) -> str:
        while self._peaks and self._peaks[0][0] < now - self._hold:
            self._peaks.popleft()
        loudest = max((peak for _, peak in self._peaks), default=0.0)
        if loudest >= CLIP_LEVEL:
            return CLIPPING
        return QUIET if dbfs(loudest) < QUIET_DBFS else GOOD
