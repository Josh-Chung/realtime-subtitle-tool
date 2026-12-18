"""The first-run window (packaging-and-release.md PK3, RE5): the speech model, downloaded once.

It opens when the app starts without its speech model, and when a Start
finds a file of it missing or wrong. It names the model, its size, where it
comes from and where it goes, and fetches nothing until the user clicks
Download. While it downloads, a bar fills and Cancel stops it; what arrived
is kept, and the next Download continues from there. A dropped connection is
tried again by itself first (app/model_download.py). A file that fails its
SHA-256 check is deleted and named, with Retry. Closing the window stops a
download as Cancel does. The download runs on its own thread; the window
hears its progress through queued signals.
"""

import threading
import time
from functools import partial

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QProgressBar, QPushButton

from realtime_subtitles.app import model_download
from realtime_subtitles.app.model_download import ATTEMPTS, DownloadPlan, megabytes, no_room, plan_download
from realtime_subtitles.infra import pinned
from realtime_subtitles.infra.wording import t
from realtime_subtitles.ui.settings_parts import HelpText, Page, WarningText, style_sheet
from realtime_subtitles.ui.tray import APP_NAME, app_icon

STEPS = 1000  # the bar counts in thousandths, whatever the size


def start_thread(work) -> None:
    threading.Thread(target=work, name="model-download", daemon=True).start()


class ModelDownloadWindow(Page):
    ready = Signal()  # every file downloaded and matching its pin
    _progressed = Signal(int, int)  # from the download thread
    _finished = Signal(object)  # from the download thread: the problems left, or None when stopped

    def __init__(self, planner=plan_download, opener=pinned.open_url, runner=start_thread, pause=time.sleep):
        super().__init__()
        self.setWindowFlag(Qt.WindowType.Window)
        self.setWindowTitle(t("Speech model - {app}", app=APP_NAME))
        self.setWindowIcon(app_icon())
        self.setStyleSheet(style_sheet())
        self._planner, self._opener, self._runner, self._pause = planner, opener, runner, pause
        self._plan: DownloadPlan | None = None
        self._failing: set[str] = set()  # files a Start found wrong, though their size is right
        self._working, self._complete, self._stop = False, False, threading.Event()
        self.group(t("Speech model"))
        self.full_row(HelpText(t("Subtitles are recognized on this PC, so what you hear and say never leaves it. That "
                                 "needs a speech model, downloaded once. Nothing is downloaded until you click "
                                 "Download.")))
        self.model, self.size, self.source, self.folder = QLabel(), QLabel(), QLabel(), QLabel()
        for label in (self.source, self.folder):
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)  # to copy the folder
        self.row(t("Model"), self.model)
        self.row(t("Size"), self.size)
        self.row(t("From"), self.source)
        self.row(t("Saved in"), self.folder)
        self.bar = QProgressBar()
        self.bar.setRange(0, STEPS)
        self.bar.setTextVisible(False)  # the words below say it
        self.full_row(self.bar)
        self.status, self.warning = HelpText(), WarningText()
        self.full_row(self.status)
        self.full_row(self.warning)
        self.action, self.cancel, self.not_now = QPushButton(t("Download")), QPushButton(t("Cancel")), QPushButton(t("Not now"))
        self.row("", self.action, self.cancel, self.not_now)
        self.action.clicked.connect(self._act)
        self.cancel.clicked.connect(self._cancel)
        self.not_now.clicked.connect(self.close)
        self._progressed.connect(self._show_progress)
        self._finished.connect(self._show_result)

    def open(self, failing=()) -> None:
        """Shown with the model as it is now; while it downloads, only brought forward."""
        if not self._working:
            self._failing = set(failing)
            self._replan()
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event) -> None:
        self._stop.set()  # closing stops a download, as Cancel does; what arrived is kept
        super().closeEvent(event)

    def _replan(self) -> None:
        plan = self._plan = self._planner(failing=self._failing)
        self.model.setText(plan.name)
        self.source.setText(plan.source)
        self.folder.setText(str(plan.folder))
        self.bar.setHidden(True)
        self.cancel.setHidden(True)
        self.not_now.setHidden(False)
        self.action.setHidden(False)
        self._complete = not plan.needed
        if self._complete:
            self.size.setText(t("Already downloaded"))
            self._say(t("The speech model is in place: press Start to begin."), [], t("Close"))
        else:
            self.size.setText(megabytes(plan.bytes_left))
            self._say("", [] if plan.room else [no_room(plan)], t("Download") if plan.room else t("Retry"))

    def _say(self, status: str, problems: list[str], action: str) -> None:
        self.status.say(status)
        self.warning.say(problems)
        self.action.setText(action)

    def _act(self) -> None:
        if self._complete:
            self.close()
            return
        self._replan()  # the disk may have room now, or a file may have arrived meanwhile
        if self._plan.needed and self._plan.room:
            self._start(self._plan)

    def _start(self, plan: DownloadPlan) -> None:
        self._working = True
        self._stop.clear()
        self.action.setHidden(True)
        self.not_now.setHidden(True)
        self.cancel.setHidden(False)
        self.cancel.setEnabled(True)
        self.bar.setHidden(False)
        self.bar.setValue(0)
        self.status.say(t("Downloading {size} ...", size=megabytes(plan.bytes_left)))
        self._runner(partial(self._download, plan))

    def _download(self, plan: DownloadPlan) -> None:
        """The download thread: never touches a widget, only emits."""
        try:
            left = model_download.run(plan, self._opener, progress=self._progressed.emit,
                                      cancelled=self._stop.is_set, pause=self._pause)
        except pinned.Cancelled:
            left = None
        except Exception as error:  # never a window left waiting for an end that never comes
            left = [t("The download stopped: {error}", error=error)]
        self._finished.emit(left)

    def _cancel(self) -> None:
        self._stop.set()
        self.cancel.setEnabled(False)

    def _show_progress(self, done: int, total: int) -> None:
        self.bar.setValue(done * STEPS // total if total else STEPS)
        self.status.say(t("{done} of {total}", done=megabytes(done), total=megabytes(total)))

    def _show_result(self, left) -> None:
        self._working = False
        self.cancel.setHidden(True)
        self.not_now.setHidden(False)
        self.action.setHidden(False)
        if left is None:
            self._say(t("Download stopped. What arrived is kept: Download continues from there."), [], t("Download"))
            return
        # a wrong file is fetched again only while a try leaves it unfinished
        self._failing = {name for name in self._failing if any(problem.startswith(f"{name}: ") for problem in left)}
        if left:
            dropped = [problem for problem in left if pinned.DOWNLOAD_FAILED in problem]
            deleted = [problem for problem in left if pinned.DOWNLOAD_FAILED not in problem]
            hints = [hint for hint, found in ((t("What arrived is kept: Retry continues from there."), dropped),
                                               (t("A file that does not match its checksum is deleted: Retry downloads "
                                                  "it again."), deleted)) if found]
            # one plain sentence for the network, its first detail kept for whoever helps
            network = [t("The connection dropped {attempts} times in a row: check that this PC is online, then Retry. "
                         "Details: {detail}", attempts=ATTEMPTS, detail=dropped[0])] if dropped else []
            self._say(" ".join(hints), deleted + network, t("Retry"))
            return
        self._complete = True
        self.bar.setValue(STEPS)
        self.not_now.setHidden(True)
        self._say(t("The speech model is downloaded and checked: press Start to begin."), [], t("Close"))
        self.ready.emit()
