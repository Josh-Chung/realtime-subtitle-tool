"""The settings window: one page per kind of setting, picked from a list on the left.

It saves nothing itself. Every change leaves as one signal, (section, key,
value), for the controller to save and apply; a change made elsewhere (the
tray) comes back through reflect(), so an open window never shows a stale
switch. Closing it hides it; the next open shows it as it was.
"""

from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QListWidget, QScrollArea, QStackedWidget, QWidget

from realtime_subtitles.audio.devices import list_wasapi_devices
from realtime_subtitles.infra.wording import t
from realtime_subtitles.ui import theme
from realtime_subtitles.ui.settings_general import GeneralPage
from realtime_subtitles.ui.settings_look import LookPage
from realtime_subtitles.ui.settings_parts import Page, settings_font, style_sheet
from realtime_subtitles.ui.settings_saving import SavingPage
from realtime_subtitles.ui.settings_sources import SourcesPage
from realtime_subtitles.ui.settings_translation import TranslationPage
from realtime_subtitles.ui.tray import APP_NAME, app_icon


class SettingsWindow(QWidget):
    changed = Signal(str, str, object)
    restart_asked = Signal()  # the General page's Restart now

    def __init__(self, settings: dict, pick_color: Callable | None = None, pick_folder: Callable | None = None,
                 list_devices: Callable | None = None, meter=None, keys=None, usage: Callable | None = None):
        super().__init__(None, Qt.WindowType.Window)
        self.setWindowTitle(t("Settings - {app}", app=APP_NAME))
        self.setWindowIcon(app_icon())
        self.setStyleSheet(style_sheet())
        self._general = GeneralPage(settings)
        self._general.restart_asked.connect(self.restart_asked)
        sources = SourcesPage(settings, list_devices or list_wasapi_devices, meter)
        self.pages: list[Page] = [LookPage(settings["window"], pick_color), sources, TranslationPage(settings, keys, usage),
                                  SavingPage(settings, pick_folder), self._general]
        space = theme.layout()
        self.page_list, self._stack = QListWidget(), QStackedWidget()
        self.page_list.setFont(settings_font("body"))
        for page in self.pages:
            self.page_list.addItem(page.title)
            scroller = QScrollArea()
            scroller.setWidget(page)
            scroller.setWidgetResizable(True)
            scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self._stack.addWidget(scroller)
            page.changed.connect(self.changed)
        self.page_list.setFixedWidth(self.page_list.sizeHintForColumn(0) + 2 * space["space_settings_padding"])
        self.page_list.currentRowChanged.connect(self._stack.setCurrentIndex)
        self.page_list.setCurrentRow(0)
        line = QHBoxLayout(self)
        line.setContentsMargins(*[space["space_settings_padding"]] * 4)
        line.setSpacing(space["space_settings_padding"])
        line.addWidget(self.page_list)
        line.addWidget(self._stack, 1)
        widest = max(page.sizeHint().width() for page in self.pages)
        tallest = max(page.sizeHint().height() for page in self.pages)
        room = QGuiApplication.primaryScreen().availableGeometry().height() - 2 * space["space_window_margin"]
        self._stack.setMinimumWidth(widest + self._scroll_bar_width())
        self.resize(self.page_list.width() + widest + self._scroll_bar_width() + 3 * space["space_settings_padding"],
                    min(tallest + 2 * space["space_settings_padding"], room))

    def _scroll_bar_width(self) -> int:
        return theme.layout()["space_settings_row"]  # the style sheet's scroll bar

    def reflect(self, section: str, key: str, value) -> None:
        for page in self.pages:
            page.reflect(section, key, value)

    def show_hotkey_problem(self, name: str, text: str) -> None:
        self._general.show_hotkey_problem(name, text)

    def set_running(self, running: bool) -> None:
        for page in self.pages:
            page.set_running(running)

    def open(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
