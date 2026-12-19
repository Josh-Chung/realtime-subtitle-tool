"""The lookup history window (#7, F5): each lookup of this run, newest first.

Opened from the tray's Lookups... Each lookup shows its time, the selected
text whole and its translation, with Copy for the translation; both texts
can also be selected, and show as typed, never as markup. As in the popup,
the translation ranks first, in the body style; the time and the selected
text sit in the help style. Lookups are a section's gap apart, more than the
gap inside one (H2). Clear asks the history to forget them all. The window
only shows what it is given: the history (lookup/history.py) is the one
that keeps them, in memory only.
"""

from typing import Callable

from PySide6.QtCore import Qt, Signal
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
        self.note = HelpText(t("The lookups of this run, newest first. They are kept in memory only, so quitting the "
                               "app clears them."))
        self.empty = HelpText(t("No lookups yet."))
        self._list = QWidget()
        self._rows = QVBoxLayout(self._list)
        self._rows.setContentsMargins(0, 0, 0, 0)
        self._rows.setSpacing(space["space_settings_section"])
        self._rows.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._scroller = QScrollArea()
        self._scroller.setWidget(self._list)
        self._scroller.setWidgetResizable(True)
        self._scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroller.setMinimumWidth(measure() + space["space_settings_row"])  # the style sheet's scroll bar
        self.clear = QPushButton(t("Clear"))
        self.clear.clicked.connect(self.clear_asked)
        row = QHBoxLayout()
        row.addWidget(self.clear)
        row.addStretch(1)
        for widget in (self.note, self.empty, self._scroller):
            column.addWidget(widget)
        column.setStretchFactor(self._scroller, 1)
        column.addLayout(row)
        self.entries: list[_Entry] = []

    def open(self, lookups: list[Lookup]) -> None:
        """Shown with these lookups, newest first, sized to them within the screen."""
        self._show(lookups)
        room = QGuiApplication.primaryScreen().availableGeometry().height() - 2 * theme.layout()["space_window_margin"]
        self.resize(self.sizeHint().width(), min(self.sizeHint().height(), room))
        self.show()
        self.raise_()
        self.activateWindow()

    def show_lookups(self, lookups: list[Lookup]) -> None:
        """The history changed: an open window follows it; a closed one builds nothing until it opens."""
        if self.isVisible():
            self._show(lookups)

    def _show(self, lookups: list[Lookup]) -> None:
        for entry in self.entries:
            self._rows.removeWidget(entry)
            entry.deleteLater()
        self.entries = [_Entry(lookup, self._copy) for lookup in lookups]
        for entry in self.entries:
            self._rows.addWidget(entry)
        self.empty.setHidden(bool(lookups))
        self._scroller.setHidden(not lookups)
        self.clear.setEnabled(bool(lookups))
