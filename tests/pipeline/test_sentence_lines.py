"""One sentence per line (docs/one-sentence-per-line.md): where a line is cut,
and the wrapper that turns an engine's running text into one-sentence lines."""

import re
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from realtime_subtitles.app.main import decode_wav
from realtime_subtitles.app.record import default_folder
from realtime_subtitles.pipeline.sentence_lines import COMMAS, EARLY_COMMA, LIMIT, SentenceLines, cut_points, width
from realtime_subtitles.recognition import models
from realtime_subtitles.recognition.engine import FINAL, PARTIAL, PC_AUDIO, RecognitionEvent
from realtime_subtitles.recognition.sherpa_engine import create_engine

WORDS_16 = " ".join(["word"] * 16)  # 32 wide
WORDS_25_COMMA_AFTER_15 = " ".join([f"w{i}" for i in range(1, 16)]) + ", " + " ".join([f"w{i}" for i in range(16, 26)])

CUTS = [
    ("A。B", ["A。", "B"]),
    ("你好吗？我很好！谢谢", ["你好吗？", "我很好！", "谢谢"]),
    ("Hello. World", ["Hello.", "World"]),
    ("Hello.", ["Hello."]),  # the period may still grow into 3.5: no cut until a space follows
    ("It costs 3.5 dollars. OK", ["It costs 3.5 dollars.", "OK"]),
    ("Really?! Yes", ["Really?!", "Yes"]),
    # a comma cuts at once when the part before it is wider than 30, before the sentence passes 40
    ("一" * 31 + "，" + "二" * 5, ["一" * 31 + "，", "二" * 5]),
    ("四" * 50 + "，" + "五" * 5, ["四" * 50 + "，", "五" * 5]),  # past 40 with no comma before: the first comma after
    (WORDS_16 + ", next", [WORDS_16 + ",", "next"]),
    (WORDS_16 + ",", [WORDS_16 + ","]),  # an English comma waits for the space after it
    # otherwise, wider than 40: cut after the last comma that keeps the first part within 40
    ("一" * 25 + "，" + "二" * 10 + "，" + "三" * 15, ["一" * 25 + "，" + "二" * 10 + "，", "三" * 15]),
    ("四" * 50, ["四" * 50]),  # no comma: stays whole
    ("一" * 40 + "，" + "二" * 5, ["一" * 40 + "，", "二" * 5]),  # exactly 40 fits
    ("一" * 30 + "，" + "二" * 11, ["一" * 30 + "，", "二" * 11]),  # 41 is too wide
    ("好。，" + "一" * 45, ["好。", "，" + "一" * 45]),  # a comma with no words before it is no place to cut
    ("！你好", ["！你好"]),  # nor is an end mark: it joins the sentence after it
    ("一" * 30 + "，" + "二" * 30 + "，" + "三" * 30, ["一" * 30 + "，", "二" * 30 + "，", "三" * 30]),
    ("五" * 30 + "，" + "六" * 5, ["五" * 30 + "，" + "六" * 5]),  # 30 before it, within 40: the comma stays inside
    # 60 wide, commas at 20 and 45: cut after 20 once past 40; the rest is measured from the cut, so 45 is only 25
    ("一" * 20 + "，" + "二" * 25 + "，" + "三" * 15, ["一" * 20 + "，", "二" * 25 + "，" + "三" * 15]),
    # an English word is 2 wide; an English comma counts only before a space
    (WORDS_25_COMMA_AFTER_15, [WORDS_25_COMMA_AFTER_15.split(", ")[0] + ",", WORDS_25_COMMA_AFTER_15.split(", ")[1]]),
    (" ".join(["word"] * 12 + ["1,000"] + ["word"] * 12), [" ".join(["word"] * 12 + ["1,000"] + ["word"] * 12)]),
]


def pieces(text: str) -> list[str]:
    ends = cut_points(text) + [len(text)]
    starts = [0] + ends[:-1]
    return [text[a:b].strip() for a, b in zip(starts, ends) if text[a:b].strip()]


