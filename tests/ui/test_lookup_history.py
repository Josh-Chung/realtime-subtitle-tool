"""The lookup history window (#7, F5): each lookup of this run, newest first, with Copy, and Clear."""

from datetime import datetime

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest

from realtime_subtitles.lookup.history import Lookup
from realtime_subtitles.ui.lookup_history import LookupHistoryWindow
from realtime_subtitles.ui.settings_parts import settings_font


@pytest.fixture
def window(qapp):
    copied, cleared = [], []
    made = LookupHistoryWindow(copy=copied.append)
    made.clear_asked.connect(lambda: cleared.append(True))
    made.copied, made.cleared = copied, cleared
    yield made
    made.close()
    made.deleteLater()


def lookup(second: int, text: str, translation: str) -> Lookup:
    return Lookup(datetime(2026, 12, 19, 14, 5, second), text, translation)


def shown(window) -> list[tuple[str, str, str]]:
    return [(entry.time.text(), entry.text.text(), entry.translation.text()) for entry in window.entries]


def test_it_opens_with_each_lookup_newest_first_its_time_text_and_translation(window):
    window.open([lookup(12, "second", "第二"), lookup(1, "first", "第一")])
    assert window.isVisible() and window.empty.isHidden()
    assert shown(window) == [("14:05:12", "second", "第二"), ("14:05:01", "first", "第一")]
    assert "memory only" in window.note.text()


def test_copy_copies_that_lookup_s_translation(window):
    window.open([lookup(12, "second", "第二"), lookup(1, "first", "第一")])
    QTest.mouseClick(window.entries[1].copy, Qt.MouseButton.LeftButton)
    assert window.copied == ["第一"]


def test_clear_asks_the_history_to_forget_and_an_empty_history_says_so(window):
    window.open([lookup(1, "first", "第一")])
    QTest.mouseClick(window.clear, Qt.MouseButton.LeftButton)
    assert window.cleared == [True]
    window.show_lookups([])  # the history's answer
    assert window.entries == [] and not window.empty.isHidden() and not window.clear.isEnabled()


def test_a_lookup_added_while_it_is_open_shows_at_once(window):
    window.open([lookup(1, "first", "第一")])
    window.show_lookups([lookup(12, "second", "第二"), lookup(1, "first", "第一")])
    assert [text for _, text, _ in shown(window)] == ["second", "first"]


def test_while_closed_it_builds_nothing_and_opens_with_what_it_is_given(window):
    window.show_lookups([lookup(1, "first", "第一")])
    assert window.entries == []
    window.open([lookup(12, "second", "第二")])
    assert [text for _, text, _ in shown(window)] == ["second"]


def test_a_long_selection_is_shown_whole_and_as_typed(window):
    """The popup shows 6 lines at most; the history, all of it (F4). Selected text that looks like markup is still
    text."""
    text = "\n".join(f"line {number}" for number in range(12)) + "\n<b>not bold</b>"
    window.open([lookup(1, text, "<i>also text</i>")])
    entry = window.entries[0]
    assert entry.text.text() == text and entry.text.textFormat() == Qt.TextFormat.PlainText
    assert entry.translation.textFormat() == Qt.TextFormat.PlainText


def test_the_text_can_be_selected_and_ranks_below_its_translation(window):
    """As in the popup: the translation in the body style, the selected text and time in the help style (H4)."""
    window.open([lookup(1, "first", "第一")])
    entry = window.entries[0]
    assert entry.text.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse
    assert entry.translation.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse
    assert entry.translation.font().pointSize() == settings_font("body").pointSize()
    assert entry.text.font().pointSize() == entry.time.font().pointSize() == settings_font("help").pointSize()


LONG = ("The quarterly report shows a steady rise in subscriptions, with most of the growth coming from the new annual "
        "plan introduced in October, while monthly plans held level through the season.")


def all_in_view(window, qapp) -> bool:
    qapp.processEvents()
    return window.scroller.verticalScrollBar().maximum() == 0


def test_opened_after_an_empty_open_it_shows_its_lookups_whole(window, qapp):
    """Josh, 2026-12-19: the window could not show even one lookup. The scroll area kept the size its contents had when
    first measured, empty."""
    window.open([])
    qapp.processEvents()
    window.close()
    window.open([lookup(1, LONG, LONG), lookup(2, "second", "第二"), lookup(3, LONG, "第三")])
    assert all_in_view(window, qapp)


def test_lookups_that_arrive_while_it_is_open_make_it_grow_to_show_them(window, qapp):
    window.open([])
    qapp.processEvents()
    window.show_lookups([lookup(1, LONG, LONG), lookup(2, "second", "第二")])
    assert all_in_view(window, qapp)


def test_it_never_grows_past_the_screen_and_scrolls_instead(window, qapp):
    window.open([lookup(second % 60, LONG, LONG) for second in range(100)])
    qapp.processEvents()
    assert QGuiApplication.primaryScreen().availableGeometry().contains(window.frameGeometry())
    assert not all_in_view(window, qapp)


def test_a_size_the_user_chose_is_kept_when_fewer_lookups_come(window, qapp):
    window.open([lookup(1, LONG, LONG), lookup(2, LONG, LONG)])
    qapp.processEvents()
    window.resize(window.width(), window.height() + 120)  # the user drags it taller
    tall = window.height()
    window.show_lookups([])
    qapp.processEvents()
    assert window.height() == tall


def test_its_note_says_lookups_are_also_saved_while_save_lookups_is_on(window):
    window.open([])
    assert "memory only" in window.note.text()
    window.set_saving(True)
    assert "memory only" not in window.note.text() and "save folder" in window.note.text()
    window.set_saving(False)
    assert "memory only" in window.note.text()
