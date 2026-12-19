"""What the subtitle window shows: pairs, partials, "...", and status marks with labels (DI3, H5, TR8, RE7)."""

from dataclasses import replace

from realtime_subtitles.output.save_folder import SAVING_MOVED, SAVING_STOPPED, SavingNotice
from realtime_subtitles.output.transcript import NOT_TRANSLATED_MARK
from realtime_subtitles.pipeline.coordinator import NOT_TRANSLATED, TRANSLATED, Line, SentenceClosed
from realtime_subtitles.pipeline.session import SavingEnded, SessionStarted, SessionStopped, SourceSwitched
from realtime_subtitles.pipeline.stream_worker import CAUGHT_UP, FALLING_BEHIND, LISTENING, STOPPED, StreamNotice
from realtime_subtitles.recognition.engine import FINAL, MICROPHONE, PARTIAL, PC_AUDIO, RecognitionEvent
from realtime_subtitles.translation.translator import PAUSED, RESUMED, TranslationNotice
from realtime_subtitles.ui.subtitle_model import (
    FINAL_ROW, PARTIAL_ROW, PENDING_TEXT, RECORDING, SAVING, SOURCE_OFF, STREAM_STOPPED, STREAM_TROUBLE,
    TRANSLATION_PAUSED, SubtitleModel,
)

BOTH = (PC_AUDIO, MICROPHONE)  # both sources listening


def final_line(number, source=PC_AUDIO, text=None, start=None):
    start = float(number * 3) if start is None else start
    return Line(number, RecognitionEvent(FINAL, text or f"line {number}", source, start, start + 2.0, ""))


def partial(text, source=PC_AUDIO):
    return RecognitionEvent(PARTIAL, text, source, 50.0, 51.0, "")


def originals(model):
    return [row.original for row in model.rows()]


def test_a_new_line_shows_dots_beneath_until_its_translation_replaces_them_in_place():
    model = SubtitleModel()
    model.handle(final_line(1))
    assert [(row.original, row.translation, row.kind) for row in model.rows()] == [("line 1", PENDING_TEXT, FINAL_ROW)]
    model.handle(replace(final_line(1), translation="第一句", status=TRANSLATED))
    assert [(row.original, row.translation) for row in model.rows()] == [("line 1", "第一句")]


def test_a_line_not_translated_shows_the_mark():
    model = SubtitleModel()
    model.handle(replace(final_line(1), status=NOT_TRANSLATED))
    assert model.rows()[0].translation == NOT_TRANSLATED_MARK and model.rows()[0].translation_state == NOT_TRANSLATED


def test_the_newest_pairs_show_oldest_first_and_older_ones_count_their_age():
    model = SubtitleModel(pairs=3)
    for number in range(1, 6):
        model.handle(final_line(number))
    assert originals(model) == ["line 3", "line 4", "line 5"]
    assert [row.age for row in model.rows()] == [2, 1, 0]
    model.pairs = 2
    assert originals(model) == ["line 4", "line 5"]


def test_a_partial_shows_at_the_bottom_and_its_final_takes_its_place():
    model = SubtitleModel()
    model.handle(final_line(1))
    model.handle(partial("so the main"))
    assert [(row.original, row.kind) for row in model.rows()] == [("line 1", FINAL_ROW), ("so the main", PARTIAL_ROW)]
    assert model.rows()[1].translation == ""  # nothing beneath a sentence still being spoken
    model.handle(partial("so the main idea"))
    assert originals(model) == ["line 1", "so the main idea"]
    model.handle(final_line(2, text="so the main idea is this"))
    assert [(row.original, row.kind) for row in model.rows()] == [("line 1", FINAL_ROW), ("so the main idea is this", FINAL_ROW)]


def test_both_sources_partials_show_and_each_leaves_with_its_own_final():
    model = SubtitleModel()
    model.handle(partial("the speaker says", PC_AUDIO))
    model.handle(partial("我觉得", MICROPHONE))
    assert originals(model) == ["the speaker says", "我觉得"]
    model.handle(final_line(1, MICROPHONE, "我觉得可以"))
    assert [(row.original, row.kind) for row in model.rows()] == [("我觉得可以", FINAL_ROW), ("the speaker says", PARTIAL_ROW)]


