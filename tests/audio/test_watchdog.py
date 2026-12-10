"""Silence watchdog: WASAPI loopback goes quiet while nothing plays (CA4)."""

from realtime_subtitles.audio.watchdog import SLACK_SECONDS, silence_frames_needed


def test_no_silence_while_packets_are_only_a_little_late():
    assert silence_frames_needed(elapsed_seconds=1.0, frames_written=48000 - 2400, rate=48000) == 0


def test_a_gap_longer_than_the_slack_is_filled_up_to_the_slack():
    needed = silence_frames_needed(elapsed_seconds=2.0, frames_written=48000, rate=48000)
    assert needed == 48000 - int(SLACK_SECONDS * 48000)


def test_a_stream_ahead_of_the_clock_needs_no_silence():
    assert silence_frames_needed(elapsed_seconds=1.0, frames_written=50000, rate=48000) == 0
