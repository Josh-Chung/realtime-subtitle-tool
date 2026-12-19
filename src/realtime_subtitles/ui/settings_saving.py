"""The settings window's Saving page: the transcript, the audio file, the lookups file (#7) and the save folder
(TF1-TF4, AF1-AF2, SF1-SF2).

Both kinds of saving are off by default. A session reads the switches and
the folder at Start (SE2), so a switch turned on -- or a folder changed --
during a session says it applies from the next session; a switch turned
off acts at once and says nothing. A file closed mid-session is not opened
again, so a switch turned back on also waits for the next session. Save lookups belongs to no session: the
next lookup reads it, so it never waits.
"""

from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QCheckBox, QFileDialog, QLabel, QPushButton

from realtime_subtitles.infra.settings import load_defaults
from realtime_subtitles.infra.wording import t
from realtime_subtitles.output.save_folder import in_onedrive, resolve
from realtime_subtitles.ui.settings_parts import HelpText, Page, WarningText, measure, settings_font

FILES = {"transcript": "transcript", "audio_file": "audio"}  # the setting's section -> the file it opens


def _ask_folder(current: str) -> str | None:
    folder = QFileDialog.getExistingDirectory(None, t("Choose the save folder"), current)
    return folder or None


class SavingPage(Page):
    @property
    def title(self) -> str:
        return t("Saving")

    def __init__(self, settings: dict, pick_folder: Callable[[str], str | None] | None = None):
        super().__init__()
        self._values = {section: dict(settings[section]) for section in ("transcript", "audio_file", "lookups", "save_folder")}
        self._pick_folder = pick_folder or _ask_folder
        self._running = False
        self._open_files: set[str] = set()  # the sections whose file the running session is writing
        self._started_folder = ""

        self.group(t("Transcript"))
        self.transcript_box = QCheckBox(t("Save a transcript of each session"))
        self.full_row(self.transcript_box)
        self.transcript_note = HelpText()
        self.full_row(self.transcript_note)
        self.plain_text_box, self.srt_box = QCheckBox(t("Plain text (.txt)")), QCheckBox(t("Subtitles (.srt)"))
        self.row(t("Formats"), self.plain_text_box, self.srt_box)
        self.srt_note = HelpText(t("SRT times line up exactly with this session's audio file. With any other recording "
                                   "they line up only if it started with the session; otherwise shift them in your player."))
        self.full_row(self.srt_note)

        self.group(t("Audio"))
        self.audio_box = QCheckBox(t("Save the session's audio as MP3, both sources mixed"))
        self.full_row(self.audio_box)
        self.audio_note = HelpText()
        self.full_row(self.audio_note)
        self.consent_note = HelpText(t("Recording other people can need their consent where you live."))
        self.headphones_note = HelpText(t("With speakers, the microphone hears the PC audio too, so the file holds it "
                                          "twice, slightly delayed; headphones avoid that."))
        self.full_row(self.consent_note)
        self.full_row(self.headphones_note)

        self.group(t("Lookups"))
        self.lookups_box = QCheckBox(t("Save each lookup's text and its translation"))
        self.full_row(self.lookups_box)
        self.lookups_note = HelpText(t("Added to one file a day in the save folder, from the next lookup. A private "
                                       "part you hid from the translator stays hidden in the file."))
        self.full_row(self.lookups_note)

        self.group(t("Folder"))
        self.folder_path = QLabel()  # one line: a long path is shortened in the middle, whole in its tooltip
        self.row(t("Save folder"), self.folder_path)
        self.browse_button, self.default_button = QPushButton(t("Browse...")), QPushButton(t("Default folder"))
        self.row("", self.browse_button, self.default_button)
        self.folder_note = HelpText()
        self.full_row(self.folder_note)
        self.onedrive_warning = WarningText()
        self.full_row(self.onedrive_warning)

        self._show()
        self.transcript_box.toggled.connect(lambda on: self._set("transcript", "enabled", on))
        self.plain_text_box.toggled.connect(lambda on: self._set("transcript", "plain_text", on))
        self.srt_box.toggled.connect(lambda on: self._set("transcript", "srt", on))
        self.audio_box.toggled.connect(lambda on: self._set("audio_file", "enabled", on))
        self.lookups_box.toggled.connect(lambda on: self._set("lookups", "save", on))
        self.browse_button.clicked.connect(self._browse)
        self.default_button.clicked.connect(lambda: self._set("save_folder", "path", load_defaults()["save_folder"]["path"]))

    def _browse(self) -> None:
        folder = self._pick_folder(str(resolve(self._values["save_folder"]["path"])))
        if folder is not None:
            self._set("save_folder", "path", folder)

    def _set(self, section: str, key: str, value) -> None:
        self._take(section, key, value)
        self.changed.emit(section, key, value)

    def _take(self, section: str, key: str, value) -> None:
        self._values[section][key] = value
        if key == "enabled" and not value:
            self._open_files.discard(section)  # closed at once; not opened again this session
        self._show()

    def reflect(self, section: str, key: str, value) -> None:
        if section in self._values:
            self._take(section, key, value)

    def set_running(self, running: bool) -> None:
        self._running = running
        self._open_files = {section for section in FILES if running and self._values[section]["enabled"]}
        self._started_folder = self._values["save_folder"]["path"]
        self._show()

    def _show(self) -> None:
        """Every control shows the settings as they are now, without saying anything back."""
        transcript, audio = self._values["transcript"], self._values["audio_file"]
        boxes = ((self.transcript_box, transcript["enabled"]), (self.plain_text_box, transcript["plain_text"]),
                 (self.srt_box, transcript["srt"]), (self.audio_box, audio["enabled"]),
                 (self.lookups_box, self._values["lookups"]["save"]))
        for box, on in boxes:
            box.blockSignals(True)
            box.setChecked(bool(on))
            box.blockSignals(False)
        self.plain_text_box.setEnabled(bool(transcript["enabled"]))
        self.srt_box.setEnabled(bool(transcript["enabled"]))
        waits = t("This applies from the next session, so each session's files share one clock.")
        for section, note in (("transcript", self.transcript_note), ("audio_file", self.audio_note)):
            note.say(waits if self._running and self._values[section]["enabled"] and section not in self._open_files
                     else "")
        folder = self._values["save_folder"]["path"]
        whole = str(resolve(folder))
        shown = QFontMetrics(settings_font("body")).elidedText(whole, Qt.TextElideMode.ElideMiddle, measure() // 2)
        self.folder_path.setText(whole if shown == whole else shown)
        self.folder_path.setToolTip(whole)
        self.folder_note.say(waits if self._running and folder != self._started_folder else "")
        self.onedrive_warning.say([t("This folder is inside OneDrive, which uploads what is saved there. Choose a local "
                                     "folder to keep transcripts, audio and lookups on this PC.")]
                                  if in_onedrive(Path(resolve(folder))) else [])