def test_a_translation_for_an_earlier_line_leaves_the_sentence_still_being_spoken_in_place():
    """Issue #6: a translation comes back as its line again; the next sentence of that source must not blink out."""
    model = SubtitleModel()
    model.handle(final_line(1))
    model.handle(partial("so the main"))
    model.handle(replace(final_line(1), translation="第一句", status=TRANSLATED))
    assert [(row.original, row.translation, row.kind) for row in model.rows()] == [
        ("line 1", "第一句", FINAL_ROW), ("so the main", "", PARTIAL_ROW)]


def test_each_row_keeps_one_key_while_it_is_shown_so_the_window_can_follow_it():
    model = SubtitleModel()
    model.handle(final_line(1))
    model.handle(partial("so the main"))
    first, speaking = model.rows()
    model.handle(replace(final_line(1), translation="第一句", status=TRANSLATED))
    model.handle(partial("so the main idea"))
    assert [row.key for row in model.rows()] == [first.key, speaking.key]  # a translation, a longer partial: the same rows
    model.handle(final_line(2, text="so the main idea is this"))
    assert model.rows()[0].key == first.key and model.rows()[1].key != speaking.key  # a final is a row of its own
    model.handle(partial("我觉得", MICROPHONE))
    assert len({row.key for row in model.rows()}) == 3


def test_a_partial_counts_toward_the_visible_pairs():
    model = SubtitleModel(pairs=3)
    for number in range(1, 4):
        model.handle(final_line(number))
    model.handle(partial("and then"))
    assert originals(model) == ["line 2", "line 3", "and then"]
    assert [row.age for row in model.rows() if row.kind == FINAL_ROW] == [1, 0]


def test_a_dropped_echo_takes_its_partial_away():
    model = SubtitleModel()
    model.handle(partial("so the main idea", MICROPHONE))
    model.handle(SentenceClosed(MICROPHONE))
    assert model.rows() == []


def test_a_stopped_stream_takes_its_partial_away_and_shows_a_labelled_mark():
    model = SubtitleModel()
    model.handle(partial("我觉得", MICROPHONE))
    model.handle(StreamNotice(MICROPHONE, STOPPED, "Microphone stopped: recognition failed"))
    assert model.rows() == []
    assert [(mark.kind, mark.label) for mark in model.marks()] == [(STREAM_STOPPED, "Microphone stopped: recognition failed")]


def test_falling_behind_shows_until_the_stream_catches_up():
    model = SubtitleModel()
    model.handle(StreamNotice(PC_AUDIO, FALLING_BEHIND, "PC audio is falling behind"))
    assert [(mark.kind, mark.label) for mark in model.marks()] == [(STREAM_TROUBLE, "PC audio is falling behind")]
    model.handle(StreamNotice(PC_AUDIO, CAUGHT_UP, "PC audio has caught up"))
    assert model.marks() == []


def test_a_stream_listening_again_clears_its_mark():
    model = SubtitleModel()
    model.handle(StreamNotice(MICROPHONE, "disconnected", "Microphone disconnected"))
    model.handle(StreamNotice(MICROPHONE, LISTENING, "Microphone listening"))
    assert model.marks() == []


def test_recording_and_saving_marks_follow_the_current_session_not_the_switch():
    model = SubtitleModel()
    model.set_saving(transcript=True, audio=True)
    assert [(mark.kind, mark.label) for mark in model.marks()] == [(RECORDING, "REC"), (SAVING, "Saving")]
    model.handle(SavingNotice(SAVING_MOVED, "The save folder was lost."))  # still saving, elsewhere
    assert [mark.kind for mark in model.marks()] == [RECORDING, SAVING]
    model.handle(SavingNotice(SAVING_STOPPED, "The transcript can't be saved."))
    assert [mark.kind for mark in model.marks()] == [RECORDING]


def test_audio_saving_stopped_by_itself_takes_the_rec_dot_away_and_leaves_the_transcript_s_mark():
    model = SubtitleModel()
    model.set_saving(transcript=True, audio=True)
    model.handle(SavingNotice(SAVING_STOPPED, "Audio saving stopped: less than 1 GB is free on the disk.", "audio"))
    assert [mark.kind for mark in model.marks()] == [SAVING]  # AF5: the transcript goes on


def test_lookups_that_cannot_be_saved_leave_the_session_s_marks():  # #7 F6: the lookups file is no session's
    model = SubtitleModel()
    model.set_saving(transcript=True, audio=True)
    model.handle(SavingNotice(SAVING_STOPPED, "Lookups can't be saved.", "lookups"))
    assert [mark.kind for mark in model.marks()] == [RECORDING, SAVING]


