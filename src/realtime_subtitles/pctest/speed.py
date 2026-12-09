"""Real-time factor, measured the way the live pipeline feeds audio (RE4, RE7).

The real-time factor is the time the recognizer spends working divided by the
length of the audio: 0.25 means one second of speech takes 0.25 s to
recognize. Fed at the live pace, each chunk arrives only when it would have
been fully captured, so the laptop sees the same load as in a real session,
idle gaps included. The lag is how long after a chunk was captured its
recognition finished; a lag that keeps growing means the stream is falling
behind (RE7).
"""

import time
from dataclasses import dataclass

import numpy as np

from realtime_subtitles.audio.convert import RECOGNIZER_RATE
from realtime_subtitles.recognition.engine import Engine, RecognitionEvent


@dataclass(frozen=True)
class SpeedResult:
    audio_seconds: float
    busy_seconds: float
    max_lag_seconds: float

    @property
    def real_time_factor(self) -> float:
        return self.busy_seconds / self.audio_seconds


def run_stream(
    engine: Engine,
    samples: np.ndarray,
    chunk_seconds: float,
    paced: bool = True,
    clock=time.perf_counter,
    sleep=time.sleep,
) -> tuple[list[RecognitionEvent], SpeedResult]:
    """Feed 16 kHz samples in chunks; return the events and the speed.

    The final flush (engine.finish) is left out of the timing: a live session
    flushes once, at Stop.
    """
    chunk = int(RECOGNIZER_RATE * chunk_seconds)
    events: list[RecognitionEvent] = []
    busy = max_lag = 0.0
    start = clock()
    for offset in range(0, len(samples), chunk):
        piece = samples[offset : offset + chunk]
        captured = start + (offset + len(piece)) / RECOGNIZER_RATE
        if paced and (wait := captured - clock()) > 0:
            sleep(wait)
        began = clock()
        events += engine.accept(piece)
        done = clock()
        busy += done - began
        max_lag = max(max_lag, done - captured)
    events += engine.finish()
    return events, SpeedResult(len(samples) / RECOGNIZER_RATE, busy, max_lag)
