"""Repeated-word cleanup: stumble repeats and filler sounds leave each line
(docs/repeated-word-cleanup.md; anything unsure stays)."""

import difflib
import time

import pytest

from realtime_subtitles.pipeline.stumbles import TOKEN, remove_stumbles

URD_EXAMPLES = [
    ("我很很忙", "我很忙"),
    ("在美国的的 graduate school", "在美国的 graduate school"),
    ("我们我们的 department", "我们的 department"),
    ("我们，我们的 department", "我们的 department"),
    ("the the court", "the court"),
    ("I think I think it's fine", "I think it's fine"),
    ("呃，我觉得可以", "我觉得可以"),
    ("um so we start", "so we start"),
    ("打开看看", "打开看看"),
    ("谢谢你", "谢谢你"),
    ("对对对", "对对对"),
    ("好的好的", "好的好的"),
    ("的的确确", "的的确确"),
    ("高高的个子", "高高的个子"),
    ("嗯，可以", "嗯，可以"),
    ("very very good", "very very good"),
    ("呃", ""),
]

PRD_EDGE_ROWS = [
    ("我我我觉得", "我觉得"),
    ("的的的", "的"),
    ("我们我们我们的", "我们的"),
    ("The the court", "The court"),
    ("Um, so we start", "so we start"),
    ("go to the ER", "go to the ER"),
    ("是是是", "是是是"),
    ("不不不", "不不不"),
    ("一一", "一一"),
    ("谢谢谢谢", "谢谢谢谢"),
    ("我们讨论讨论", "我们讨论讨论"),
    ("很好很好", "很好很好"),
    ("然后然后", "然后"),
    ("这个，这个问题", "这个问题"),
]


@pytest.mark.parametrize(("line", "cleaned"), URD_EXAMPLES + PRD_EDGE_ROWS)
def test_stumbles_leave_the_line_and_everything_unsure_stays(line, cleaned):
    assert remove_stumbles(line) == cleaned


def _cut_flags(lines: list[str]) -> tuple[list[str], list[bool]]:
    """Every token of the lines, and whether cleaning its line cut it."""
    words, cut = [], []
    for line in lines:
        before = [w.lower() for w in TOKEN.findall(line)]
        after = [w.lower() for w in TOKEN.findall(remove_stumbles(line))]
        kept = [False] * len(before)
        for block in difflib.SequenceMatcher(None, before, after, autojunk=False).get_matching_blocks():
            kept[block.a : block.a + block.size] = [True] * block.size
        words += before
        cut += [not k for k in kept]
    return words, cut


def _cut_in_the_same_repeat(words: list[str], cut: list[bool], i: int) -> bool:
    """Either copy of a repeat may count as the cut one (很很 -> 很), so a cut
    matches when this word or the same word up to a chunk away was cut."""
    return cut[i] or any(0 <= i + d < len(words) and words[i + d] == words[i] and cut[i + d] for n in range(1, 5) for d in (-n, n))


def test_on_the_public_slice_no_word_the_model_got_right_is_cut_unless_the_transcript_cuts_it_too(chosen_model_on_slice):
    reference_lines, finals = chosen_model_on_slice
    heard, heard_cut = _cut_flags(finals)
    said, said_cut = _cut_flags(reference_lines)
    wrong = []
    for block in difflib.SequenceMatcher(None, heard, said, autojunk=False).get_matching_blocks():
        for offset in range(block.size):
            h, s = block.a + offset, block.b + offset
            if heard_cut[h] and not _cut_in_the_same_repeat(said, said_cut, s):
                wrong.append(" ".join(heard[max(0, h - 3) : h + 4]))
    assert sum(heard_cut) > 0, "the slice holds stumbles, so some cuts are expected"
    assert wrong == []


def test_cleaning_a_line_takes_under_a_millisecond(chosen_model_on_slice):
    _, finals = chosen_model_on_slice
    started = time.perf_counter()
    for _ in range(20):
        for line in finals:
            remove_stumbles(line)
    assert (time.perf_counter() - started) / (20 * len(finals)) < 0.001
