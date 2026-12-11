"""The coordinator: what is shown, translated and saved (CA6, TR1, SE3)."""

import queue

from realtime_subtitles.pipeline.coordinator import NOT_TRANSLATED, TRANSLATED, Coordinator, Line, SentenceClosed, Translation
from realtime_subtitles.pipeline.stream_worker import BUSY, STOPPED, StreamNotice
from realtime_subtitles.recognition.engine import FINAL, MICROPHONE, PARTIAL, PC_AUDIO, RecognitionEvent

PC_LINE = "我们今天讨论一下这个项目的进度"


def event(kind, source, text, end=10.0):
    return RecognitionEvent(kind, text, source, end - 2.0, end, "zh")


class FakeSink:
    def __init__(self):
        self.lines = []

    def write(self, line: Line) -> None:
        self.lines.append(line)


def setup(translate=True, **settings):
    ui, sent, sink = queue.Queue(), [], FakeSink()
    coordinator = Coordinator(ui, sent.append if translate else None, **settings)
    coordinator.add_sink("transcript", sink)
    return coordinator, ui, sent, sink


def shown(ui: queue.Queue) -> list:
    items = []
    while not ui.empty():
        items.append(ui.get())
    return items


def test_a_final_is_shown_and_sent_to_translation_then_saved_with_it():
    coordinator, ui, sent, sink = setup()
    final = event(FINAL, PC_AUDIO, PC_LINE)
    coordinator.handle(final)
    assert shown(ui) == [Line(1, final)] and sent == [Line(1, final)] and sink.lines == []
    assert coordinator.pending() == 1
    coordinator.handle(Translation(1, "Today we discuss the progress of this project"))
    done = Line(1, final, "Today we discuss the progress of this project", TRANSLATED)
    assert shown(ui) == [done] and sink.lines == [done] and coordinator.pending() == 0


def test_partials_are_shown_but_never_translated_or_saved():
    coordinator, ui, sent, sink = setup()
    partial = event(PARTIAL, MICROPHONE, "我觉得")
    coordinator.handle(partial)
    assert shown(ui) == [partial] and sent == [] and sink.lines == []


def test_a_microphone_final_repeating_a_recent_pc_final_is_never_shown_translated_or_saved():
    coordinator, ui, sent, sink = setup()
    coordinator.handle(event(FINAL, PC_AUDIO, PC_LINE))
    shown(ui), sent.clear()
    coordinator.handle(event(FINAL, MICROPHONE, PC_LINE, end=11.0))
    # never shown: the window only hears that the microphone's open sentence is gone, so its partial goes too
    assert shown(ui) == [SentenceClosed(MICROPHONE)] and sent == [] and coordinator.pending() == 1  # only the PC line waits
    assert coordinator.echoes_dropped == 1


def test_a_dropped_echo_is_logged_without_its_text(tmp_path):
    from realtime_subtitles.infra import log

    path = log.start_log_file(tmp_path)
    try:
        coordinator, ui, sent, sink = setup()
        coordinator.handle(event(FINAL, PC_AUDIO, PC_LINE))
        coordinator.handle(event(FINAL, MICROPHONE, PC_LINE, end=11.0))
        for handler in log._logger.handlers:
            handler.flush()
        text = path.read_text(encoding="utf-8")
    finally:
        log.stop_log_file()
    assert text.splitlines()[-1].endswith("echo_dropped source=microphone") and "讨论" not in text


def test_a_microphone_final_repeating_the_open_pc_sentence_is_dropped():
    coordinator, ui, sent, sink = setup()
    coordinator.handle(event(PARTIAL, PC_AUDIO, "so the next step is to ship the build"))
    coordinator.handle(event(FINAL, MICROPHONE, "the next step is to ship", end=11.0))
    assert coordinator.echoes_dropped == 1 and len(sent) == 0


