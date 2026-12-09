"""Opening and reading a device read-only (CA1, CA3; decision D1).

A fake stands in for PyAudioWPatch, so the test checks what the code asks
for without touching a real device.
"""

import numpy as np

from realtime_subtitles.audio import capture
from realtime_subtitles.audio.devices import INPUT, AudioDevice

INTERFACE = AudioDevice("Analogue 1 + 2 (Interface)", INPUT, 2, 48000, True, 3)


class FakeStream:
    def __init__(self, available):
        self.available = available
        self.closed = False

    def get_read_available(self):
        return self.available

    def read(self, frames, exception_on_overflow=True):
        assert 0 < frames <= self.available, "a read must never wait for frames that are not there"
        self.available -= frames
        return np.arange(frames * 2, dtype=np.float32).tobytes()

    def stop_stream(self):
        pass

    def close(self):
        self.closed = True


class FakeAudio:
    def __init__(self, available=0):
        self.opened = []
        self.stream = FakeStream(available)

    def open(self, **kwargs):
        self.opened.append(kwargs)
        return self.stream


def test_a_device_opens_shared_at_its_own_rate_and_channels():
    audio = FakeAudio()
    capture.CaptureStream(audio, INTERFACE)
    request = audio.opened[0]
    assert (request["rate"], request["channels"], request["input_device_index"]) == (48000, 2, 3)
    assert request["input"] is True
    assert not any("host_api_specific_stream_info" in key for key in request)  # shared mode
    assert request.get("stream_callback") is None  # blocking reads, never callbacks (D1)


def test_reading_returns_the_frames_that_are_ready():
    stream = capture.CaptureStream(FakeAudio(available=4), INTERFACE)
    assert np.array_equal(stream.read_ready(), np.arange(8, dtype=np.float32))


def test_reading_with_nothing_ready_returns_at_once():
    # WASAPI loopback delivers nothing while nothing plays (CA4).
    assert capture.CaptureStream(FakeAudio(available=0), INTERFACE).read_ready().size == 0


def test_closing_releases_the_device():
    audio = FakeAudio()
    capture.CaptureStream(audio, INTERFACE).close()
    assert audio.stream.closed
