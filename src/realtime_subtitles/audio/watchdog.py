"""Silence watchdog (CA4).

WASAPI loopback delivers nothing while nothing plays, so PC audio would fall
behind the clock: the last sentence would never end, and a recording would
drift out of step with the microphone. The watchdog fills such a gap with
silence, keeping the stream in step with the wall clock.

It fills only once packets have stopped, never while they flow: sound
reaches the reader a little after it plays, so a playing stream is always
a little behind the clock, and silence cut in there is a click in the file
(MEMORY.md Error Memory, gaps in PC audio).
"""

# Packets normally arrive every few milliseconds; none for longer than this
# means nothing is playing.
SLACK_SECONDS = 0.1


def silence_frames_needed(elapsed_seconds: float, frames_written: int, rate: int, quiet_seconds: float) -> int:
    """Frames of silence that bring the stream to the clock, once no packet has come for quiet_seconds."""
    if quiet_seconds <= SLACK_SECONDS:
        return 0  # still playing: the next packet is on its way
    return max(0, int(elapsed_seconds * rate) - frames_written)