def test_the_open_pc_sentence_is_forgotten_once_it_closes():
    coordinator, ui, sent, sink = setup()
    coordinator.handle(event(PARTIAL, PC_AUDIO, "so the next step is to ship the build"))
    coordinator.handle(event(FINAL, PC_AUDIO, "so the next step is to ship the build", end=10.0))
    coordinator.handle(event(FINAL, MICROPHONE, "the next step is to ship", end=20.0))  # long after
    assert coordinator.echoes_dropped == 0 and [line.final.source for line in sent] == [PC_AUDIO, MICROPHONE]


def test_a_different_microphone_final_is_kept():
    coordinator, ui, sent, sink = setup()
    coordinator.handle(event(FINAL, PC_AUDIO, PC_LINE))
    coordinator.handle(event(FINAL, MICROPHONE, "我觉得这个方案可以", end=11.0))
    assert [line.final.source for line in sent] == [PC_AUDIO, MICROPHONE]


def test_with_the_echo_guard_off_a_repeat_is_kept():
    coordinator, ui, sent, sink = setup(echo_guard=None)
    coordinator.handle(event(FINAL, PC_AUDIO, PC_LINE))
    coordinator.handle(event(FINAL, MICROPHONE, PC_LINE, end=11.0))
    assert len(sent) == 2 and coordinator.echoes_dropped == 0


def test_a_failed_translation_keeps_the_line_marked_not_translated():
    coordinator, ui, sent, sink = setup()
    final = event(FINAL, MICROPHONE, "我觉得可以")
    coordinator.handle(final)
    coordinator.handle(Translation(1, None))
    assert sink.lines == [Line(1, final, "", NOT_TRANSLATED)]


def test_giving_up_marks_every_pending_line_not_translated_and_saves_it():
    coordinator, ui, sent, sink = setup()
    first, second = event(FINAL, PC_AUDIO, PC_LINE), event(FINAL, MICROPHONE, "我觉得可以", end=12.0)
    coordinator.handle(first)
    coordinator.handle(second)
    coordinator.handle(Translation(2, "I think it works"))
    assert sink.lines == []  # spoken second: it waits for the first line (TF5)
    coordinator.give_up_pending()
    assert sink.lines == [Line(1, first, "", NOT_TRANSLATED), Line(2, second, "I think it works", TRANSLATED)]
    assert coordinator.pending() == 0
    coordinator.handle(Translation(1, "too late"))  # a translation after giving up changes nothing
    assert len(sink.lines) == 2


def test_without_a_translator_a_line_is_saved_at_once_as_not_translated():
    coordinator, ui, sent, sink = setup(translate=False)
    final = event(FINAL, PC_AUDIO, PC_LINE)
    coordinator.handle(final)
    done = Line(1, final, "", NOT_TRANSLATED)
    assert shown(ui) == [done] and sink.lines == [done]


def test_a_removed_sink_gets_nothing_more():
    coordinator, ui, sent, sink = setup(translate=False)
    assert coordinator.remove_sink("transcript") is sink
    coordinator.handle(event(FINAL, PC_AUDIO, PC_LINE))
    assert sink.lines == []


def test_stream_notices_are_shown():
    coordinator, ui, sent, sink = setup()
    notice = StreamNotice(MICROPHONE, BUSY, "Microphone in use by another program")
    coordinator.handle(notice)
    assert shown(ui) == [notice]


def test_translations_returning_out_of_order_are_saved_in_spoken_order_each_once():
    coordinator, ui, sent, sink = setup()
    coordinator.handle(event(FINAL, PC_AUDIO, PC_LINE, end=10.0))
    coordinator.handle(event(FINAL, MICROPHONE, "我觉得可以", end=12.0))
    coordinator.handle(event(FINAL, PC_AUDIO, "下一步是发布", end=15.0))
    for number in (3, 1, 2):
        coordinator.handle(Translation(number, f"translation {number}"))
    assert [(line.number, line.translation) for line in sink.lines] == [(n, f"translation {n}") for n in (1, 2, 3)]


