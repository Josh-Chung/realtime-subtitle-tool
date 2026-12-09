"""Silence watchdog (CA4).

WASAPI loopback delivers nothing while nothing plays, so PC audio would fall
behind the clock: the last sentence would never end, and a recording would
drift out of step with the microphone. The watchdog fills such a gap with
silence, keeping the stream in step with the wall clock.
"""

# Packets normally arrive every few milliseconds; a gap longer than this
# means nothing is playing. The slack also absorbs ordinary buffering.
SLACK_SECONDS = 0.1


def silence_frames_needed(elapsed_seconds: float, frames_written: int, rate: int) -> int:
    """Frames of silence that bring the stream back to the clock, less the slack."""
    behind = int(elapsed_seconds * rate) - frames_written - int(SLACK_SECONDS * rate)
    return max(0, behind)
