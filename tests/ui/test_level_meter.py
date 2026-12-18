"""The microphone level meter (CA2): read in shared mode on its own thread, shown as a bar and words."""

import time

import numpy as np

from realtime_subtitles.audio.devices import INPUT, AudioDevice
from realtime_subtitles.audio.level import CLIPPING, FLOOR_DBFS, GOOD
from realtime_subtitles.ui.level_meter import LevelBar, MicLevel, hints

INTERFACE = AudioDevice("Analogue 1 + 2 (USB Interface)", INPUT, 2, 48000, True, 5)


class FakeStream:
    def __init__(self, blocks):
        self.device, self.blocks, self.closed = INTERFACE, list(blocks), False

    def read_ready(self):
        return self.blocks.pop(0) if self.blocks else np.zeros(0, dtype=np.float32)

    def close(self):
        self.closed = True


class FakeHost:
    """Stands in for AudioHost: records what was opened, and whether everything was let go."""

    def __init__(self, blocks=(), refuse=None):
        self.blocks, self.refuse, self.opened, self.closed, self.stream = blocks, refuse, [], False, None

    def __call__(self):
        return self

    def opener(self, kind, name=""):
        def open_device():
            if self.refuse:
                raise self.refuse
            self.opened.append((kind, name))
            self.stream = FakeStream(self.blocks)
            return self.stream

        return open_device

    def close(self):
        self.closed = True


def stereo(left, right, frames=4800):
    block = np.empty(frames * 2, dtype=np.float32)
    block[0::2], block[1::2] = left, right
    return block


def wait_for(qapp, condition, seconds=3.0):
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    return condition()


def test_the_meter_reads_the_chosen_input_channel_of_the_chosen_microphone(qapp):
    host = FakeHost([stereo(0.0, 1.0), stereo(0.25, 0.0)])
    meter, seen = MicLevel(make_host=host), []
    meter.reading.connect(lambda level, hint: seen.append((round(level), hint)))
    meter.start("Analogue 1 + 2 (USB Interface)", "input1")
    assert wait_for(qapp, lambda: len(seen) >= 2)
    meter.stop()
    assert host.opened == [(INPUT, "Analogue 1 + 2 (USB Interface)")]
    assert seen[:2] == [(FLOOR_DBFS, "quiet"), (-12, GOOD)]  # Input 2's full-scale signal is not on Input 1


def test_stopping_lets_go_of_the_device_and_of_portaudio(qapp):
    host = FakeHost([stereo(0.25, 0.25)])
    meter = MicLevel(make_host=host)
    meter.start("", "both")
    assert wait_for(qapp, lambda: host.stream is not None)
    meter.stop()
    assert host.stream.closed and host.closed


def test_a_microphone_that_cannot_be_opened_is_said_not_raised(qapp):
    host = FakeHost(refuse=OSError("the device is in use"))
    meter, problems = MicLevel(make_host=host), []
    meter.problem.connect(problems.append)
    meter.start("Headset", "input1")
    assert wait_for(qapp, lambda: problems)
    meter.stop()
    assert "in use" in problems[0] and host.closed


def test_a_clipped_peak_reaches_the_reading(qapp):
    host = FakeHost([stereo(1.0, 0.0)])
    meter, seen = MicLevel(make_host=host), []
    meter.reading.connect(lambda level, hint: seen.append(hint))
    meter.start("", "input1")
    assert wait_for(qapp, lambda: seen)
    meter.stop()
    assert seen[0] == CLIPPING


def test_every_hint_is_said_in_words(qapp):
    assert set(hints()) == {"good", "quiet", "clipping"}
    assert "gain" in hints()["quiet"] and "gain" in hints()["clipping"]


def test_the_bar_fills_with_the_level(qapp):
    bar = LevelBar()
    bar.set_level(FLOOR_DBFS)
    assert bar.fill() == 0.0
    bar.set_level(-12.0)
    assert 0.79 < bar.fill() < 0.81
    bar.set_level(0.0)
    assert bar.fill() == 1.0
