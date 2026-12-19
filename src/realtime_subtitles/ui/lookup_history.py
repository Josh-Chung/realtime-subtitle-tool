"""The lookup history window (#7, F5): each lookup of this run, newest first.

Opened from the tray's Lookups... Each lookup shows its time, the selected
text whole and its translation, with Copy for the translation; both texts
can also be selected, and show as typed, never as markup. As in the popup,
the translation ranks first, in the body style; the time and the selected
text sit in the help style. Lookups are a section's gap apart, more than the
gap inside one (H2). Clear asks the history to forget them all. The window
only shows what it is given: the history (lookup/history.py) is the one
that keeps them, in memory only.

It grows to show its lookups whole, as it opens and as one arrives, up to
the screen's height, and scrolls past that; it never shrinks under a size
the user chose. Qt's scroll area keeps the size its contents had when first
measured, so the window measures them itself (Josh, 2026-12-19: opened, it
could not show even one lookup).
"""

from typing import Callable

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from realtime_subtitles.infra.wording import t
from realtime_subtitles.lookup.history import Lookup
from realtime_subtitles.ui import theme
from realtime_subtitles.ui.settings_parts import HelpText, measure, settings_font, style_sheet
from realtime_subtitles.ui.tray import APP_NAME, app_icon


def _text(font: QFont, color: str = "") -> QLabel:
    """A lookup's own words: wrapped at the measure, selectable, and plain text whatever they hold."""
    label = QLabel()
    label.setFont(font)
    label.setWordWrap(True)
    label.setFixedWidth(measure())
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    if color:
        label.setStyleSheet(f"color: {color};")
    return label


class _Scroller(QScrollArea):
    """Its size hint is its contents' size now, not as they were first measured."""

    def sizeHint(self) -> QSize:
        frame = 2 * self.frameWidth()
        return self.widget().sizeHint() + QSize(frame + self.verticalScrollBar().sizeHint().width(), frame)


class _Entry(QWidget):
    """One lookup: its time, the selected text, its translation and Copy."""

    def __init__(self, lookup: Lookup, copy: Callable[[str], None]):
        super().__init__()
        help_color = theme.settings_colors()["text_help"]
        lines = QVBoxLayout(self)
        lines.setContentsMargins(0, 0, 0, 0)
        lines.setSpacing(theme.layout()["space_settings_row"])
        self.time, self.text = _text(settings_font("help"), help_color), _text(settings_font("help"), help_color)
        self.translation = _text(settings_font("body"))
        self.time.setText(lookup.time.strftime("%H:%M:%S"))
        self.text.setText(lookup.text)
        self.translation.setText(lookup.translation)
        self.copy = QPushButton(t("Copy"))
        self.copy.clicked.connect(lambda: copy(lookup.translation))
        row = QHBoxLayout()
        row.addWidget(self.copy)
        row.addStretch(1)
        for label in (self.time, self.text, self.translation):
            lines.addWidget(label)
        lines.addLayout(row)


class LookupHistoryWindow(QWidget):
    """The lookup history from the tray: this run's lookups, newest first, each with Copy; Clear asks to forget."""

    clear_asked = Signal()

    def __init__(self, copy: Callable[[str], None] | None = None):
        super().__init__(None, Qt.WindowType.Window)
        self.setWindowTitle(t("Lookups - {app}", app=APP_NAME))
        self.setWindowIcon(app_icon())
        self.setStyleSheet(style_sheet())
        self._copy = copy or (lambda text: QGuiApplication.clipboard().setText(text))
        space = theme.layout()
        column = QVBoxLayout(self)
        column.setContentsMargins(*[space["space_settings_padding"]] * 4)
        column.setSpacing(space["space_settings_section"])
        self.note = HelpText()
        self.set_saving(False)
        self.empty = HelpText(t("No lookups yet."))
        self._list = QWidget()
        self._rows = QVBoxLayout(self._list)
        self._rows.setContentsMargins(0, 0, 0, 0)
        self._rows.setSpacing(space["space_settings_section"])
        self._rows.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroller = _Scroller()
        self.scroller.setWidget(self._list)
        self.scroller.setWidgetResizable(True)
        self.scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroller.setMinimumWidth(measure() + space["space_settings_row"])  # the style sheet's scroll bar
        self.clear = QPushButton(t("Clear"))
        self.clear.clicked.connect(self.clear_asked)
        row = QHBoxLayout()
        row.addWidget(self.clear)
        row.addStretch(1)
        for widget in (self.note, self.empty, self.scroller):
            column.addWidget(widget)
        column.setStretchFactor(self.scroller, 1)
        column.addLayout(row)
        self.entries: list[_Entry] = []

    def set_saving(self, on: bool) -> None:
        """Save lookups: the note says where else the lookups are while it is on."""
        self.note.say(t("The lookups of this run, newest first. Quitting the app clears this list, but Save "
                        "lookups is on: each lookup is also in the day's file in the save folder.") if on else
                      t("The lookups of this run, newest first. They are kept in memory only, so quitting the "
                        "app clears them."))

    def open(self, lookups: list[Lookup]) -> None:
        """Shown with these lookups, newest first, tall enough for them within the screen."""
        self._show(lookups)
        self.show()
        self._fit()
        self.raise_()
        self.activateWindow()

    def show_lookups(self, lookups: list[Lookup]) -> None:
        """The history changed: an open window follows it; a closed one builds nothing until it opens."""
        if self.isVisible():
            self._show(lookups)
            self._fit()

    def _show(self, lookups: list[Lookup]) -> None:
        for entry in self.entries:
            self._rows.removeWidget(entry)
            entry.deleteLater()
        self.entries = [_Entry(lookup, self._copy) for lookup in lookups]
        for entry in self.entries:
            self._rows.addWidget(entry)
        self.empty.setHidden(bool(lookups))
        self.scroller.setHidden(not lookups)
        self.clear.setEnabled(bool(lookups))

    def _fit(self) -> None:
        """Grown to show every lookup, within the screen it is on, which it is kept inside; never shrunk."""
        self.scroller.updateGeometry()
        self.layout().activate()
        screen = (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        margin = theme.layout()["space_window_margin"]
        frame = self.frameGeometry().height() - self.height()  # the title bar and borders
        wanted = min(self.sizeHint().height(), screen.height() - 2 * margin - frame)
        if wanted > self.height():
            self.resize(self.width(), wanted)
        bottom = screen.bottom() - margin
        if self.frameGeometry().bottom() > bottom:
            self.move(self.x(), max(screen.top() + margin, bottom - self.frameGeometry().height()))
