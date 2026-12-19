"""Every label and button is wide enough for its text, in each language (issue #5; H4).

Each window is built in English, Simplified and Traditional Chinese, shown so
its layout runs, and in each state that changes its words. A text is clipped
when its widget is narrower than the text needs -- or, wrapped, shorter -- or
when the widget runs past the edge of what holds it: the window, or the
settings pages' scroll area, which scrolls down but never sideways.
"""

import copy
from functools import partial

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QAbstractButton, QComboBox, QLabel, QScrollArea, QWidget

from realtime_subtitles.app.gui import start_interface_language
from realtime_subtitles.app.model_download import plan_download
from realtime_subtitles.lookup.history import Lookup
from realtime_subtitles.infra import display_language
from realtime_subtitles.infra.settings import load_defaults
from realtime_subtitles.infra.wording import ENGLISH, SIMPLIFIED, TRADITIONAL
from realtime_subtitles.translation.quota import Usage
from realtime_subtitles.ui import test_my_pc_window as pc_window
from realtime_subtitles.ui import theme
from realtime_subtitles.ui.lookup_history import LookupHistoryWindow
from realtime_subtitles.ui.lookup_popup import LookupPopup
from realtime_subtitles.ui.model_download_window import ModelDownloadWindow
from realtime_subtitles.ui.settings_window import SettingsWindow
from realtime_subtitles.ui.subtitle_model import SubtitleModel
from realtime_subtitles.ui.subtitle_window import SubtitleWindow
from realtime_subtitles.ui.switch_translator import SwitchTranslatorWindow
from tests.app.test_model_download import FakeServer, tiny_spec
from tests.ui.test_interface_language import NoKeys, QuietMeter, popup_states
from tests.ui.test_test_my_pc_window import FakeCheck, record


@pytest.fixture(params=(ENGLISH, SIMPLIFIED, TRADITIONAL))
def language(request, qapp, monkeypatch):
    """One interface language, loaded as the app loads it; Windows' own in English, so nothing waits by itself."""
    monkeypatch.setattr(display_language, "windows_display_language", lambda: "en-US")
    translator = start_interface_language(qapp, {"interface": {"language": request.param}})
    yield request.param
    if translator is not None:
        qapp.removeTranslator(translator)


def clipped(root: QWidget) -> list[str]:
    """Each text shown in root whose widget is narrower than the text needs, or, wrapped, shorter."""
    found = []
    for widget in [root, *root.findChildren(QWidget)]:
        if not widget.isVisibleTo(root) and widget is not root:
            continue
        if isinstance(widget, QLabel) and widget.text():
            if widget.wordWrap():
                short = widget.height() < widget.heightForWidth(widget.width())
            else:
                short = widget.width() < widget.sizeHint().width()
        elif isinstance(widget, QAbstractButton) and widget.text():
            short = widget.width() < widget.sizeHint().width()
        elif isinstance(widget, QComboBox) and widget.count():
            short = widget.width() < widget.sizeHint().width()
        else:
            continue
        if short or past_the_edge(widget, root):
            found.append(widget.currentText() if isinstance(widget, QComboBox) else widget.text())
    return found


def past_the_edge(widget: QWidget, root: QWidget) -> bool:
    """Runs past what holds it: a scroll area's viewport sideways (down, it scrolls), else the window either way."""
    holder = widget.parentWidget()
    while holder is not None and holder is not root and not isinstance(holder.parentWidget(), QScrollArea):
        holder = holder.parentWidget()
    scrolls = holder is not None and isinstance(holder.parentWidget(), QScrollArea)
    holder = holder if scrolls else root
    corner = widget.mapTo(holder, QPoint(0, 0))
    sideways = corner.x() < 0 or corner.x() + widget.width() > holder.width()
    return sideways or (not scrolls and (corner.y() < 0 or corner.y() + widget.height() > holder.height()))


def shown(qapp, window: QWidget) -> QWidget:
    window.show()
    qapp.processEvents()
    return window


def test_the_check_finds_a_clipped_label_and_passes_one_that_fits(qapp):
    root = QWidget()
    narrow, wide = QLabel("A label far too long for ten pixels", root), QLabel("Fits", root)
    narrow.setFixedWidth(10)
    wide.move(0, 40)
    wide.adjustSize()
    try:
        assert clipped(shown(qapp, root)) == ["A label far too long for ten pixels"]
    finally:
        root.close()


