"""The settings window: its pages, its dark warm look, and changes passed on both ways."""

import copy

import numpy as np
import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor

from realtime_subtitles.infra import wording
from realtime_subtitles.infra.settings import load_defaults
from realtime_subtitles.recognition.engine import MICROPHONE, PC_AUDIO
from realtime_subtitles.translation.quota import Usage
from realtime_subtitles.ui import theme, tokens
from realtime_subtitles.ui.settings_parts import settings_font
from realtime_subtitles.ui.settings_window import SettingsWindow
from tests.ui.test_subtitle_window import grey


class QuietMeter(QObject):
    """Stands in for the level meter: never opens a microphone."""

    reading = Signal(float, str)
    problem = Signal(str)

    def start(self, name, channel):
        pass

    def stop(self):
        pass


class NoKeys:
    def load(self, provider):
        return ""

    def save(self, provider, key):
        pass


def make(qapp):
    window = SettingsWindow(copy.deepcopy(load_defaults()), list_devices=lambda: [],  # never the real audio system
                            meter=QuietMeter(), keys=NoKeys(), usage=lambda: Usage(None))  # nor the real key store
    changes = []
    window.changed.connect(lambda *change: changes.append(change))
    return window, changes


def test_help_and_warnings_with_nothing_to_say_ask_qt_for_no_impossible_size(qapp):
    """The exe's console filled with "Negative sizes (432,-1) are not possible": an empty label asked for height -1."""
    from PySide6.QtCore import qInstallMessageHandler

    from realtime_subtitles.ui.settings_parts import HelpText, WarningText

    messages = []
    previous = qInstallMessageHandler(lambda kind, context, text: messages.append(text))
    try:
        window, _ = make(qapp)
        helps, warnings = window.findChildren(HelpText), window.findChildren(WarningText)
        for label in helps:
            label.say("Some help.")
            label.say("")
        for label in warnings:
            label.say(["A problem."])
            label.say([])
    finally:
        qInstallMessageHandler(previous)
    assert helps and warnings and [text for text in messages if "QWidget::" in text] == []
    assert all(label.minimumHeight() == 0 for label in helps + warnings)  # hidden, they hold no room


def test_a_change_on_any_page_leaves_the_window_as_one_signal(qapp):
    window, changes = make(qapp)
    assert [page.title for page in window.pages][0] == "Subtitles"
    window.pages[0].pairs_box.setValue(2)
    assert changes == [("window", "line_pairs", 2)]


def test_restart_now_on_the_general_page_leaves_the_window_as_its_own_signal(qapp):
    window, changes = make(qapp)
    asked = []
    window.restart_asked.connect(lambda: asked.append(True))
    general = next(page for page in window.pages if page.title == "General")
    general.restart_button.click()
    assert asked == [True]


def test_a_change_from_the_tray_reaches_the_open_window_s_pages(qapp):
    window, changes = make(qapp)
    window.reflect("window", "line_pairs", 6)
    assert window.pages[0].pairs_box.value() == 6 and changes == []


@pytest.mark.parametrize("source", [PC_AUDIO, MICROPHONE])
def test_a_source_s_switch_in_settings_shows_on_from_off_without_color(qapp, source):
    """The M5 gate on source switches, H5: in a greyscale copy, the box is filled when on and outlined when off."""
    window, _ = make(qapp)
    page = next(page for page in window.pages if page.title == "Sources")
    window.page_list.setCurrentRow(window.pages.index(page))
    window.resize(window.sizeHint())
    window.show()
    qapp.processEvents()
    box = page.source_boxes[source]
    pictures = {}
    for on in (True, False):
        box.setChecked(on)
        qapp.processEvents()
        pictures[on] = grey(box.grab().toImage())
    window.close()
    tick = pictures[True][:, : pictures[True].shape[0]]  # the box, left of its words: as wide as the row is tall
    changed = np.abs(tick - pictures[False][:, : tick.shape[1]]) > 255 // 10  # a tenth of the grey range or more
    assert changed.mean() > 0.25, changed.mean()


def test_the_window_is_its_own_dark_warm_surface_whatever_the_subtitle_theme(qapp):
    window, _ = make(qapp)
    window.resize(window.sizeHint())
    window.show()
    qapp.processEvents()
    corner = window.grab().toImage().pixelColor(2, window.grab().height() - 3)
    assert corner == QColor(theme.settings_colors()["surface_settings"])
    window.close()


def test_a_traditional_interface_reads_in_windows_own_traditional_face(qapp):
    """The bundled face is the Simplified design: Traditional readers get Windows' own Traditional shapes (#5)."""
    assert settings_font("body").families()[0] == tokens.FONT_FAMILY
    wording.use(wording.SIMPLIFIED)
    assert settings_font("body").families()[0] == tokens.FONT_FAMILY
    wording.use(wording.TRADITIONAL)
    assert settings_font("body").families() == [tokens.FONT_TRADITIONAL, tokens.FONT_FAMILY, tokens.FONT_FALLBACK]


def test_open_shows_and_raises_it(qapp):
    window, _ = make(qapp)
    window.open()
    qapp.processEvents()
    assert window.isVisible() and window.windowTitle().startswith("Settings")
    window.close()


def test_a_session_starting_reaches_the_pages_that_wait_for_the_next_one(qapp):
    window, changes = make(qapp)
    saving = next(page for page in window.pages if page.title == "Saving")
    window.set_running(True)
    saving.audio_box.setChecked(True)
    assert not saving.audio_note.isHidden() and changes == [("audio_file", "enabled", True)]


def test_no_help_or_warning_text_is_ever_cut_short(qapp):
    from PySide6.QtWidgets import QLabel

    from realtime_subtitles.ui.settings_parts import HelpText, WarningText

    window, _ = make(qapp)
    window.show()
    for row in range(window.page_list.count()):
        window.page_list.setCurrentRow(row)
        qapp.processEvents()
        for label in window.pages[row].findChildren(QLabel):
            if isinstance(label, (HelpText, WarningText)) and not label.isHidden():
                assert label.height() >= label.heightForWidth(label.width()), (window.pages[row].title, label.text()[:60])
    window.close()


def test_a_refused_hotkey_reaches_the_general_page(qapp):
    window, _ = make(qapp)
    general = next(page for page in window.pages if page.title == "General")
    window.show_hotkey_problem("start_stop_session", "Ctrl+Alt+S is taken by another program.")
    assert not general.hotkey_warnings["start_stop_session"].isHidden()
