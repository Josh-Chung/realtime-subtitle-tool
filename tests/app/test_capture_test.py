"""--capture-test: both sources at once, each counted on its own (CA1)."""

import numpy as np

from realtime_subtitles.app import capture_test
from realtime_subtitles.audio.devices import INPUT, LOOPBACK, AudioDevice

SPEAKERS = AudioDevice("Speakers (Interface) [Loopback]", LOOPBACK, 2, 48000, True, 1)
INTERFACE = AudioDevice("Analogue 1 + 2 (Interface)", INPUT, 2, 48000, True, 2)


class ReadyStream:
    """Hands over 4800 stereo frames (0.1 s at 48 kHz) once, then nothing."""

    def __init__(self):
        self.available = 4800

    def get_read_available(self):
        return self.available

    def read(self, frames, exception_on_overflow=True):
        self.available -= frames
        return np.zeros(frames * 2, dtype=np.float32).tobytes()

    def stop_stream(self):
        pass

    def close(self):
        pass


class FakeAudio:
    def __init__(self, refuse_index=None):
        self.refuse_index = refuse_index

    def open(self, **kwargs):
        if kwargs["input_device_index"] == self.refuse_index:
            raise OSError("Device unavailable")
        return ReadyStream()


def test_frames_are_counted_and_converted_to_16_khz():
    reports = capture_test.run_capture_test(FakeAudio(), [SPEAKERS, INTERFACE], seconds=0.05)
    assert [(r.label, r.frames, r.samples_16k) for r in reports] == [("PC audio", 4800, 1600), ("Microphone", 4800, 1600)]


def test_one_source_failing_to_open_does_not_stop_the_other():
    reports = capture_test.run_capture_test(FakeAudio(refuse_index=1), [SPEAKERS, INTERFACE], seconds=0.05)
    pc_audio, microphone = reports
    assert "Device unavailable" in pc_audio.error and pc_audio.frames == 0
    assert microphone.error == "" and microphone.frames == 4800


def test_a_missing_device_is_reported_not_raised():
    pc_audio, microphone = capture_test.run_capture_test(FakeAudio(), [SPEAKERS], seconds=0.05)
    assert microphone.error == "No recording device found" and pc_audio.frames == 4800