def test_a_line_waits_for_an_open_sentence_on_the_other_source_that_started_earlier():
    coordinator, ui, sent, sink = setup()
    coordinator.handle(event(PARTIAL, MICROPHONE, "我觉得", end=9.0))  # started at 7.0, still being spoken
    coordinator.handle(event(FINAL, PC_AUDIO, PC_LINE, end=10.0))  # started at 8.0
    coordinator.handle(Translation(1, "Today we discuss the progress"))
    assert sink.lines == []
    coordinator.handle(event(FINAL, MICROPHONE, "我觉得这个方案可以", end=9.5))  # started at 7.5
    coordinator.handle(Translation(2, "I think this plan works"))
    assert [line.number for line in sink.lines] == [2, 1]


def test_a_dropped_echo_still_closes_its_sentence():
    coordinator, ui, sent, sink = setup()
    coordinator.handle(event(PARTIAL, MICROPHONE, PC_LINE[:6], end=9.5))  # started at 7.5
    coordinator.handle(event(FINAL, PC_AUDIO, PC_LINE, end=10.0))
    coordinator.handle(Translation(1, "Today we discuss the progress"))
    assert sink.lines == []
    coordinator.handle(event(FINAL, MICROPHONE, PC_LINE, end=11.0))  # the echo: dropped, never saved
    assert coordinator.echoes_dropped == 1 and [line.number for line in sink.lines] == [1]


def test_a_stopped_stream_no_longer_holds_lines_back():
    coordinator, ui, sent, sink = setup()
    coordinator.handle(event(PARTIAL, MICROPHONE, "我觉得", end=9.0))
    coordinator.handle(event(FINAL, PC_AUDIO, PC_LINE, end=10.0))
    coordinator.handle(Translation(1, "Today we discuss the progress"))
    coordinator.handle(StreamNotice(MICROPHONE, STOPPED, "Microphone stopped: recognition failed"))
    assert [line.number for line in sink.lines] == [1]


def test_a_final_that_closes_a_sentence_releases_the_lines_it_held_at_once():
    coordinator, ui, sent, sink = setup()
    coordinator.handle(event(PARTIAL, MICROPHONE, "我觉得", end=9.0))  # its partial said 7.0 ...
    coordinator.handle(event(FINAL, PC_AUDIO, PC_LINE, end=10.0))  # started at 8.0
    coordinator.handle(Translation(1, "Today we discuss the progress"))
    coordinator.handle(event(FINAL, MICROPHONE, "我觉得这个方案可以", end=11.0))  # ... its final says 9.0
    assert [line.number for line in sink.lines] == [1]


def test_a_source_switched_off_no_longer_holds_lines_back_and_its_partial_leaves_the_window():
    coordinator, ui, sent, sink = setup()
    coordinator.handle(event(PARTIAL, MICROPHONE, "我觉得", end=9.0))
    coordinator.handle(event(FINAL, PC_AUDIO, PC_LINE, end=10.0))
    coordinator.handle(Translation(1, "Today we discuss the progress"))
    shown(ui)
    coordinator.handle(SentenceClosed(MICROPHONE))  # the user switched the microphone off; its last final was empty
    assert [line.number for line in sink.lines] == [1]
    assert shown(ui) == [SentenceClosed(MICROPHONE)]


def test_once_pc_audio_is_switched_off_its_old_partial_is_no_longer_an_echo_source():
    coordinator, ui, sent, sink = setup()
    coordinator.handle(event(PARTIAL, PC_AUDIO, PC_LINE, end=9.0))
    coordinator.handle(SentenceClosed(PC_AUDIO))
    coordinator.handle(event(FINAL, MICROPHONE, PC_LINE, end=12.0))  # the user says it: PC audio is off
    assert coordinator.echoes_dropped == 0 and sent and sent[0].final.source == MICROPHONE


def test_once_pc_audio_has_stopped_its_old_partial_is_no_longer_an_echo_source():
    coordinator, ui, sent, sink = setup()
    coordinator.handle(event(PARTIAL, PC_AUDIO, PC_LINE, end=9.0))
    coordinator.handle(StreamNotice(PC_AUDIO, STOPPED, "PC audio stopped: recognition failed"))
    coordinator.handle(event(FINAL, MICROPHONE, PC_LINE, end=12.0))  # the user says it: PC audio has stopped
    assert coordinator.echoes_dropped == 0 and sent and sent[0].final.source == MICROPHONE


