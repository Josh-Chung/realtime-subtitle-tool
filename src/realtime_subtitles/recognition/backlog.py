"""The audio waiting between a stream's capture thread and its recognizer (RE7).

The capture thread puts 16 kHz audio in as it arrives; the recognizer takes
it out a chunk at a time. Whatever waits in between is the stream's backlog:
past 3 seconds the stream is falling behind, which the user sees as a mark,
never as a silent, growing lag.
"""

import threading
from collections import deque

import numpy as np

FALLING_BEHIND_SECONDS = 3.0  # RE7
# Normally under one 480 ms chunk waits, plus what arrives while it decodes;
# below this the stream has caught up and the mark goes.
CAUGHT_UP_SECONDS = 1.0


class AudioBacklog:
    """A thread-safe queue of audio, measured in seconds."""

    def __init__(self, rate: int = 16000):
        self._rate = rate
        self._pieces: deque[np.ndarray] = deque()
        self._count = 0
        self._closed = False
        self._changed = threading.Condition()
        self.falling_behind = False

    def put(self, samples: np.ndarray) -> None:
        """Capture thread: add audio at the end."""
        if not samples.size:
            return
        with self._changed:
            self._pieces.append(samples)
            self._count += samples.size
            if self._count > FALLING_BEHIND_SECONDS * self._rate:
                self.falling_behind = True
            self._changed.notify()

    def take(self, count: int, timeout: float) -> np.ndarray | None:
        """Recognizer thread: the next count samples, waiting up to timeout.

        None when they have not all arrived yet (nothing is lost). After
        close(), the rest comes out whatever its size, then None.
        """
        with self._changed:
            self._changed.wait_for(lambda: self._count >= count or self._closed, timeout)
            if self._count < count and not (self._closed and self._count):
                return None
            taken = self._take_locked(min(count, self._count))
            if self._count <= CAUGHT_UP_SECONDS * self._rate:
                self.falling_behind = False
            return taken

    def seconds(self) -> float:
        """How much audio is waiting."""
        with self._changed:
            return self._count / self._rate

    @property
    def drained(self) -> bool:
        """Closed, and every sample taken: the recognizer can finish."""
        with self._changed:
            return self._closed and not self._count

    def close(self) -> None:
        """No more audio will come; a waiting take() returns at once."""
        with self._changed:
            self._closed = True
            self._changed.notify_all()

    def _take_locked(self, count: int) -> np.ndarray:
        parts, needed = [], count
        while needed:
            piece = self._pieces.popleft()
            if piece.size > needed:
                self._pieces.appendleft(piece[needed:])
                piece = piece[:needed]
            parts.append(piece)
            needed -= piece.size
        self._count -= count
        return np.concatenate(parts)
