"""The microphone level meter's arithmetic (CA2): a level in dBFS and a hint for the gain knob."""

import numpy as np
import pytest

from realtime_subtitles.audio.level import CLIP_LEVEL, CLIPPING, FLOOR_DBFS, GOOD, QUIET, QUIET_DBFS, LevelMeter

RATE = 48000


def tone(amplitude, seconds=0.1):
    t = np.arange(int(RATE * seconds)) / RATE
    return (amplitude * np.sin(2 * np.pi * 440 * t)).astype(np.float32)


def test_the_level_is_the_last_block_s_peak_in_dbfs():
    meter = LevelMeter()
    meter.add(tone(0.5), now=1.0)
    assert meter.level() == pytest.approx(-6.02, abs=0.05)


def test_silence_rests_on_the_floor():
    meter = LevelMeter()
    meter.add(np.zeros(4800, dtype=np.float32), now=1.0)
    assert meter.level() == FLOOR_DBFS


def test_speech_at_a_healthy_level_is_good():
    meter = LevelMeter()
    meter.add(tone(0.25), now=1.0)  # about -12 dBFS
    assert meter.hint(now=1.0) == GOOD


def test_a_level_that_stays_low_is_too_quiet():
    meter = LevelMeter()
    for step in range(20):
        meter.add(tone(10 ** ((QUIET_DBFS - 6) / 20)), now=step * 0.1)
    assert meter.hint(now=1.9) == QUIET


def test_one_peak_in_the_hold_time_is_enough_to_not_be_quiet():
    meter = LevelMeter(hold_seconds=2.0)
    meter.add(tone(0.25), now=0.0)
    meter.add(np.zeros(4800, dtype=np.float32), now=1.5)
    assert meter.hint(now=1.5) == GOOD  # a pause between words is not "too quiet"
    assert meter.hint(now=2.5) == QUIET  # the peak is older than the hold time


def test_a_sample_at_full_scale_is_clipping_for_the_hold_time():
    meter = LevelMeter(hold_seconds=2.0)
    meter.add(tone(1.0), now=0.0)
    meter.add(tone(0.25), now=1.0)
    assert meter.hint(now=1.0) == CLIPPING  # clipping wins over a good level
    assert meter.hint(now=2.5) == GOOD


def test_the_clip_level_sits_just_under_full_scale():
    assert 0.95 < CLIP_LEVEL < 1.0
    meter = LevelMeter()
    meter.add(np.array([CLIP_LEVEL], dtype=np.float32), now=0.0)
    assert meter.hint(now=0.0) == CLIPPING


def test_an_empty_block_changes_nothing():
    meter = LevelMeter()
    meter.add(tone(0.5), now=0.0)
    meter.add(np.zeros(0, dtype=np.float32), now=0.05)
    assert meter.level() == pytest.approx(-6.02, abs=0.05)