@pytest.mark.parametrize(("text", "expected"), CUTS)
def test_a_line_is_cut_at_each_sentence_end_and_a_long_sentence_at_its_last_comma_that_fits(text, expected):
    assert pieces(text) == expected


@pytest.mark.parametrize(("text", "expected"), CUTS)
def test_cutting_never_drops_adds_or_changes_a_word(text, expected):
    assert "".join("".join(pieces(text)).split()) == "".join(text.split())  # spaces aside


def test_a_cut_never_moves_as_the_text_grows():
    text = ("一" * 31 + "，" + "二" * 20 + "，" + "三" * 25 + "。" + "四" * 45 + "，" + "五" * 5 + "，" + "六" * 3 + "。"
            + WORDS_16 + ", and then more words come")
    whole = cut_points(text)
    for end in range(1, len(text) + 1):
        found = cut_points(text[:end])
        assert whole[:len(found)] == found, end
    # past 30 at once; past 40 at its last comma; an end; the first comma after 45 with none; an end; an English comma
    assert whole == [32, 53, 79, 125, 135, 135 + len(WORDS_16) + 1]


def p(text, start, end):
    return RecognitionEvent(PARTIAL, text, PC_AUDIO, start, end, "zh")


def f(text, start, end):
    return RecognitionEvent(FINAL, text, PC_AUDIO, start, end, "zh")


class ScriptedEngine:
    """Gives one prepared list of events per accept(), then its closing events at finish()."""

    def __init__(self, steps, closing=()):
        self.steps, self.closing = list(steps), list(closing)

    def accept(self, samples):
        return self.steps.pop(0) if self.steps else []

    def finish(self):
        return self.closing


def run(steps, closing=()):
    """Every step's events from the wrapped engine, one list per step, then finish()'s."""
    lines = SentenceLines(ScriptedEngine(steps, closing))
    return [lines.accept(None) for _ in steps] + [lines.finish()]


def shape(events):
    return [(e.kind, e.text, round(e.start, 3), round(e.end, 3)) for e in events]


def test_a_sentence_closes_as_a_final_the_moment_its_end_mark_appears_and_the_rest_stays_open():
    out = run([[p("你好", 0.5, 1.0)], [p("你好。我们", 0.5, 1.5)]], [f("你好。我们走。", 0.5, 2.5)])
    assert [shape(step) for step in out] == [
        [(PARTIAL, "你好", 0.5, 1.0)],
        [(FINAL, "你好。", 0.5, 1.5), (PARTIAL, "我们", 1.0, 1.5)],  # 我们 starts where "你好" ended (RE8)
        [(FINAL, "我们走。", 1.0, 2.5)],
    ]


def test_an_english_period_waits_for_the_space_after_it():
    out = run([[p("Hello.", 0.0, 1.0)], [p("Hello. World", 0.0, 1.5)]])
    assert [shape(step) for step in out] == [
        [(PARTIAL, "Hello.", 0.0, 1.0)],
        [(FINAL, "Hello.", 0.0, 1.5), (PARTIAL, "World", 1.0, 1.5)],
        [],
    ]


def test_an_english_period_ending_the_engine_line_is_cut_there():
    out = run([[p("Yes. Hello.", 0.0, 1.0)]], [f("Yes. Hello.", 0.0, 1.2)])
    assert [shape(step) for step in out] == [
        [(FINAL, "Yes.", 0.0, 1.0), (PARTIAL, "Hello.", 0.0, 1.0)],  # "Hello." may still grow: not cut yet
        [(FINAL, "Hello.", 0.0, 1.2)],
    ]


def test_a_partial_that_only_ends_a_sentence_closes_it_with_nothing_left_open():
    out = run([[p("你好", 0.5, 1.0)], [p("你好。", 0.5, 1.5)], [p("你好。", 0.5, 1.8)], [p("你好。我们", 0.5, 2.0)]])
    assert [shape(step) for step in out] == [
        [(PARTIAL, "你好", 0.5, 1.0)],
        [(FINAL, "你好。", 0.5, 1.5)],
        [],
        [(PARTIAL, "我们", 1.8, 2.0)],  # starts where the last partial without it ended
        [],
    ]


