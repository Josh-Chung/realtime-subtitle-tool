"""The one PortAudio instance capture uses, restarted when devices change (CA5).

PortAudio reads Windows' device list once, when it starts. To see a device
that came, went or became the default, it must be stopped and started again
(about 0.1 s on the target PC, MEMORY.md D1), and stopping it frees every
stream it has. So the host first closes each of its streams under that
stream's own lock -- a read in progress on another thread finishes first,
and no read can touch a freed stream -- then restarts PortAudio and lists
the devices afresh. A stream closed this way raises DevicesChanged on its
next read, and its worker reopens the device at once.
"""

import threading

from realtime_subtitles.audio.capture import CaptureStream
from realtime_subtitles.audio.devices import DeviceMissing, find_device, list_wasapi_devices


class DevicesChanged(OSError):
    """PortAudio restarted to see a device change: open the device again now (CA5)."""


def _start_portaudio():
    import pyaudiowpatch as pyaudio

    return pyaudio.PyAudio()


class HostStream:
    """An open device that the host can close from another thread, safely."""

    def __init__(self, inner, on_close=lambda stream: None):
        self.device = inner.device
        self._inner = inner
        self._on_close = on_close
        self._lock = threading.Lock()
        self._closed = False
        self._closed_by_restart = False

    def read_ready(self):
        with self._lock:
            if self._closed_by_restart:
                raise DevicesChanged("Windows' audio devices changed")
            if self._closed:
                raise OSError("the stream is closed")
            return self._inner.read_ready()

    def close(self) -> None:
        with self._lock:
            self._close_locked()
        self._on_close(self)  # after this stream's lock is released: locks are only ever taken host first

    def close_for_restart(self) -> None:
        with self._lock:
            self._closed_by_restart = True
            try:
                self._close_locked()
            except OSError:  # an unplugged device may fail even to close; PortAudio's stop frees it anyway
                pass

    def _close_locked(self) -> None:
        if not self._closed:
            self._closed = True
            self._inner.close()


class AudioHost:
    """Opens devices through one PortAudio instance; restart() makes it see device changes."""

    def __init__(self, start_portaudio=_start_portaudio, list_devices=list_wasapi_devices, open_stream=CaptureStream):
        self._start_portaudio = start_portaudio
        self._list_devices = list_devices
        self._open_stream = open_stream
        self._lock = threading.Lock()
        self._streams: set[HostStream] = set()  # every open stream, until it is closed
        self._audio = start_portaudio()
        self._devices = list_devices(self._audio)

    def opener(self, kind: str, name: str = ""):
        """A function that opens this device afresh each call: by name, or Windows' default when name is "" (CA1)."""

        def open_device() -> HostStream:
            with self._lock:
                device = find_device(self._devices, kind, name)
                if device is None:
                    raise DeviceMissing(name or f"no {kind} device")
                stream = HostStream(self._open_stream(self._audio, device), self._forget)
                self._streams.add(stream)
                return stream

        return open_device

    def _forget(self, stream: HostStream) -> None:
        with self._lock:
            self._streams.discard(stream)

    def restart(self) -> None:
        """Close every stream, restart PortAudio, list the devices again."""
        with self._lock:
            for stream in list(self._streams):
                stream.close_for_restart()
            self._streams.clear()
            self._audio.terminate()
            self._audio = self._start_portaudio()
            self._devices = self._list_devices(self._audio)

    def close(self) -> None:
        """Release every device and PortAudio itself, at app exit."""
        with self._lock:
            for stream in list(self._streams):
                stream.close_for_restart()
            self._streams.clear()
            self._audio.terminate()
