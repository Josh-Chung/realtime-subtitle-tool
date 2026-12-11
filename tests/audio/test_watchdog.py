"""Silence watchdog: WASAPI loopback goes quiet while nothing plays (CA4)."""

from realtime_subtitles.audio.watchdog import SLACK_SECONDS, silence_frames_needed


def test_no_silence_while_packets_flow_even_when_the_stream_is_behind_the_clock():
    # a gap cut into sound that is still playing is a click in the file
    assert silence_frames_needed(elapsed_seconds=1.0, frames_written=48000 - 9600, rate=48000, quiet_seconds=0.02) == 0


def test_once_packets_stop_for_longer_than_the_slack_silence_brings_the_stream_to_the_clock():
    needed = silence_frames_needed(elapsed_seconds=2.0, frames_written=48000, rate=48000,
                                   quiet_seconds=SLACK_SECONDS + 0.02)
    assert needed == 48000


def test_a_stream_ahead_of_the_clock_needs_no_silence():
    assert silence_frames_needed(elapsed_seconds=1.0, frames_written=50000, rate=48000, quiet_seconds=1.0) == 0