def test_cutting_a_20_second_line_takes_under_a_millisecond():
    started = time.perf_counter()
    for _ in range(20):
        cut_points("四" * 300)  # no comma: the widest a line gets before the recognizer's 20 s limit
    assert (time.perf_counter() - started) / 20 < 0.001


def test_sentences_closing_at_once_share_their_time_by_width():
    out = run([[p("好。你好。我们", 0.0, 3.0)]])
    # no earlier partial bounds 我们: it starts no earlier than the piece before it, so spoken order holds
    assert shape(out[0]) == [(FINAL, "好。", 0.0, 1.0), (FINAL, "你好。", 1.0, 3.0), (PARTIAL, "我们", 1.0, 3.0)]


def test_a_long_sentence_is_cut_at_its_comma_while_it_streams():
    text = "一" * 30 + "，" + "二" * 15
    out = run([[p(text, 0.0, 4.0)]])
    assert shape(out[0]) == [(FINAL, "一" * 30 + "，", 0.0, 4.0), (PARTIAL, "二" * 15, 0.0, 4.0)]


def test_a_comma_past_30_closes_its_piece_the_moment_it_appears():
    out = run([[p("一" * 31, 0.0, 3.0)], [p("一" * 31 + "，二", 0.0, 3.5)]])
    assert [shape(step) for step in out] == [
        [(PARTIAL, "一" * 31, 0.0, 3.0)],
        [(FINAL, "一" * 31 + "，", 0.0, 3.5), (PARTIAL, "二", 3.0, 3.5)],  # 二 starts where the last partial ended
        [],
    ]


def test_a_sentence_60_wide_is_cut_the_same_streamed_or_in_one_final():
    """The M3 gate's RE8 example: commas at 20 and 45 give a cut after 20, and none at 45, either way."""
    text = "一" * 20 + "，" + "二" * 25 + "，" + "三" * 15
    expected = ["一" * 20 + "，", "二" * 25 + "，" + "三" * 15]
    streamed = run([[p(text[:n], 0.0, n / 4)] for n in range(1, len(text) + 1)], [f(text, 0.0, len(text) / 4)])
    in_one_final = run([[f(text, 0.0, len(text) / 4)]])
    for out in (streamed, in_one_final):
        assert [e.text for step in out for e in step if e.kind == FINAL] == expected


def test_a_final_from_an_engine_without_partials_is_cut_and_shares_its_time_by_width():
    out = run([[f("第一句。第二句话。", 1.0, 4.0)]])
    assert shape(out[0]) == [(FINAL, "第一句。", 1.0, 2.286), (FINAL, "第二句话。", 2.286, 4.0)]


def test_once_a_partial_changes_closed_text_lines_close_only_with_the_engines_final():
    out = run([[p("你好", 0.0, 1.0)], [p("你好。我们", 0.0, 1.5)], [p("您好。我们去", 0.0, 2.0)],
               [p("您好。我们去。他们", 0.0, 2.5)]], [f("您好。我们去。他们来。", 0.0, 3.0)])
    assert [shape(step) for step in out] == [
        [(PARTIAL, "你好", 0.0, 1.0)],
        [(FINAL, "你好。", 0.0, 1.5), (PARTIAL, "我们", 1.0, 1.5)],
        [(PARTIAL, "我们去", 1.0, 2.0)],
        [(PARTIAL, "我们去。他们", 1.0, 2.5)],  # no early close: that text may not be fixed
        [(FINAL, "我们去。", 1.0, 2.0), (FINAL, "他们来。", 2.0, 3.0)],
    ]


def test_a_rewrite_the_final_undoes_loses_or_doubles_no_word():
    out = run([[p("你好", 0.0, 1.0)], [p("你好。我们", 0.0, 1.5)], [p("您好。我们去", 0.0, 2.0)]],
              [f("你好。我们去。", 0.0, 2.5)])
    finals = [e.text for step in out for e in step if e.kind == FINAL]
    assert "".join(finals) == "你好。我们去。"


