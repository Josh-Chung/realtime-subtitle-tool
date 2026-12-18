"""The settings window's General page: the two hotkeys (DI4) and starting a session at launch (SE1)."""

import copy

import pytest
from PySide6.QtGui import QKeySequence

from realtime_subtitles.infra.settings import load_defaults
from realtime_subtitles.ui.settings_general import GeneralPage

TAKEN = "Ctrl+Alt+K is taken by another program. Pick another combination in settings."


@pytest.fixture
def page(qapp):
    page = GeneralPage(copy.deepcopy(load_defaults()))
    changes = []
    page.changed.connect(lambda *change: changes.append(change))
    page.changes = changes
    yield page
    page.close()


def shown(page, name):
    return page.hotkey_edits[name].keySequence().toString(QKeySequence.SequenceFormat.PortableText)


def test_the_page_opens_on_the_saved_combinations(page):
    assert shown(page, "start_stop_session") == "Ctrl+Alt+S" and shown(page, "show_hide_window") == "Ctrl+Alt+H"
    assert not page.start_at_launch_box.isChecked()


def test_the_microphone_hotkey_has_its_own_row_beside_the_other_two(page):
    """Issue #1: a third hotkey, changed like the other two."""
    assert list(page.hotkey_edits) == ["start_stop_session", "show_hide_window", "toggle_microphone"]
    assert shown(page, "toggle_microphone") == "Ctrl+Alt+M"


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