def test_the_check_finds_a_row_cut_off_at_a_scroll_area_s_edge(qapp):
    page = QWidget()
    QLabel("Wider than the scroll area shows", page).setFixedWidth(400)
    area = QScrollArea()
    area.setWidget(page)
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)  # as the settings window has it
    page.setMinimumWidth(400)
    area.resize(200, 100)
    try:
        assert clipped(shown(qapp, area)) == ["Wider than the scroll area shows"]
    finally:
        area.close()


@pytest.mark.parametrize("provider", ["microsoft", "custom"])  # Custom shows its own fields
def test_every_settings_page_fits_its_words(qapp, language, provider):
    settings = copy.deepcopy(load_defaults())
    settings["interface"]["language"] = SIMPLIFIED if language == ENGLISH else ENGLISH  # the next-start notice shows
    settings["translator"]["provider"] = provider
    window = SettingsWindow(settings, list_devices=lambda: [], meter=QuietMeter(), keys=NoKeys(),
                            usage=lambda: Usage(None))
    try:
        shown(qapp, window)
        found = {}
        for index, page in enumerate(window.pages):
            window.page_list.setCurrentRow(index)
            qapp.processEvents()
            found[page.title] = clipped(window)
        assert {title: texts for title, texts in found.items() if texts} == {}
    finally:
        window.close()
        window.deleteLater()


def test_the_subtitle_window_s_buttons_fit_their_words(qapp, language):
    window = SubtitleWindow(SubtitleModel(pairs=4), theme.load_look(theme.DEFAULT_THEME), True)
    window.place({})  # where and how big the app opens it, with nothing saved yet
    try:
        assert clipped(shown(qapp, window)) == []
    finally:
        window.close()
        window.deleteLater()


def test_the_switch_window_fits_its_words(qapp, language):
    settings = copy.deepcopy(load_defaults())
    settings["translator"].update(base_url="https://example.invalid/v1", models={"custom": "own-model"})
    window = SwitchTranslatorWindow(settings, keys=NoKeys())
    try:
        window.open()
        qapp.processEvents()
        assert clipped(window) == []
    finally:
        window.close()
        window.deleteLater()


def test_the_model_download_window_fits_its_words(qapp, language, tmp_path):
    window = ModelDownloadWindow(planner=partial(plan_download, tiny_spec(), tmp_path, free=lambda folder: 10**9),
                                 opener=FakeServer(), runner=lambda work: work(), pause=lambda seconds: None)
    try:
        window.open()
        qapp.processEvents()
        before = clipped(window)
        window.action.click()  # downloaded and checked
        qapp.processEvents()
        assert before + clipped(window) == []
    finally:
        window.close()


def test_test_my_pc_fits_its_words(qapp, language):
    settings = copy.deepcopy(load_defaults())
    window = pc_window.TestMyPcWindow(settings, spawn=FakeCheck(report=record(one_source=True)),
                                      runner=lambda work: work())
    try:
        window.open()
        qapp.processEvents()
        before = clipped(window)
        window.action.click()  # the advice, with a button for each source to turn off
        qapp.processEvents()
        assert not window.turn_off[next(iter(window.turn_off))].isHidden()
        assert before + clipped(window) == []
    finally:
        window.close()


def test_the_lookup_popup_fits_its_words_in_every_state(qapp, language):
    popup, found = LookupPopup(copy=lambda text: None), []
    try:
        for state in popup_states("No key is kept."):
            popup.show_state(state)
            found += clipped(shown(qapp, popup))
        assert found == []
    finally:
        popup.close()


def test_the_lookup_history_window_fits_its_words(qapp, language):
    from datetime import datetime

    window = LookupHistoryWindow(copy=lambda text: None)
    try:
        window.open([])
        found = clipped(window)
        window.set_saving(True)
        window.open([Lookup(datetime(2026, 12, 19, 14, 5), "look this up", "划词")])
        qapp.processEvents()
        assert found + clipped(window) == []
    finally:
        window.close()