def test_a_rewrite_the_final_keeps_leaves_the_sent_pieces_and_the_rest_starts_after_as_many_words():
    # "Hello there." was sent; the engine rewords it. Its two words are skipped, with the mark after them (RE8),
    # never as many characters, which here would cut into "We".
    out = run([[p("Hello", 0.0, 1.0)], [p("Hello there. We", 0.0, 1.5)], [p("Hi there. We go", 0.0, 2.0)]],
              [f("Hi there. We go.", 0.0, 2.5)])
    assert [shape(step) for step in out] == [
        [(PARTIAL, "Hello", 0.0, 1.0)],
        [(FINAL, "Hello there.", 0.0, 1.5), (PARTIAL, "We", 1.0, 1.5)],
        [(PARTIAL, "We go", 1.0, 2.0)],
        [(FINAL, "We go.", 1.0, 2.5)],
    ]


def test_each_utterance_starts_afresh_after_the_engines_final():
    out = run([[p("你好。我们", 0.0, 1.5)], [f("你好。我们走。", 0.0, 2.0), p("他们", 3.0, 3.5)]])
    assert shape(out[1]) == [(FINAL, "我们走。", 0.0, 2.0), (PARTIAL, "他们", 3.0, 3.5)]


def test_source_and_language_pass_through_and_times_never_go_back():
    out = run([[p("好。你好。我们", 0.0, 3.0)], [p("好。你好。我们走。他", 0.0, 4.0)]], [f("好。你好。我们走。他来。", 0.0, 5.0)])
    events = [event for step in out for event in step]
    assert {(e.source, e.language) for e in events} == {(PC_AUDIO, "zh")}
    finals = [e for e in events if e.kind == FINAL]
    assert all(e.end >= e.start for e in events)
    assert [e.start for e in finals] == sorted(e.start for e in finals)
    assert "".join(e.text for e in finals) == "好。你好。我们走。他来。"


# The user's switch (Settings Contract row 17): it applies at the end of the line in progress, never inside it


def test_switched_off_each_line_is_the_engines_own_with_its_words_and_times():
    steps, closing = [[p("你好。我们", 0.0, 1.5)], [p("你好。我们走。他们", 0.0, 2.5)]], [f("你好。我们走。他们来。", 0.0, 3.0)]
    lines = SentenceLines(ScriptedEngine(steps, closing), one_sentence=False)
    assert [lines.accept(None) for _ in steps] + [lines.finish()] == [*steps, closing]


TWO_LINES = [[p("你好。我们", 0.0, 1.5)], [f("你好。我们走。", 0.0, 2.0)], [p("他们来。你们", 3.0, 4.0)]], [f("他们来。你们去。", 3.0, 5.0)]


def switched_after_the_first_step(one_sentence: bool) -> list:
    lines = SentenceLines(ScriptedEngine(*TWO_LINES), one_sentence=one_sentence)
    first = lines.accept(None)
    lines.choose(not one_sentence)  # while the first line is in progress
    return [shape(step) for step in [first, lines.accept(None), lines.accept(None), lines.finish()]]


def test_switched_off_mid_line_that_line_ends_one_sentence_per_line_and_the_next_comes_whole():
    assert switched_after_the_first_step(one_sentence=True) == [
        [(FINAL, "你好。", 0.0, 1.5), (PARTIAL, "我们", 0.0, 1.5)],
        [(FINAL, "我们走。", 0.0, 2.0)],  # no word lost or doubled
        [(PARTIAL, "他们来。你们", 3.0, 4.0)],
        [(FINAL, "他们来。你们去。", 3.0, 5.0)],
    ]


