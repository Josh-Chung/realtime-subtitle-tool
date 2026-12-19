"""The lookup popup (#7, F4): the selected text, its translation, and each step's question, by the pointer.

A frameless window on top, in the settings windows' look: their roles, text
styles and measure (V1, H1-H5). The translation ranks first, in the body
style; the selected text sits above it in the help style, at most
SELECTED_LINES lines (the history holds it whole); a message says each dead
end in words. A private part is marked bold and underlined, never by color
alone, and named in the message (H5).

It takes the keyboard once told, so Esc reaches it: Esc and Cancel close it
and give the keyboard back to the program the lookup came from; a click
elsewhere closes it too. Until then a click on it does not take the keyboard
either, so the program keeps it, and with it its selection.

Where a program cannot share its selection, it offers to read it by copying,
this once or always, saying what copying does as Windows' settings make it
true. The offer is answered by a click and never holds the keyboard: in
WeChat a copy after a yes that took it copied nothing, while Yes, which
never moves it, worked (Josh, 2026-12-19). The popup stays open while the
program copies. What a copy left behind
is a warning, told at a glance from the selected text and the translation
(G2; Josh, 2026-12-19) without a fourth hue (C3): the settings' warnings' own
bold lead, in a box of the controls' surface, a section's gap below the rest
(H2). A pushed-out history entry is told with Don't tell me again.
"""

from ctypes import wintypes
from dataclasses import replace
from html import escape
from typing import Callable

from PySide6.QtCore import QEvent, QPoint, Qt, Signal
from PySide6.QtGui import QFont, QGuiApplication, QTextLayout
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from realtime_subtitles.app.lookups import (ASK_COPY, CANCEL, COPY_ALWAYS, COPY_NO, COPY_YES, COPYING, HIDE, LIMIT, NO_TRANSLATOR,
                                            NOT_TRANSLATED, NOTHING_SELECTED, PAUSED, PRIVATE, READING, SEND,
                                            TOO_LONG, TRANSLATE_ANYWAY, TRANSLATED, TRANSLATING, UNREADABLE,
                                            CopyNotes, LookupState)
from realtime_subtitles.infra.wording import t
from realtime_subtitles.lookup.clipboard_history import FAILED, REFUSED
from realtime_subtitles.lookup.privacy import CARD, ID, KEY, PASSWORD
from realtime_subtitles.ui import foreground, theme, tokens
from realtime_subtitles.ui.settings_parts import HAIRLINE, HelpText, WarningText, measure, settings_font, style_sheet
from realtime_subtitles.ui.tray import APP_NAME

# A click on a window that is not in front asks it whether to take the keyboard (WinUser.h, Windows SDK 10.0.26100.0)
WM_MOUSEACTIVATE, MA_NOACTIVATE = 0x0021, 3


def on_windows() -> bool:
    """Whether the popup is a Windows window: tests run offscreen, where its id is not one."""
    return QGuiApplication.platformName() == "windows"

SELECTED_LINES = 6  # the PRD's open point 2
WAITING = "..."
CUT = "…"


def kind_name(kind: str) -> str:
    """A private part's kind in words, for the privacy question."""
    return {KEY: t("a key"), CARD: t("a card number"), ID: t("an ID number"), PASSWORD: t("a password")}[kind]


def first_lines(text: str, font: QFont, width: int, count: int = SELECTED_LINES) -> str:
    """text as wrapped at width, cut after its first count lines, ending in "…" when anything was cut."""
    lines, start = 0, 0
    for paragraph in text.split("\n"):
        layout = QTextLayout(paragraph, font)
        layout.beginLayout()
        while (line := layout.createLine()).isValid():
            line.setLineWidth(width)
            if lines == count:
                layout.endLayout()
                return text[:start + line.textStart()].rstrip() + CUT
            lines += 1
        layout.endLayout()
        start += len(paragraph) + 1
    return text


