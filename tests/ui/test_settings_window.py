"""The settings window: its pages, its dark warm look, and changes passed on both ways."""

import copy

from PySide6.QtGui import QColor

from realtime_subtitles.infra.settings import load_defaults
from realtime_subtitles.ui import theme
from realtime_subtitles.ui.settings_window import SettingsWindow


def make(qapp):
    window = SettingsWindow(copy.deepcopy(load_defaults()))
    changes = []
    window.changed.connect(lambda *change: changes.append(change))
    return window, changes


def test_a_change_on_any_page_leaves_the_window_as_one_signal(qapp):
    window, changes = make(qapp)
    assert [page.title for page in window.pages][0] == "Subtitles"
    window.pages[0].pairs_box.setValue(2)
    assert changes == [("window", "line_pairs", 2)]


def test_a_change_from_the_tray_reaches_the_open_window_s_pages(qapp):
    window, changes = make(qapp)
    window.reflect("window", "line_pairs", 6)
    assert window.pages[0].pairs_box.value() == 6 and changes == []


def test_the_window_is_its_own_dark_warm_surface_whatever_the_subtitle_theme(qapp):
    window, _ = make(qapp)
    window.resize(window.sizeHint())
    window.show()
    qapp.processEvents()
    corner = window.grab().toImage().pixelColor(2, window.grab().height() - 3)
    assert corner == QColor(theme.settings_colors()["surface_settings"])
    window.close()


def test_open_shows_and_raises_it(qapp):
    window, _ = make(qapp)
    window.open()
    qapp.processEvents()
    assert window.isVisible() and window.windowTitle().startswith("Settings")
    window.close()
