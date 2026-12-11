"""Spoken order for saved lines (TF5)."""

from dataclasses import replace

from realtime_subtitles.output.ordering import SpokenOrder
from realtime_subtitles.pipeline.coordinator import NOT_TRANSLATED, TRANSLATED, Line
from realtime_subtitles.recognition.engine import FINAL, MICROPHONE, PC_AUDIO, RecognitionEvent


def line(number, source, start, end=None):
    final = RecognitionEvent(FINAL, f"line {number}", source, start, end if end is not None else start + 1.5, "en")
    return Line(number, final)


def done(pending: Line, text="translated") -> Line:
    return replace(pending, translation=text, status=TRANSLATED)


def numbers(lines) -> list[int]:
    return [item.number for item in lines]


def test_a_line_waits_for_the_earlier_line_whose_translation_is_still_out():
    order = SpokenOrder()
    first, second = line(1, PC_AUDIO, 1.0), line(2, PC_AUDIO, 4.0)
    order.add(first), order.add(second)
    order.finish(done(second))  # the second translation came back first
    assert order.take_ready() == []
    order.finish(done(first))
    assert numbers(order.take_ready()) == [1, 2]
    assert order.take_ready() == []  # each line is handed out exactly once


def test_lines_come_out_by_start_time_across_both_sources():
    order = SpokenOrder()
    pc = line(1, PC_AUDIO, 5.0)
    mic = line(2, MICROPHONE, 3.0)  # spoken first, but its final arrived second
    order.add(pc), order.add(mic)
    order.finish(done(pc))
    order.finish(done(mic))
    assert numbers(order.take_ready()) == [2, 1]


def test_a_line_waits_while_the_other_source_has_an_open_sentence_that_started_earlier():
    order = SpokenOrder()
    order.sentence_open(MICROPHONE, 2.0)  # a long sentence, still being spoken
    pc = line(1, PC_AUDIO, 3.0)
    order.add(pc), order.finish(done(pc))
    assert order.take_ready() == []
    mic = line(2, MICROPHONE, 2.0)
    order.sentence_closed(MICROPHONE)
    order.add(mic), order.finish(done(mic))
    assert numbers(order.take_ready()) == [2, 1]


def test_an_open_sentence_that_started_later_does_not_hold_a_line_back():
    order = SpokenOrder()
    order.sentence_open(MICROPHONE, 6.0)
    pc = line(1, PC_AUDIO, 3.0)
    order.add(pc), order.finish(done(pc))
    assert numbers(order.take_ready()) == [1]


def test_a_new_partial_replaces_the_start_of_a_sentence_whose_final_never_came():
    order = SpokenOrder()
    order.sentence_open(MICROPHONE, 1.0)  # its final was dropped, left empty by the cleanup
    order.sentence_open(MICROPHONE, 9.0)  # the next sentence
    pc = line(1, PC_AUDIO, 5.0)
    order.add(pc), order.finish(done(pc))
    assert numbers(order.take_ready()) == [1]


def test_a_closed_sentence_with_no_line_releases_what_it_held():
    order = SpokenOrder()
    order.sentence_open(MICROPHONE, 2.0)
    pc = line(1, PC_AUDIO, 3.0)
    order.add(pc), order.finish(done(pc))
    order.sentence_closed(MICROPHONE)  # an echo the guard dropped: no line comes of it
    assert numbers(order.take_ready()) == [1]


def test_the_finished_version_of_a_line_is_the_one_handed_out():
    order = SpokenOrder()
    pending = line(1, PC_AUDIO, 1.0)
    order.add(pending)
    order.finish(replace(pending, status=NOT_TRANSLATED))
    assert [item.status for item in order.take_ready()] == [NOT_TRANSLATED]


def test_equal_start_times_keep_the_order_the_lines_arrived_in():
    order = SpokenOrder()
    first, second = line(1, MICROPHONE, 2.0), line(2, PC_AUDIO, 2.0)
    order.add(first), order.add(second)
    order.finish(done(second)), order.finish(done(first))
    assert numbers(order.take_ready()) == [1, 2]


def test_take_all_hands_out_every_line_left_in_spoken_order_open_sentences_or_not():
    order = SpokenOrder()
    order.sentence_open(MICROPHONE, 0.5)  # a stream that failed never closes its sentence
    later, earlier = line(1, PC_AUDIO, 7.0), line(2, PC_AUDIO, 2.0)
    order.add(later), order.add(earlier)
    order.finish(done(later)), order.finish(done(earlier))
    assert order.take_ready() == []
    assert numbers(order.take_all()) == [2, 1]
    assert order.take_all() == []
