"""The public test slice: mixed-language clips, the same every time (RE4)."""

import numpy as np

from realtime_subtitles.pctest.test_set import Clip, choose_clips, join_clips


def clip(clip_id, language, seconds):
    return Clip(clip_id, language, f"text of {clip_id}", np.ones(int(16000 * seconds), dtype=np.float32))


def test_only_mixed_clips_are_chosen_spread_evenly_over_the_whole_set():
    clips = [clip(name, "mixed", 1) for name in "jihgfedcba"] + [clip("x", "zh", 9)]
    assert [c.clip_id for c in choose_clips(clips, seconds=5)] == ["a", "c", "e", "g", "i"]


def test_a_slice_longer_than_the_set_takes_every_mixed_clip():
    assert [c.clip_id for c in choose_clips([clip("b", "mixed", 1), clip("a", "mixed", 1)], seconds=60)] == ["a", "b"]


def test_clips_are_joined_with_a_second_of_silence_and_their_times_kept():
    audio, spans = join_clips([clip("a", "mixed", 2), clip("b", "mixed", 3)], gap_seconds=1.0)
    assert len(audio) == 16000 * (2 + 1 + 3 + 1)
    assert spans == [("a", 0.0, 2.0), ("b", 3.0, 6.0)]
    assert not audio[32000:48000].any()
