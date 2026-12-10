"""Watches Windows' audio devices (CA5).

Neither WASAPI nor PortAudio tells a running program that a device came or
went, or that the Windows default changed. The monitor reads the endpoints
about once a second on its own COM thread and calls on_change(before, after)
when they differ; the caller then restarts PortAudio, and each stream
reopens its device -- within about 2 seconds of the change in all.
"""

import threading

from realtime_subtitles.audio import core_audio
from realtime_subtitles.infra.log import log_event

POLL_SECONDS = 1.0


class DeviceMonitor:
    def __init__(self, on_change, read=core_audio.endpoints, poll_seconds: float = POLL_SECONDS):
        self._on_change = on_change  # (before, after) -> None, called on the monitor's thread
        self._read = read  # () -> core_audio.Endpoints, called on the monitor's COM thread
        self._poll_seconds = poll_seconds
        self._stopping = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="device-monitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stopping.set()
        if self._thread is not None:
            self._thread.join()

    def _run(self) -> None:
        with core_audio.com_apartment():
            last = self._read_safely()
            while not self._stopping.wait(self._poll_seconds):
                now = self._read_safely()
                if now is None:
                    continue
                if last is not None and now != last:
                    try:
                        self._on_change(last, now)
                    except Exception as error:  # a failed restart must not end the watching
                        log_event("device_watch_failed", error=type(error).__name__)
                last = now

    def _read_safely(self):
        try:
            return self._read()
        except Exception as error:  # e.g. the audio service restarting; try again next time
            log_event("device_watch_failed", error=type(error).__name__)
            return None
