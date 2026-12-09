"""Real-time factor and lag, fed at the live pace (RE4, RE7)."""

import numpy as np
import pytest

from realtime_subtitles.pctest import speed

CHUNK = 0.48
TEN_CHUNKS = np.zeros(int(16000 * CHUNK) * 10, dtype=np.float32)  # 4.8 s


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class StubEngine:
    """Each chunk costs a known time on the fake clock."""

    def __init__(self, clock, cost):
        self.clock, self.cost = clock, cost

    def accept(self, samples):
        self.clock.now += self.cost
        return []

    def finish(self):
        self.clock.now += 5  # flushing the end is not part of the live cost
        return []


def run(cost, paced):
    clock = FakeClock()
    _, result = speed.run_stream(StubEngine(clock, cost), TEN_CHUNKS, CHUNK, paced=paced, clock=clock, sleep=clock.sleep)
    return clock, result


def test_the_real_time_factor_is_busy_time_over_audio_time():
    _, result = run(cost=0.12, paced=False)
    assert result.audio_seconds == pytest.approx(4.8)
    assert result.real_time_factor == pytest.approx(0.25)


def test_paced_feeding_takes_as_long_as_the_audio_and_lags_by_one_chunk_cost():
    clock, result = run(cost=0.12, paced=True)
    assert result.real_time_factor == pytest.approx(0.25)
    assert result.max_lag_seconds == pytest.approx(0.12)
    assert clock.now == pytest.approx(4.8 + 0.12 + 5)


def test_a_recognizer_slower_than_real_time_shows_a_growing_lag():
    _, result = run(cost=0.6, paced=True)
    assert result.real_time_factor == pytest.approx(1.25)
    assert result.max_lag_seconds == pytest.approx(0.6 + 9 * 0.12)
