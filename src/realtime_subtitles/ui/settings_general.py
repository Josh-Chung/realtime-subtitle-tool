"""The settings window's General page: the interface language (issue #5), the global hotkeys (DI4), reading a
selection by copying (issue #7) and starting a session at launch (SE1).

A language is saved at once and shows from the next start: while the chosen
one differs from the language shown now, the page says so beside Restart
now. Each language is named in its own script, so every reader finds theirs.

A hotkey is recorded by pressing it. The controller tries it at once: taken,
it is saved; refused, the old combination is taken back, and the reason
shows beside the field, which goes back to the combination that works.
"""

from PySide6.QtCore import Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QCheckBox, QComboBox, QKeySequenceEdit, QPushButton

from realtime_subtitles.infra import display_language, wording
from realtime_subtitles.infra.wording import t
from realtime_subtitles.ui.hotkeys import from_qt, to_qt
from realtime_subtitles.ui.settings_parts import HelpText, Page, WarningText


OWN_NAMES = {wording.ENGLISH: "English", wording.SIMPLIFIED: "简体中文", wording.TRADITIONAL: "繁體中文"}


class GeneralPage(Page):
    restart_asked = Signal()  # Restart now: the app quits, then opens again in the chosen language

    @property
    def title(self) -> str:
        return t("General")

    def __init__(self, settings: dict):
        super().__init__()
        self._language = settings["interface"]["language"]
        self._hotkeys = dict(settings["hotkeys"])
        self._session = dict(settings["session"])
        self._lookups = dict(settings["lookups"])
        self.hotkey_edits: dict[str, QKeySequenceEdit] = {}
        self.hotkey_warnings: dict[str, WarningText] = {}

        self.group(t("Language"))
        self.language_box = QComboBox()
        self.language_box.addItem(t("Follow Windows"), display_language.FOLLOW_WINDOWS)
        for language, name in OWN_NAMES.items():
            self.language_box.addItem(name, language)
        self.row(t("Interface language"), self.language_box)
        self.language_note = HelpText()
        self.full_row(self.language_note)
        self.restart_button = QPushButton(t("Restart now"))
        self.restart_row = self._side_by_side([self.restart_button])
        self.full_row(self.restart_row)

        self.group(t("Hotkeys"))
        hotkeys = {"start_stop_session": t("Start or stop a session"), "show_hide_window": t("Show or hide the window"),
                   "toggle_microphone": t("Turn the microphone on or off"), "lookup": t("Look up the selection")}
        for name, label in hotkeys.items():
            edit = QKeySequenceEdit()
            edit.setMaximumSequenceLength(1)
            self.hotkey_edits[name] = edit
            self.row(label, edit)
            self.hotkey_warnings[name] = WarningText()
            self.full_row(self.hotkey_warnings[name])
        self.full_row(HelpText(t("Click a field and press the keys: Ctrl, Alt or Win with a letter, a digit or F1 to F24.")))

        self.group(t("Selection translation"))
        self.copy_box = QComboBox()
        for label, choice in ((t("Ask first"), "ask"), (t("Yes"), "yes"), (t("No"), "no")):
            self.copy_box.addItem(label, choice)
        self.row(t("Read it by copying when a program cannot share its selection"), self.copy_box)
        self.full_row(HelpText(t("The text is on the clipboard for a moment, where programs that watch the clipboard "
                                 "can see it; then your clipboard is put back and the copy removed from clipboard "
                                 "history. Never in a terminal.")))
        self.tell_pushed_out_box = QCheckBox(t("Tell me when a copy pushes out a clipboard history entry"))
        self.full_row(self.tell_pushed_out_box)

        self.group(t("Start-up"))
        self.start_at_launch_box = QCheckBox(t("Start a session when the app opens"))
        self.full_row(self.start_at_launch_box)
        self.full_row(HelpText(t("Otherwise the app opens stopped, holding no microphone or speakers, until you press Start.")))

        self._show()
        self.language_box.currentIndexChanged.connect(self._language_chosen)
        self.restart_button.clicked.connect(self.restart_asked)
        for name, edit in self.hotkey_edits.items():
            edit.keySequenceChanged.connect(lambda sequence, name=name: self._recorded(name, sequence))
            edit.editingFinished.connect(self._show)  # an emptied field shows the working combination again
        self.start_at_launch_box.toggled.connect(self._start_at_launch)
        self.copy_box.currentIndexChanged.connect(
            lambda: self._lookup_setting("copy_to_read", self.copy_box.currentData()))
        self.tell_pushed_out_box.toggled.connect(lambda on: self._lookup_setting("tell_pushed_out", on))

    def _language_chosen(self) -> None:
        self._language = self.language_box.currentData()
        self.changed.emit("interface", "language", self._language)
        self._show()

    def _recorded(self, name: str, sequence: QKeySequence) -> None:
        if sequence.isEmpty():
            return
        text = from_qt(sequence.toString(QKeySequence.SequenceFormat.PortableText))
        if text != self._hotkeys[name]:
            self.changed.emit("hotkeys", name, text)

    def _start_at_launch(self, on: bool) -> None:
        self._session["start_at_launch"] = on
        self.changed.emit("session", "start_at_launch", on)

    def _lookup_setting(self, key: str, value) -> None:
        self._lookups[key] = value
        self.changed.emit("lookups", key, value)

    def show_hotkey_problem(self, name: str, text: str) -> None:
        """Why a combination was refused, beside its field; empty once one is taken."""
        if name in self.hotkey_warnings:
            self.hotkey_warnings[name].say([text] if text else [])
            self._show()

    def reflect(self, section: str, key: str, value) -> None:
        if section == "hotkeys" and key in self._hotkeys:
            self._hotkeys[key] = value
        elif section == "session" and key in self._session:
            self._session[key] = value
        elif section == "lookups" and key in self._lookups:
            self._lookups[key] = value
        elif (section, key) == ("interface", "language"):
            self._language = value
        else:
            return
        self._show()

    def _show(self) -> None:
        """Every field shows its saved value, without saying anything back; the hotkeys, the combination that works."""
        self.language_box.blockSignals(True)
        self.language_box.setCurrentIndex(self.language_box.findData(self._language))
        self.language_box.blockSignals(False)
        chosen = display_language.pick_language(self._language, display_language.windows_display_language())
        waits = chosen != wording.language()
        self.language_note.say(t("The app shows the new language the next time it starts.") if waits else "")
        self.restart_row.setHidden(not waits)
        for name, edit in self.hotkey_edits.items():
            edit.blockSignals(True)
            edit.setKeySequence(QKeySequence(to_qt(self._hotkeys[name])))
            edit.blockSignals(False)
        self.start_at_launch_box.blockSignals(True)
        self.start_at_launch_box.setChecked(bool(self._session["start_at_launch"]))
        self.start_at_launch_box.blockSignals(False)
        self.copy_box.blockSignals(True)
        self.copy_box.setCurrentIndex(self.copy_box.findData(self._lookups["copy_to_read"]))
        self.copy_box.blockSignals(False)
        self.tell_pushed_out_box.blockSignals(True)
        self.tell_pushed_out_box.setChecked(bool(self._lookups["tell_pushed_out"]))
        self.tell_pushed_out_box.blockSignals(False)
