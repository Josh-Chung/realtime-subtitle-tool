"""Noticing device changes (CA5)."""

import threading
import time

from realtime_subtitles.audio.core_audio import Endpoints
from realtime_subtitles.audio.device_monitor import DeviceMonitor
from realtime_subtitles.infra import log

SPEAKERS = Endpoints(("speakers", "speakers", "mic", "mic"), frozenset({"speakers", "mic"}))
HEADPHONES = Endpoints(("headphones", "headphones", "mic", "mic"), frozenset({"speakers", "headphones", "mic"}))


class Readings:
    """Returns each reading in turn, then the last one forever; an exception is raised instead."""

    def __init__(self, *readings):
        self.readings, self.calls = list(readings), 0

    def __call__(self):
        self.calls += 1
        reading = self.readings.pop(0) if len(self.readings) > 1 else self.readings[0]
        if isinstance(reading, Exception):
            raise reading
        return reading


def watch(readings, seconds, poll=0.05):
    changes, changed = [], threading.Event()

    def on_change(before, after):
        changes.append((before, after))
        changed.set()

    monitor = DeviceMonitor(on_change, readings, poll_seconds=poll)
    monitor.start()
    changed.wait(seconds)
    time.sleep(min(3 * poll, 0.3))  # room for any extra, wrong call
    started = time.monotonic()
    monitor.stop()
    return changes, time.monotonic() - started


def test_a_change_is_reported_once_with_what_it_was_and_is():
    changes, _ = watch(Readings(SPEAKERS, SPEAKERS, HEADPHONES), seconds=2.0)
    assert changes == [(SPEAKERS, HEADPHONES)]


def test_nothing_is_reported_while_nothing_changes():
    changes, _ = watch(Readings(SPEAKERS), seconds=0.3)
    assert changes == []


def test_a_failed_read_is_logged_and_watching_goes_on(tmp_path):
    path = log.start_log_file(tmp_path)
    try:
        changes, _ = watch(Readings(SPEAKERS, OSError(-2147023728, "not found"), HEADPHONES), seconds=2.0)
        for handler in log._logger.handlers:
            handler.flush()
        assert changes == [(SPEAKERS, HEADPHONES)]
        assert "device_watch_failed error=\"OSError\"" in path.read_text(encoding="utf-8")
    finally:
        log.stop_log_file()


def test_stop_returns_promptly_even_with_a_long_poll():
    _, took = watch(Readings(SPEAKERS), seconds=0.1, poll=5.0)
    assert took < 1.0
