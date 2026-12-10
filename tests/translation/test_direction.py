"""The direction rule for mixed lines (TR3; M4 gate), on fixed strings."""

import pytest

from realtime_subtitles.translation.direction import direction

PAIR = ("en", "zh")

CASES = [
    # (case, final, recognizer's guess, same source's previous language, source language)
    ("the TR3 example: 5 Chinese characters against 2 English words", "这个 PR 我等下 review", "", "", "zh"),
    ("plain English", "I'll review this PR in a moment.", "", "", "en"),
    ("plain Chinese", "好的，我们开始吧。", "", "", "zh"),
    ("more English words than Chinese characters", "PR review 好", "", "", "en"),
    ("a short English reply", "OK", "", "zh", "en"),
    ("a short Chinese reply", "好的", "", "en", "zh"),
    ("an apostrophe keeps one word", "don't 好的", "", "en", "zh"),
    ("numbers are not English words", "2026 年", "", "en", "zh"),
    # a tie: the recognizer's guess first, then the same source's previous line, then Chinese
    ("a tie goes to the recognizer's guess", "OK 好", "en", "zh", "en"),
    ("a tie with no guess follows the previous line", "OK 好", "", "en", "en"),
    ("a tie with no guess and no previous line counts as Chinese", "OK 好", "", "", "zh"),
    ("nothing in either language is a tie", "123 456", "", "en", "en"),
    ("a guess outside the pair is no guess", "OK 好", "ja", "", "zh"),
]


@pytest.mark.parametrize("case, final, guess, previous, source", CASES, ids=[c[0] for c in CASES])
def test_the_larger_count_names_the_source_language(case, final, guess, previous, source):
    target = "zh" if source == "en" else "en"
    assert direction(final, PAIR, guess, previous) == (source, target)


def test_the_tr3_example_is_translated_into_english():
    assert direction("这个 PR 我等下 review", PAIR) == ("zh", "en")
