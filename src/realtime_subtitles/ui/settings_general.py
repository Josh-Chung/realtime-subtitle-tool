"""The settings window's General page: the two global hotkeys (DI4) and starting a session at launch (SE1).

A hotkey is recorded by pressing it. The controller tries it at once: taken,
it is saved; refused, the old combination is taken back, and the reason
shows beside the field, which goes back to the combination that works.
"""

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QCheckBox, QKeySequenceEdit

from realtime_subtitles.infra.wording import t
from realtime_subtitles.ui.hotkeys import from_qt, to_qt
from realtime_subtitles.ui.settings_parts import HelpText, Page, WarningText


class GeneralPage(Page):
    @property
    def title(self) -> str:
        return t("General")

    def __init__(self, settings: dict):
        super().__init__()
        self._hotkeys = dict(settings["hotkeys"])
        self._session = dict(settings["session"])
        self.hotkey_edits: dict[str, QKeySequenceEdit] = {}
        self.hotkey_warnings: dict[str, WarningText] = {}

        self.group(t("Hotkeys"))
        hotkeys = {"start_stop_session": t("Start or stop a session"), "show_hide_window": t("Show or hide the window"),
                   "toggle_microphone": t("Turn the microphone on or off")}
        for name, label in hotkeys.items():
            edit = QKeySequenceEdit()
            edit.setMaximumSequenceLength(1)
            self.hotkey_edits[name] = edit
            self.row(label, edit)
            self.hotkey_warnings[name] = WarningText()
            self.full_row(self.hotkey_warnings[name])
        self.full_row(HelpText(t("Click a field and press the keys: Ctrl, Alt or Win with a letter, a digit or F1 to F24.")))

        self.group(t("Start-up"))
        self.start_at_launch_box = QCheckBox(t("Start a session when the app opens"))
        self.full_row(self.start_at_launch_box)
        self.full_row(HelpText(t("Otherwise the app opens stopped, holding no microphone or speakers, until you press Start.")))

        self._show()
        for name, edit in self.hotkey_edits.items():
            edit.keySequenceChanged.connect(lambda sequence, name=name: self._recorded(name, sequence))
            edit.editingFinished.connect(self._show)  # an emptied field shows the working combination again
        self.start_at_launch_box.toggled.connect(self._start_at_launch)

    def _recorded(self, name: str, sequence: QKeySequence) -> None:
        if sequence.isEmpty():
            return
        text = from_qt(sequence.toString(QKeySequence.SequenceFormat.PortableText))
        if text != self._hotkeys[name]:
            self.changed.emit("hotkeys", name, text)

    def _start_at_launch(self, on: bool) -> None:
        self._session["start_at_launch"] = on
        self.changed.emit("session", "start_at_launch", on)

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
        else:
            return
        self._show()

    def _show(self) -> None:
        """Every field shows the combination that works now, without saying anything back."""
        for name, edit in self.hotkey_edits.items():
            edit.blockSignals(True)
            edit.setKeySequence(QKeySequence(to_qt(self._hotkeys[name])))
            edit.blockSignals(False)
        self.start_at_launch_box.blockSignals(True)
        self.start_at_launch_box.setChecked(bool(self._session["start_at_launch"]))
        self.start_at_launch_box.blockSignals(False)