def popup_place(pointer: tuple[int, int], size: tuple[int, int], area: tuple[int, int, int, int],
                gap: int) -> tuple[int, int]:
    """The top left corner: below and right of the pointer, or above or left where there is no room; never
    outside area (x, y, width, height)."""
    (px, py), (width, height), (left, top, area_width, area_height) = pointer, size, area
    right, bottom = left + area_width, top + area_height
    x = px + gap if px + gap + width <= right else px - gap - width
    y = py + gap if py + gap + height <= bottom else py - gap - height
    return max(left, min(x, right - width)), max(top, min(y, bottom - height))


class LookupPopup(QFrame):
    """The popup by the mouse pointer: a lookup's text, its translation, and the choices its state offers."""

    chosen = Signal(int, str)  # (the lookup's number, the user's choice)
    switch_asked = Signal()  # paused: the user asked for the switch window (B2)
    quiet_asked = Signal()  # Don't tell me again: a pushed-out history entry is no longer told

    def __init__(self, copy: Callable[[str], None] | None = None, give_back: Callable[[], None] | None = None):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setObjectName("lookupPopup")
        self.setWindowTitle(t("Selection translation - {app}", app=APP_NAME))
        colors, space = theme.settings_colors(), theme.layout()
        self.setStyleSheet(style_sheet() + f" #lookupPopup {{ border: {HAIRLINE}px solid {colors['surface_control']}; }}")
        self._copy = copy or (lambda text: QGuiApplication.clipboard().setText(text))
        self._give_back = give_back or (lambda: None)
        self._number, self._translated, self._pointer, self._was_active = 0, "", None, False
        self._holds_keyboard = False  # given it by take_keyboard: until then a click on the popup does not take it
        self._state: LookupState | None = None
        column = QVBoxLayout(self)
        column.setContentsMargins(*[space["space_settings_padding"]] * 4)
        column.setSpacing(space["space_settings_row"])
        self.selected = self._label(settings_font("help"), colors["text_help"])
        self.selected.setTextFormat(Qt.TextFormat.RichText)
        self.translation = self._label(settings_font("body"))
        self.translation.setTextFormat(Qt.TextFormat.PlainText)
        self.translation.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.message = HelpText()
        self.notes = WarningText()  # what a copy left behind
        self._notes_box = self._warning_box(self.notes, colors, space)
        for widget in (self.selected, self.translation, self.message, self._notes_box):
            column.addWidget(widget)
        column.addSpacing(space["space_settings_section"] - space["space_settings_row"])  # H2: the actions apart
        row = QHBoxLayout()
        row.setSpacing(space["space_settings_row"])
        self._buttons = {}
        for name, label in (("copy", t("Copy")), (HIDE, t("Hide them and send the rest")), (SEND, t("Send anyway")),
                            (TRANSLATE_ANYWAY, t("Translate anyway")), (COPY_YES, t("Read it by copying")),
                            (COPY_ALWAYS, t("Always read it by copying")), (COPY_NO, t("Don't copy")),
                            (CANCEL, t("Cancel")),
                            ("switch", t("Switch translator...")), ("quiet", t("Don't tell me again"))):
            button = QPushButton(label)
            button.setFont(settings_font("body"))
            row.addWidget(button)
            self._buttons[name] = button
        row.addStretch(1)
        column.addLayout(row)
        self._buttons["copy"].clicked.connect(lambda: self._copy(self._translated))
        for choice in (HIDE, SEND, TRANSLATE_ANYWAY, COPY_YES, COPY_ALWAYS, COPY_NO):
            self._buttons[choice].clicked.connect(lambda checked=False, choice=choice: self.chosen.emit(self._number,
                                                                                                         choice))
        self._buttons[CANCEL].clicked.connect(self._dismiss)
        self._buttons["switch"].clicked.connect(self._switch)
        self._buttons["quiet"].clicked.connect(self._quiet)

    @staticmethod
    def _warning_box(label: QLabel, colors: dict, space: dict) -> QWidget:
        """label in a box of the controls' surface, as wide as the text above it, a section's gap below it."""
        inset = space["space_popup_notice"]
        label.setFixedWidth(measure() - 2 * inset)
        box = QFrame()
        box.setObjectName("copyNotes")
        box.setStyleSheet(f"#copyNotes {{ background: {colors['surface_control']};"
                          f" border-radius: {tokens.RADII['radius_small']}px; }}"
                          " #copyNotes QLabel { background: transparent; }")
        inner = QVBoxLayout(box)
        inner.setContentsMargins(*[inset] * 4)
        inner.addWidget(label)
        gapped = QWidget()
        outer = QVBoxLayout(gapped)
        outer.setContentsMargins(0, space["space_settings_section"] - space["space_settings_row"], 0, 0)
        outer.addWidget(box)
        return gapped

    @staticmethod
    def _label(font: QFont, color: str = "") -> QLabel:
        label = QLabel()
        label.setFont(font)
        label.setWordWrap(True)
        label.setFixedWidth(measure())
        if color:
            label.setStyleSheet(f"color: {color};")
        return label

    def buttons(self) -> list[QPushButton]:
        """In the order they sit."""
        return list(self._buttons.values())

    def show_state(self, state: LookupState) -> None:
        """Show one step of the newest lookup: its text, its translation or "...", its message and its buttons."""
        self._state, self._number, self._translated = state, state.number, state.translation
        self.selected.setText(self._selected_html(state))
        self.selected.setHidden(not state.text)
        waiting = state.kind in (READING, COPYING, TRANSLATING)
        self.translation.setText(WAITING if waiting else state.translation)
        self.translation.setHidden(not (waiting or state.kind == TRANSLATED))
        main = self._message(state)
        self.message.say_lines(([main] if main else []) + self._offer(state))
        notes = self._notes(state.copy)
        self.notes.say(notes)
        self._notes_box.setHidden(not notes)
        shown = {TRANSLATED: ["copy"], PRIVATE: [HIDE, SEND, CANCEL], TOO_LONG: [TRANSLATE_ANYWAY, CANCEL],
                 PAUSED: ["switch"], ASK_COPY: [COPY_YES, COPY_ALWAYS, COPY_NO]}.get(state.kind, [])
        if state.copy and state.copy.pushed_out:
            shown = shown + ["quiet"]
        for name, button in self._buttons.items():
            button.setHidden(name not in shown)
        self.adjustSize()
        if self.isVisible() and self._pointer is not None:
            self._place()

    def _selected_html(self, state: LookupState) -> str:
        text = first_lines(state.text, self.selected.font(), measure())
        pieces, at = [], 0
        for part in state.private:
            if part.start >= len(text):
                break
            end = min(part.end, len(text))
            pieces += [escape(text[at:part.start]), f"<b><u>{escape(text[part.start:end])}</u></b>"]
            at = end
        pieces.append(escape(text[at:]))
        return "".join(pieces).replace("\n", "<br>")

    @staticmethod
    def _message(state: LookupState) -> str:
        if state.kind == NOTHING_SELECTED:
            return t("No selected text was found.")  # true too where a program hides its selection, as VS Code does
        if state.kind == UNREADABLE:
            return t("Could not read the selected text.")
        if state.kind == PRIVATE:
            kinds = dict.fromkeys(kind_name(part.kind) for part in state.private)
            return t("This text may hold private data: {kinds}. Nothing has been sent.",
                     kinds=t(", ", context="list").join(kinds))
        if state.kind == TOO_LONG:
            count = t("This text has {count:,} characters, more than the {limit:,} sent without asking.",
                      count=len(state.text), limit=LIMIT)
            if not state.paid:
                return count
            cost = t("Estimated cost: about ${cost:.4f}.", cost=state.cost) if state.cost is not None \
                else t("Cost: no price is known for this model.")
            return f"{count} {cost}"
        if state.kind == PAUSED:
            return t("Translation is paused: the free limit is reached for this month.")
        if state.kind == NO_TRANSLATOR:
            return state.message
        if state.kind == NOT_TRANSLATED:
            return t("Could not translate it. Try again in a moment.")
        if state.kind == TRANSLATED and state.lost:
            return t("Not placed in the translation: {parts}", parts=t(", ", context="list").join(state.lost))
        return ""

    @staticmethod
    def _offer(state: LookupState) -> list[str]:
        """The copy offer: what copying does, as Windows' clipboard settings make it true."""
        if state.kind != ASK_COPY:
            return []
        lines = [t("This program does not share its selected text. Read it by copying?"),
                 t("The text will be on the clipboard for a moment, where programs that watch the clipboard can "
                   "see it. Then your clipboard is put back.")]
        if state.history_on:  # 25: Windows' limit (Microsoft's "Using the clipboard", read 2026-12-19)
            lines.append(t("The copy is then removed from clipboard history. When the history is full (25 "
                           "entries), a copy may push out its oldest unpinned entry: pin entries in Win+V to "
                           "keep them."))
            if state.cloud_sync_on:
                lines.append(t("Clipboard history syncs to your other devices, so the copy may reach them "
                               "before it is removed."))
        return lines + [t("You can change this later in Settings.")]

    @staticmethod
    def _notes(notes: CopyNotes | None) -> list[str]:
        """What reading by copying left behind."""
        if notes is None:
            return []
        lines = [t("Your oldest unpinned clipboard history entry was pushed out.")] if notes.pushed_out else []
        if notes.history in (REFUSED, FAILED):  # not found: Windows kept no copy (Josh's Telegram try, 2026-12-19)
            lines.append(t("The copy stayed in clipboard history; you can delete it in Win+V."))
        if not notes.put_back:
            lines.append(t("Your clipboard could not be put back."))
        return lines

    def open_at(self, pointer: QPoint) -> None:
        """Shown by the pointer, inside its screen's work area, without the keyboard: the selection is still being
        read from the program that has it, and a popup holding the keyboard would be read in its place."""
        self._pointer, self._was_active, self._holds_keyboard = pointer, False, False
        self._keep_out_of_front(True)
        self.adjustSize()
        self._place()
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.show()

    def take_keyboard(self) -> None:
        """Once the selection is read: the keyboard comes to the popup, for Esc, and a click elsewhere closes it."""
        self._holds_keyboard = True
        self._keep_out_of_front(False)
        self.raise_()
        self.activateWindow()

    def _place(self) -> None:
        screen = QGuiApplication.screenAt(self._pointer) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        self.move(*popup_place((self._pointer.x(), self._pointer.y()), (self.width(), self.height()),
                               (area.x(), area.y(), area.width(), area.height()), theme.layout()["space_popup_pointer"]))

    def keyPressEvent(self, event) -> None:
        """Esc closes the popup, as Cancel does."""
        if event.key() == Qt.Key.Key_Escape:
            self._dismiss()
        else:
            super().keyPressEvent(event)

    def changeEvent(self, event) -> None:
        """A click elsewhere takes the keyboard away: the popup closes."""
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isVisible():
            if self.isActiveWindow():
                self._was_active = True
            elif self._was_active:
                self.close()

    def _dismiss(self) -> None:
        self.chosen.emit(self._number, CANCEL)
        self.close()
        self._give_back()

    def _keep_out_of_front(self, on: bool) -> None:
        """Until the popup is given the keyboard, a click on it leaves the program in front: refusing the keyboard
        alone (below) still took the front from WeChat, and no window had it as the copy began (Josh's try,
        watched, 2026-12-19)."""
        if on_windows():
            foreground.keep_out_of_front(int(self.winId()), on)

    def nativeEvent(self, event_type, message):
        """Until the popup is given the keyboard, a click on it does not take it."""
        if not self._holds_keyboard and bytes(event_type) == b"windows_generic_MSG":
            if wintypes.MSG.from_address(int(message)).message == WM_MOUSEACTIVATE:
                return True, MA_NOACTIVATE
        return super().nativeEvent(event_type, message)

    def withdraw(self) -> None:
        """The copy offer, left by Esc, a click elsewhere or another program in front: it closes and its lookup is
        cancelled; the keyboard stays where the user put it."""
        self.chosen.emit(self._number, CANCEL)
        self.close()

    def covers(self, point: QPoint) -> bool:
        """Whether this point of the screen is on the open popup."""
        return self.isVisible() and self.frameGeometry().contains(point)

    def _quiet(self) -> None:
        self.quiet_asked.emit()
        if self._state is not None and self._state.copy is not None:
            self.show_state(replace(self._state, copy=replace(self._state.copy, pushed_out=False)))

    def _switch(self) -> None:
        self.close()
        self.switch_asked.emit()
