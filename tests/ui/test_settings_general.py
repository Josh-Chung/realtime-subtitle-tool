"""The settings window's General page: the interface language (issue #5), the hotkeys (DI4) and starting a
session at launch (SE1)."""

import copy

import pytest
from PySide6.QtGui import QKeySequence

from realtime_subtitles.infra import display_language
from realtime_subtitles.infra.settings import load_defaults
from realtime_subtitles.ui.settings_general import GeneralPage

TAKEN = "Ctrl+Alt+K is taken by another program. Pick another combination in settings."


@pytest.fixture
def windows_in(monkeypatch):
    """Windows' display language, as Follow Windows reads it: English unless a test says otherwise."""
    def use(locale):
        monkeypatch.setattr(display_language, "windows_display_language", lambda: locale)

    use("en-US")
    return use


@pytest.fixture
def page(qapp, windows_in):
    page = GeneralPage(copy.deepcopy(load_defaults()))
    changes = []
    page.changed.connect(lambda *change: changes.append(change))
    page.changes = changes
    yield page
    page.close()


def choose(page, language):
    page.language_box.setCurrentIndex(page.language_box.findData(language))


def waiting(page):
    """The next-start notice and Restart now show together, or neither does."""
    assert page.language_note.isHidden() == page.restart_row.isHidden()
    return not page.language_note.isHidden()


def test_the_language_list_offers_follow_windows_then_each_language_in_its_own_script(page):
    box = page.language_box
    assert [box.itemData(index) for index in range(box.count())] == ["follow_windows", "en", "zh_Hans", "zh_Hant"]
    assert box.itemText(0) == "Follow Windows" and [box.itemText(index) for index in (1, 2, 3)] == [
        "English", "简体中文", "繁體中文"]
    assert box.currentData() == "follow_windows" and not waiting(page)  # the language shown now


def test_a_language_is_saved_at_once_and_waits_for_the_next_start_beside_restart_now(page):
    choose(page, "zh_Hans")
    assert page.changes == [("interface", "language", "zh_Hans")] and waiting(page)
    assert "the next time it starts" in page.language_note.text() and page.restart_button.text() == "Restart now"
    choose(page, "en")  # the language shown now: nothing waits
    assert page.changes[-1] == ("interface", "language", "en") and not waiting(page)


def test_follow_windows_waits_only_when_windows_shows_another_language(page, windows_in):
    choose(page, "en")
    windows_in("zh-HK")
    choose(page, "follow_windows")
    assert waiting(page)
    windows_in("en-GB")
    choose(page, "en")
    choose(page, "follow_windows")
    assert not waiting(page)


def test_restart_now_asks_the_app_to_restart(page):
    asked = []
    page.restart_asked.connect(lambda: asked.append(True))
    choose(page, "zh_Hant")
    page.restart_button.click()
    assert asked == [True]


def test_the_list_shows_the_saved_language_without_saying_it_back(page):
    page.reflect("interface", "language", "zh_Hant")
    assert page.language_box.currentData() == "zh_Hant" and page.changes == [] and waiting(page)


def shown(page, name):
    return page.hotkey_edits[name].keySequence().toString(QKeySequence.SequenceFormat.PortableText)


def test_the_page_opens_on_the_saved_combinations(page):
    assert shown(page, "start_stop_session") == "Ctrl+Alt+S" and shown(page, "show_hide_window") == "Ctrl+Alt+H"
    assert not page.start_at_launch_box.isChecked()


def test_the_microphone_hotkey_has_its_own_row_beside_the_other_two(page):
    """Issue #1: a third hotkey, changed like the other two."""
    assert list(page.hotkey_edits)[:3] == ["start_stop_session", "show_hide_window", "toggle_microphone"]
    assert shown(page, "toggle_microphone") == "Ctrl+Alt+M"


def test_the_lookup_hotkey_has_its_own_row_after_the_others(page):
    """Issue #7: Ctrl+Alt+T looks up the selection, changed like the other hotkeys."""
    assert list(page.hotkey_edits) == ["start_stop_session", "show_hide_window", "toggle_microphone", "lookup"]
    assert shown(page, "lookup") == "Ctrl+Alt+T"


def test_a_recorded_combination_is_said_in_the_hotkeys_own_words(page):
    page.hotkey_edits["show_hide_window"].setKeySequence(QKeySequence("Ctrl+Alt+J"))
    page.hotkey_edits["start_stop_session"].setKeySequence(QKeySequence("Meta+F9"))
    assert page.changes == [("hotkeys", "show_hide_window", "Ctrl+Alt+J"), ("hotkeys", "start_stop_session", "Win+F9")]


def test_an_emptied_field_changes_nothing_and_shows_the_working_combination_again(page):
    page.hotkey_edits["show_hide_window"].clear()
    page.hotkey_edits["show_hide_window"].editingFinished.emit()
    assert page.changes == [] and shown(page, "show_hide_window") == "Ctrl+Alt+H"


def test_a_refused_combination_is_reported_beside_its_field_which_keeps_the_working_one(page):
    page.hotkey_edits["show_hide_window"].setKeySequence(QKeySequence("Ctrl+Alt+K"))
    page.show_hotkey_problem("show_hide_window", TAKEN)
    warning = page.hotkey_warnings["show_hide_window"]
    assert not warning.isHidden() and "Ctrl+Alt+K" in warning.text() and "another" in warning.text()
    assert shown(page, "show_hide_window") == "Ctrl+Alt+H" and page.hotkey_warnings["start_stop_session"].isHidden()
    page.show_hotkey_problem("show_hide_window", "")
    assert warning.isHidden()


def test_a_taken_combination_is_shown_beside_its_field(page):
    page.reflect("hotkeys", "show_hide_window", "Ctrl+Alt+J")
    assert shown(page, "show_hide_window") == "Ctrl+Alt+J" and page.changes == []


def test_starting_a_session_at_launch_is_a_switch(page):
    page.start_at_launch_box.setChecked(True)
    assert page.changes == [("session", "start_at_launch", True)]
    page.reflect("session", "start_at_launch", False)
    assert not page.start_at_launch_box.isChecked()


@pytest.mark.parametrize("ours, qt", [("Win+F9", "Meta+F9"), ("Ctrl+Alt+PageUp", "Ctrl+Alt+PgUp"), ("Ctrl+Insert", "Ctrl+Ins")])
def test_a_saved_combination_in_the_hotkeys_words_shows_in_its_field(page, ours, qt):
    page.reflect("hotkeys", "show_hide_window", ours)
    assert shown(page, "show_hide_window") == qt


def test_reading_by_copying_is_ask_first_yes_or_no_and_saved_at_once(page):
    box = page.copy_box
    assert [box.itemData(i) for i in range(box.count())] == ["ask", "yes", "no"] and box.currentData() == "ask"
    box.setCurrentIndex(box.findData("yes"))
    assert page.changes == [("lookups", "copy_to_read", "yes")]
    page.reflect("lookups", "copy_to_read", "no")  # the popup's answer shows in an open window
    assert box.currentData() == "no" and len(page.changes) == 1


def test_telling_a_pushed_out_entry_is_a_switch_the_popup_can_turn_off(page):
    assert page.tell_pushed_out_box.isChecked()
    page.tell_pushed_out_box.setChecked(False)
    assert page.changes == [("lookups", "tell_pushed_out", False)]
    page.reflect("lookups", "tell_pushed_out", True)
    assert page.tell_pushed_out_box.isChecked() and len(page.changes) == 1