def test_a_translation_pause_shows_until_translation_resumes():
    model = SubtitleModel()
    model.handle(TranslationNotice(PAUSED, "Free translation limit reached for this month."))
    assert [(mark.kind, mark.label) for mark in model.marks()] == [(TRANSLATION_PAUSED, "Translation paused")]
    model.handle(TranslationNotice(RESUMED, "Free translation is available again."))
    assert model.marks() == []


def test_every_mark_carries_a_text_label():
    model = SubtitleModel()
    model.set_saving(transcript=True, audio=True)
    model.handle(StreamNotice(PC_AUDIO, FALLING_BEHIND, "PC audio is falling behind"))
    model.handle(StreamNotice(MICROPHONE, STOPPED, "Microphone stopped: recognition failed"))
    model.handle(TranslationNotice(PAUSED, "Free translation limit reached."))
    assert len(model.marks()) == 5 and all(mark.label.strip() for mark in model.marks())


def test_a_new_session_starts_with_an_empty_window_and_no_stream_marks():
    model = SubtitleModel()
    model.handle(final_line(1))
    model.handle(StreamNotice(PC_AUDIO, FALLING_BEHIND, "PC audio is falling behind"))
    model.reset()
    assert model.rows() == [] and model.marks() == []


def test_a_session_beginning_empties_the_window_and_shows_what_it_saves():
    model = SubtitleModel()
    model.handle(final_line(1))
    model.handle(StreamNotice(PC_AUDIO, FALLING_BEHIND, "PC audio is falling behind"))
    model.handle(SessionStarted(saving=("transcript",), sources=BOTH))  # audio saving was switched on too late for this session
    assert model.rows() == [] and [mark.kind for mark in model.marks()] == [SAVING]
    model.handle(SessionStarted(saving=("transcript", "audio"), sources=BOTH))
    assert [mark.kind for mark in model.marks()] == [RECORDING, SAVING]


def test_a_session_ending_keeps_the_lines_and_takes_the_session_marks_away():
    model = SubtitleModel()
    model.handle(SessionStarted(saving=("transcript", "audio"), sources=(PC_AUDIO,)))  # the microphone's mark goes too
    model.handle(final_line(1))
    model.handle(StreamNotice(PC_AUDIO, FALLING_BEHIND, "PC audio is falling behind"))
    model.handle(SessionStopped())
    assert originals(model) == ["line 1"] and model.marks() == []


def test_a_file_switched_off_mid_session_takes_its_mark_away_and_leaves_the_other():
    model = SubtitleModel()
    model.handle(SessionStarted(saving=("transcript", "audio"), sources=BOTH))
    model.handle(SavingEnded("audio"))
    assert [mark.kind for mark in model.marks()] == [SAVING]
    model.handle(SavingEnded("transcript"))
    assert model.marks() == []


def test_while_a_session_runs_each_source_not_listening_shows_its_off_mark():
    """Issue #1: a source switched off -- or already off at Start -- says so, locked window or not; stopped, nothing."""
    model = SubtitleModel()
    model.handle(SessionStarted(sources=(PC_AUDIO,)))  # the microphone was off at Start
    assert [(mark.kind, mark.label) for mark in model.marks()] == [(SOURCE_OFF, "Mic off")]
    model.handle(SourceSwitched(MICROPHONE, True))
    assert model.marks() == []
    model.handle(SourceSwitched(MICROPHONE, False))
    model.handle(SourceSwitched(PC_AUDIO, False))
    assert [mark.label for mark in model.marks()] == ["PC audio off", "Mic off"]  # PC audio first, as everywhere
    model.handle(SessionStopped())
    assert model.marks() == []


def test_the_off_marks_follow_the_saving_marks_and_come_before_stream_and_translation_marks():
    model = SubtitleModel()
    model.handle(SessionStarted(saving=("transcript", "audio"), sources=(PC_AUDIO,)))
    model.handle(StreamNotice(PC_AUDIO, FALLING_BEHIND, "PC audio is falling behind"))
    model.handle(TranslationNotice(PAUSED, "Free translation limit reached."))
    kinds = [mark.kind for mark in model.marks()]
    assert kinds == [RECORDING, SAVING, SOURCE_OFF, STREAM_TROUBLE, TRANSLATION_PAUSED]
