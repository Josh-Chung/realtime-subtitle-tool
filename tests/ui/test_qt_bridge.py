"""The Qt adapter: the session's queue reaches the model and window on the GUI thread only (D3)."""

import queue

from PySide6.QtTest import QTest

from realtime_subtitles.app.lookups import READING, LookupState
from realtime_subtitles.output.save_folder import SAVING_MOVED, SavingNotice
from realtime_subtitles.pipeline.coordinator import Line
from realtime_subtitles.pipeline.stream_worker import FALLING_BEHIND, StreamNotice
from realtime_subtitles.recognition.engine import FINAL, PARTIAL, PC_AUDIO, RecognitionEvent
from realtime_subtitles.translation.translator import PAUSED, TranslationNotice
from realtime_subtitles.ui.qt_bridge import UI_PUMP_MS, UiPump
from realtime_subtitles.ui.subtitle_model import SubtitleModel


class CountingWindow:
    def __init__(self):
        self.refreshes = 0

    def refresh(self):
        self.refreshes += 1


def final(number):
    return Line(number, RecognitionEvent(FINAL, f"line {number}", PC_AUDIO, number * 3.0, number * 3.0 + 2.0, ""))


def test_every_waiting_item_reaches_the_model_and_the_window_repaints_once(qapp):
    items, model, window = queue.Queue(), SubtitleModel(), CountingWindow()
    pump = UiPump(items, model, window)
    for number in (1, 2):
        items.put(final(number))
    for text in ("and", "and then", "and then we"):  # partials arrive faster than the eye can follow
        items.put(RecognitionEvent(PARTIAL, text, PC_AUDIO, 9.0, 10.0, ""))
    assert pump.drain() == 5
    assert [row.original for row in model.rows()] == ["line 1", "line 2", "and then we"]
    assert window.refreshes == 1 and items.empty()


def test_an_empty_queue_repaints_nothing(qapp):
    window = CountingWindow()
    assert UiPump(queue.Queue(), SubtitleModel(), window).drain() == 0
    assert window.refreshes == 0


def test_a_lookup_s_states_go_to_the_popup_and_never_to_the_subtitles(qapp):
    items, shown, model, window = queue.Queue(), [], SubtitleModel(), CountingWindow()
    pump = UiPump(items, model, window, on_lookup=shown.append)
    state = LookupState(1, READING)
    items.put(state)

    pump.drain()

    assert shown == [state] and model.rows() == [] and window.refreshes == 0


def test_notices_also_go_to_the_app_and_lines_do_not(qapp):
    items, told = queue.Queue(), []
    pump = UiPump(items, SubtitleModel(), CountingWindow(), on_notice=told.append)
    notices = [StreamNotice(PC_AUDIO, FALLING_BEHIND, "PC audio is falling behind"),
               TranslationNotice(PAUSED, "Free translation limit reached."), SavingNotice(SAVING_MOVED, "Moved.")]
    for item in [final(1), *notices]:
        items.put(item)
    pump.drain()
    assert told == notices


def test_once_started_the_timer_drains_the_queue_on_its_own(qapp):
    items, model, window = queue.Queue(), SubtitleModel(), CountingWindow()
    pump = UiPump(items, model, window)
    pump.start()
    items.put(final(1))
    QTest.qWait(UI_PUMP_MS * 4)
    assert [row.original for row in model.rows()] == ["line 1"] and window.refreshes == 1
    pump.stop()
    items.put(final(2))
    QTest.qWait(UI_PUMP_MS * 4)
    assert not items.empty()
