"""The tray icon and its menu (DI4).

The app lives in the tray: the subtitle window can be hidden, and the menu
holds every control -- start or stop the session, each source, one sentence
per line, show the subtitle window (#7), lock, reset position, the three saving switches (Save lookups: #7), the save folder, the
lookup history (#7), settings, Test my PC and Quit. Each item only tells the app what the user asked; the app answers
with set_state(), so the menu always shows what is true, and showing it
never asks for anything. Clicking the icon brings the window back.
"""

from functools import partial

from PySide6.QtCore import QObject, QRectF, Qt, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from realtime_subtitles.infra.wording import t
from realtime_subtitles.recognition.engine import MICROPHONE, PC_AUDIO
from realtime_subtitles.ui import theme, tokens

APP_NAME = "Realtime Subtitles"
_ICON_SIZES = (16, 20, 24, 32, 40, 48, 64)  # the raster sizes Windows asks for, 100% to 400% scaling


def app_icon() -> QIcon:
    """The app's mark, drawn from the default theme: a subtitle pair on the window's ground."""
    look = theme.load_look(theme.DEFAULT_THEME)
    icon = QIcon()
    for size in _ICON_SIZES:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(look.surface))
        corner = size * tokens.RADII["radius_small"] / _ICON_SIZES[0]
        painter.drawRoundedRect(QRectF(0, 0, size, size), corner, corner)
        bar = size / 8  # the original line: long and bright; the translation beneath: shorter, quieter
        for color, left, top, width in ((look.original, 0.18, 0.40, 0.64), (look.partial, 0.30, 0.60, 0.40)):
            painter.setBrush(QColor(color))
            painter.drawRoundedRect(QRectF(size * left, size * top, size * width, bar), bar / 2, bar / 2)
        painter.end()
        icon.addPixmap(pixmap)
    return icon


class Tray(QObject):
    """GUI thread only."""

    start_stop = Signal()
    source_toggled = Signal(str, bool)
    window_shown_toggled = Signal(bool)  # Show subtitle window (#7, F7)
    lock_toggled = Signal(bool)
    reset_position = Signal()
    transcript_toggled = Signal(bool)
    audio_toggled = Signal(bool)
    lookups_saving_toggled = Signal(bool)  # Save lookups (#7, F6-F7)
    open_save_folder = Signal()
    open_lookups = Signal()  # the lookup history window (#7, F5)
    open_settings = Signal()
    test_my_pc = Signal()
    quit = Signal()
    show_window = Signal()
    one_sentence_toggled = Signal(bool)  # Settings Contract row 17
    switch_asked = Signal()  # B2: offered only while free translation is paused; opens the switch window
    message_clicked = Signal()  # the user clicked the notice the tray showed last

    def __init__(self):
        super().__init__()
        self.menu = QMenu()
        self._session = self._item(t("Start session"), self.start_stop.emit)
        self._switch_item = self._item(t("Switch translator..."), self.switch_asked.emit)
        self._switch_item.setVisible(False)
        self.menu.addSeparator()
        self._sources = {
            PC_AUDIO: self._switch(t("PC audio"), partial(self.source_toggled.emit, PC_AUDIO)),
            MICROPHONE: self._switch(t("Microphone"), partial(self.source_toggled.emit, MICROPHONE)),
        }
        self._one_sentence = self._switch(t("One sentence per line"), self.one_sentence_toggled.emit)
        self.menu.addSeparator()
        self._shown = self._switch(t("Show subtitle window"), self.window_shown_toggled.emit)
        self._lock = self._switch(t("Lock window"), self.lock_toggled.emit)
        self._item(t("Reset position"), self.reset_position.emit)
        self.menu.addSeparator()
        self._transcript = self._switch(t("Save transcript"), self.transcript_toggled.emit)
        self._audio = self._switch(t("Save audio (MP3)"), self.audio_toggled.emit)
        self._lookups_saving = self._switch(t("Save lookups"), self.lookups_saving_toggled.emit)
        self._item(t("Open save folder"), self.open_save_folder.emit)
        self.menu.addSeparator()
        self._item(t("Lookups..."), self.open_lookups.emit)
        self._item(t("Settings..."), self.open_settings.emit)
        self._item(t("Test my PC"), self.test_my_pc.emit)
        self.menu.addSeparator()
        self._item(t("Quit"), self.quit.emit)
        self.icon = QSystemTrayIcon(app_icon(), self)
        self.icon.setToolTip(APP_NAME)
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._activated)
        self.icon.messageClicked.connect(self.message_clicked.emit)

    def _item(self, text: str, asked) -> QAction:
        action = self.menu.addAction(text)
        action.triggered.connect(lambda checked=False: asked())
        return action

    def _switch(self, text: str, asked) -> QAction:
        action = self.menu.addAction(text)
        action.setCheckable(True)
        # the user's click only (setChecked() never triggers); a named parameter, or PySide6 picks
        # the no-argument triggered() and the new state is lost
        action.triggered.connect(lambda checked: asked(checked))
        return action

    def _activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_window.emit()

    def set_paused(self, paused: bool) -> None:
        """While free translation is paused, the menu offers the switch window (B2)."""
        self._switch_item.setVisible(paused)

    def set_state(self, running: bool, sources: dict, locked: bool, transcript: bool, audio: bool,
                  one_sentence: bool, lookups: bool, shown: bool) -> None:
        """Show what is true now; tells the app nothing."""
        self._session.setText(t("Stop session") if running else t("Start session"))
        for source, action in self._sources.items():
            action.setChecked(bool(sources.get(source)))
        self._one_sentence.setChecked(one_sentence)
        self._shown.setChecked(shown)
        self._lock.setChecked(locked)
        self._transcript.setChecked(transcript)
        self._audio.setChecked(audio)
        self._lookups_saving.setChecked(lookups)
