"""The backlog and the falling-behind mark (RE7)."""

import threading
import time

import numpy as np

from realtime_subtitles.recognition.backlog import AudioBacklog

RATE = 16000


def seconds_of(seconds: float, start: int = 0) -> np.ndarray:
    return np.arange(start, start + int(seconds * RATE), dtype=np.float32)


def test_audio_comes_out_in_order_in_the_sizes_asked_for():
    backlog = AudioBacklog(RATE)
    backlog.put(seconds_of(0.25))
    backlog.put(seconds_of(0.25, start=4000))
    first, second = backlog.take(3000, timeout=0), backlog.take(5000, timeout=0)
    assert np.array_equal(np.concatenate([first, second]), seconds_of(0.5))
    assert backlog.seconds() == 0.0


def test_take_waits_for_a_whole_chunk():
    backlog = AudioBacklog(RATE)
    backlog.put(seconds_of(0.1))
    assert backlog.take(RATE, timeout=0.05) is None  # not enough yet, and nothing lost
    threading.Timer(0.05, backlog.put, [seconds_of(0.9, start=1600)]).start()
    started = time.monotonic()
    assert np.array_equal(backlog.take(RATE, timeout=2.0), seconds_of(1.0))
    assert time.monotonic() - started < 1.0


def test_more_than_3_seconds_waiting_raises_the_falling_behind_mark():
    backlog = AudioBacklog(RATE)
    backlog.put(seconds_of(3.0))
    assert not backlog.falling_behind
    backlog.put(seconds_of(0.1))
    assert backlog.falling_behind


def test_the_mark_stays_until_the_stream_has_caught_up():
    backlog = AudioBacklog(RATE)
    backlog.put(seconds_of(3.5))
    backlog.take(int(2.0 * RATE), timeout=0)  # 1.5 s still waiting
    assert backlog.falling_behind
    backlog.take(int(0.6 * RATE), timeout=0)  # 0.9 s waiting: about normal again
    assert not backlog.falling_behind


def test_after_close_take_returns_the_rest_then_nothing():
    backlog = AudioBacklog(RATE)
    backlog.put(seconds_of(0.3))
    backlog.close()
    assert np.array_equal(backlog.take(RATE, timeout=1.0), seconds_of(0.3))
    assert backlog.take(RATE, timeout=1.0) is None


def test_close_wakes_a_waiting_take():
    backlog = AudioBacklog(RATE)
    threading.Timer(0.05, backlog.close).start()
    started = time.monotonic()
    assert backlog.take(RATE, timeout=5.0) is None
    assert time.monotonic() - started < 1.0


def test_drained_only_once_closed_and_empty():
    backlog = AudioBacklog(RATE)
    assert not backlog.drained  # empty, but more may come
    backlog.put(seconds_of(0.1))
    backlog.close()
    assert not backlog.drained  # closed, but audio still waits
    backlog.take(RATE, timeout=0)
    assert backlog.drained