def test_switched_on_mid_line_that_line_ends_whole_and_the_next_is_cut():
    assert switched_after_the_first_step(one_sentence=False) == [
        [(PARTIAL, "你好。我们", 0.0, 1.5)],
        [(FINAL, "你好。我们走。", 0.0, 2.0)],
        [(FINAL, "他们来。", 3.0, 4.0), (PARTIAL, "你们", 3.0, 4.0)],
        [(FINAL, "你们去。", 3.0, 5.0)],
    ]


def test_switched_between_lines_the_choice_applies_to_the_very_next_line():
    lines = SentenceLines(ScriptedEngine([[p("你好。我们", 0.0, 1.5)]]))
    lines.choose(False)
    assert shape(lines.accept(None)) == [(PARTIAL, "你好。我们", 0.0, 1.5)]


# On recorded speech, with the chosen model. Failures show counts, never the text (B1).

INNER_END = re.compile(r"[。？！?!]+(?=.*\w)|\.\s+(?=\S)")


def _comma_fits(text: str) -> bool:
    """A comma that a line wider than LIMIT could have been cut at."""
    return any((ch in COMMAS or (ch in ",;:" and text[k + 1:k + 2].isspace())) and 0 < width(text[:k + 1]) <= LIMIT
               for k, ch in enumerate(text))


def _comma_past_early(text: str) -> bool:
    """A comma inside the line, not at its end, with the part before it wider than EARLY_COMMA."""
    return any((ch in COMMAS or (ch in ",;:" and text[k + 1:k + 2].isspace())) and width(text[:k + 1]) > EARLY_COMMA
               and text[k + 1:].strip() for k, ch in enumerate(text))


def check_lines(events) -> tuple:
    """(same words, lines with two sentences, too-wide lines with a comma that fits,
    lines holding a comma past EARLY_COMMA, times out of order)."""
    replay = SentenceLines(ScriptedEngine([events]))
    lines = [e for e in replay.accept(None) + replay.finish() if e.kind == FINAL]
    before = "".join("".join(e.text for e in events if e.kind == FINAL).split())
    after = "".join("".join(e.text for e in lines).split())
    two = sum(bool(INNER_END.search(e.text)) for e in lines)
    wide = sum(_comma_fits(e.text) for e in lines if width(e.text) > LIMIT)
    late = sum(_comma_past_early(e.text) for e in lines)
    disorder = sum(e.end < e.start for e in lines) + sum(b.start < a.start for a, b in zip(lines, lines[1:]))
    return before == after, two, wide, late, disorder


def test_on_a_public_conversation_each_line_is_one_sentence_and_no_word_changes(chosen_model_events_on_slice):
    _, events = chosen_model_events_on_slice
    assert check_lines(events) == (True, 0, 0, 0, 0)


def test_on_the_public_test_wav_each_line_is_one_sentence_and_no_word_changes():
    spec = models.load_model_spec()  # the app's model
    if models.check_files(spec, models.model_dir(spec)):
        pytest.skip("the chosen model is not in the data folder")
    events = decode_wav(Path(__file__).parents[1] / "fixtures" / "zh_en_librivox.wav", create_engine(spec.key, PC_AUDIO))
    assert check_lines(events) == (True, 0, 0, 0, 0)


def test_on_the_pc_test_recordings_each_line_is_one_sentence_and_no_word_changes():
    """Every PC-test recording of a minute or more in the data folder (the URD's evidence); none on a fresh PC."""
    spec = models.load_model_spec()
    if models.check_files(spec, models.model_dir(spec)):
        pytest.skip("the chosen model is not in the data folder")
    recordings = []
    for path in sorted(default_folder().glob("*.wav")):
        with wave.open(str(path), "rb") as wav:
            if wav.getnframes() >= 60 * wav.getframerate():
                recordings.append(path)
    if not recordings:
        pytest.skip("no PC-test recordings in the data folder")
    with ThreadPoolExecutor() as pool:  # the recognizer lets go of Python's lock while it decodes
        found = pool.map(lambda path: check_lines(decode_wav(path, create_engine(spec.key, PC_AUDIO))), recordings)
    results = dict(zip((path.name for path in recordings), found))
    assert results == {name: (True, 0, 0, 0, 0) for name in results}