# CA6: "mute microphone while PC audio plays", off by default. PC audio "plays" while PC speech is heard:
# a PC sentence is open, or a PC line's time overlaps the microphone line's.
MIC_LINE = "I think we should ship it on Friday"


def test_with_mute_on_a_microphone_line_spoken_over_an_open_pc_sentence_is_never_shown_translated_or_saved():
    coordinator, ui, sent, sink = setup(mute_microphone=True)
    coordinator.handle(event(PARTIAL, PC_AUDIO, "我们今天", end=10.0))
    shown(ui)
    coordinator.handle(event(PARTIAL, MICROPHONE, "I think", end=10.5))
    assert shown(ui) == []  # its live line never shows either
    coordinator.handle(event(FINAL, MICROPHONE, MIC_LINE, end=11.0))
    assert shown(ui) == [SentenceClosed(MICROPHONE)] and sent == [] and sink.lines == []


def test_with_mute_on_a_microphone_line_overlapping_a_pc_line_in_time_is_dropped():
    coordinator, ui, sent, sink = setup(mute_microphone=True)
    coordinator.handle(event(FINAL, PC_AUDIO, PC_LINE, end=10.0))  # PC speech from 8.0 to 10.0
    shown(ui), sent.clear()
    coordinator.handle(event(FINAL, MICROPHONE, MIC_LINE, end=11.0))  # 9.0 to 11.0
    assert shown(ui) == [SentenceClosed(MICROPHONE)] and sent == []


def test_with_mute_on_a_microphone_line_while_the_pc_is_quiet_is_kept():
    coordinator, ui, sent, sink = setup(mute_microphone=True)
    coordinator.handle(event(FINAL, PC_AUDIO, PC_LINE, end=10.0))
    shown(ui), sent.clear()
    mic = event(FINAL, MICROPHONE, MIC_LINE, end=14.0)  # 12.0 to 14.0: after the PC line ended
    coordinator.handle(mic)
    assert shown(ui) == [Line(2, mic)] and sent == [Line(2, mic)]


def test_with_mute_off_a_microphone_line_over_pc_speech_is_kept():
    coordinator, ui, sent, sink = setup()
    coordinator.handle(event(PARTIAL, PC_AUDIO, "我们今天", end=10.0))
    partial = event(PARTIAL, MICROPHONE, "I think", end=10.5)
    coordinator.handle(partial)
    mic = event(FINAL, MICROPHONE, MIC_LINE, end=11.0)
    coordinator.handle(mic)
    assert shown(ui)[1:] == [partial, Line(1, mic)]


def test_with_mute_on_microphone_lines_show_again_once_pc_audio_has_stopped():
    coordinator, ui, sent, sink = setup(mute_microphone=True)
    coordinator.handle(event(PARTIAL, PC_AUDIO, "我们今天", end=10.0))
    coordinator.handle(StreamNotice(PC_AUDIO, STOPPED, "PC audio stopped: recognition failed"))
    shown(ui)
    partial = event(PARTIAL, MICROPHONE, "I think", end=20.5)
    coordinator.handle(partial)
    mic = event(FINAL, MICROPHONE, MIC_LINE, end=21.0)
    coordinator.handle(mic)
    assert shown(ui) == [partial, Line(1, mic)] and sent == [Line(1, mic)]


def test_a_muted_microphone_line_still_closes_its_sentence():
    coordinator, ui, sent, sink = setup(mute_microphone=True)
    coordinator.handle(event(PARTIAL, PC_AUDIO, "我们今天", end=10.0))
    coordinator.handle(event(PARTIAL, MICROPHONE, "I think", end=10.5))
    coordinator.handle(event(FINAL, MICROPHONE, MIC_LINE, end=11.0))
    pc = event(FINAL, PC_AUDIO, PC_LINE, end=12.0)
    coordinator.handle(pc)
    coordinator.handle(Translation(1, "Today we discuss"))
    assert [line.final for line in sink.lines] == [pc]  # nothing waits on the muted sentence
