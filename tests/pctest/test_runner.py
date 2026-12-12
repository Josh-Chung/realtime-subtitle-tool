"""The PC test's run: both streams at once, each test recording scored whole (RE4)."""

import numpy as np
import pytest

from realtime_subtitles.pctest import runner
from realtime_subtitles.pctest.scoring import Score
from realtime_subtitles.recognition.engine import FINAL, PC_AUDIO, RecognitionEvent

SECOND = 16000


def item(name, seconds, reference):
    return runner.TestItem(name, np.ones(int(SECOND * seconds), dtype=np.float32), reference)


class ScriptedEngine:
    """Hands back pre-set finals at the end, as if it had heard them then."""

    def __init__(self, finals):
        self.finals = finals

    def accept(self, samples):
        return []

    def finish(self):
        return [RecognitionEvent(FINAL, text, PC_AUDIO, start, start + 0.5, "") for start, text in self.finals]


def test_the_reference_is_the_numbered_lines_of_the_reading_script():
    script = "# Script\n\nRead slowly.\n\n## 2. Bitcoin\n\n1. 今天 check 了 email。\n2. OK.\n"
    assert runner.reference_from_script(script) == "今天 check 了 email。\nOK."


def test_struck_out_words_were_not_said_and_highlighted_words_were_added():
    script = "1. ~~今天早上我先~~ check ==了==一下 email。\n2. 你把 link ==发==发到 group。\n"
    assert runner.reference_from_script(script) == "check 了一下 email。\n你把 link 发发到 group。"


def test_a_stream_repeats_its_recordings_for_the_seconds_asked_and_keeps_the_first_pass_spans():
    items = [item("a", 1, "x"), item("b", 1, None)]  # one pass: 1 s + 2 s gap + 1 s + 2 s gap
    audio, spans = runner.build_stream(items, seconds=10)
    assert spans == [("a", 0.0, 1.0), ("b", 3.0, 4.0)]
    assert len(audio) == 10 * SECOND == runner.stream_seconds(items, 10) * SECOND  # not rounded up to 12 s
    assert np.array_equal(audio[6 * SECOND:], audio[:4 * SECOND])  # the second pass, cut where the time ends


def test_a_stream_shorter_than_its_recordings_still_plays_one_whole_pass():
    items = [item("a", 1, "x"), item("b", 1, None)]
    audio, _ = runner.build_stream(items, seconds=2)
    assert len(audio) == 6 * SECOND == runner.stream_seconds(items, 2) * SECOND


def test_each_recording_is_scored_whole_against_its_own_reference_first_pass_only():
    items = [item("own-speech", 1, "你好 world"), item("pc-audio", 1, None), item("ascend", 1, "good 早上")]
    audio, spans = runner.build_stream(items, seconds=20)
    finals = [(0.2, "你好"), (0.7, "world"), (3.1, "ignored: no reference"), (6.2, "good 晚上"), (9.5, "a repeat, not scored")]
    scores = runner.score_items(ScriptedEngine(finals).finish(), items, spans)
    assert scores == {"own-speech": Score(0, 3), "ascend": Score(1, 3)}


def test_one_candidate_runs_both_streams_side_by_side_and_reports_each():
    streams = {PC_AUDIO: [item("ascend", 1, "good 早上")], "microphone": [item("own-speech", 1, "你好 world")]}
    engines = {PC_AUDIO: ScriptedEngine([(0.1, "good 早上")]), "microphone": ScriptedEngine([(0.1, "你好")])}
    result = runner.run_candidate(engines, streams, seconds=2, chunk_seconds=0.48, paced=False)
    assert result.scores == {"ascend": Score(0, 3), "own-speech": Score(1, 3)}
    assert set(result.speed) == {PC_AUDIO, "microphone"}
    assert result.speed[PC_AUDIO].audio_seconds == pytest.approx(3.0)  # one pass: 1 s + a 2 s gap


def outcome(rtf, rate):
    return runner.Outcome(worst_real_time_factor=rtf, mixed_error_rate=rate)


def test_the_lowest_error_rate_among_fast_enough_candidates_wins():
    outcomes = {"default": outcome(0.6, 0.10), "b": outcome(0.3, 0.15), "c": outcome(0.4, 0.12)}
    assert runner.decide(outcomes, default="default") == "c"


def test_the_default_wins_a_tie_within_one_point():
    assert runner.decide({"default": outcome(0.3, 0.125), "b": outcome(0.3, 0.12)}, default="default") == "default"
    assert runner.decide({"default": outcome(0.3, 0.14), "b": outcome(0.3, 0.12)}, default="default") == "b"


def test_no_winner_when_no_candidate_passes_the_speed_bar():
    assert runner.decide({"default": outcome(0.7, 0.1), "b": outcome(0.51, 0.1)}, default="default") is None


def test_exactly_one_point_apart_is_still_a_tie():
    assert runner.decide({"default": outcome(0.3, 0.13), "b": outcome(0.3, 0.12)}, default="default") == "default"
