"""The transcript file: plain text and SRT (TF1-TF4, SF3).

Each writer gets lines already in spoken order (output/ordering.py, TF5) and
writes one entry or cue per final, flushed at once, so a process killed
mid-session leaves every written entry intact. Files are UTF-8 without BOM,
with plain line ends, and are only ever created: an existing file is never
overwritten (SF3, the user's files). A line break inside a text becomes a
space, so a translator's reply can never split an entry or end a cue early.
"""

import re
import time
from datetime import datetime, timedelta
from pathlib import Path

from realtime_subtitles.infra.log import log_event
from realtime_subtitles.infra.wording import t
from realtime_subtitles.output.save_folder import SAVING_MOVED, SAVING_STOPPED, SavingNotice, session_name
from realtime_subtitles.pipeline.coordinator import TRANSLATED, Line
from realtime_subtitles.recognition.engine import MICROPHONE, PC_AUDIO, SHORT_LABELS

NOT_TRANSLATED_MARK = "(not translated)"
MIN_CUE_SECONDS = 1.0  # TF4: a short phrase stays readable
PLAIN_MARKS = {source: f"[{label}]" for source, label in SHORT_LABELS.items()}
PLAIN_MARK_WIDTH = max(len(mark) for mark in PLAIN_MARKS.values()) + 1

_BREAKS = re.compile(r"\s*[\r\n]+\s*")


def _one_line(text: str) -> str:
    return _BREAKS.sub(" ", text).strip()


def _translation(line: Line) -> str:
    return _one_line(line.translation) if line.status == TRANSLATED else NOT_TRANSLATED_MARK


def _create(path: Path):
    return open(path, "x", encoding="utf-8", newline="\n")


class PlainTextTranscript:
    """TF3: clock time, source mark, the original line, the translation beneath it."""

    def __init__(self, path: Path, wall_start: datetime):
        self._file = _create(path)
        self._wall_start = wall_start  # the clock time at the session's second zero

    def write(self, line: Line) -> None:
        clock = (self._wall_start + timedelta(seconds=line.final.start)).strftime("%H:%M:%S")
        mark = PLAIN_MARKS.get(line.final.source, PLAIN_MARKS[PC_AUDIO]).ljust(PLAIN_MARK_WIDTH)
        head = f"[{clock}] {mark}"
        self._file.write(f"{head}{_one_line(line.final.text)}\n{' ' * len(head)}{_translation(line)}\n")
        self._file.flush()

    def close(self) -> None:
        self._file.close()


def _srt_time(seconds: float) -> str:
    milliseconds = max(0, round(seconds * 1000))
    hours, rest = divmod(milliseconds, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    return f"{hours:02d}:{minutes:02d}:{rest // 1000:02d},{rest % 1000:03d}"


class SrtTranscript:
    """TF4: one numbered cue per final, timed from the file's start."""

    def __init__(self, path: Path, offset: float = 0.0):
        self._file = _create(path)
        self._offset = offset  # the session second this file's times count from (SF3)
        self._count = 0

    def write(self, line: Line) -> None:
        self._count += 1
        start = max(0.0, line.final.start - self._offset)
        end = max(line.final.end - self._offset, start + MIN_CUE_SECONDS)
        original = _one_line(line.final.text)
        if line.final.source == MICROPHONE:
            original = f"{PLAIN_MARKS[MICROPHONE]} {original}"
        self._file.write(f"{self._count}\n{_srt_time(start)} --> {_srt_time(end)}\n{original}\n{_translation(line)}\n\n")
        self._file.flush()

    def close(self) -> None:
        self._file.close()



def _close_quietly(writers) -> None:
    for writer in writers:
        try:
            writer.close()
        except OSError:  # a lost drive may fail even to close
            pass


class TranscriptFiles:
    """The session's "transcript" sink: its plain-text and SRT files (TF1-TF2, SF1, SF3).

    The files open in the chosen folder. A folder that is missing or cannot
    be written sends the session to the default folder (created if need be)
    with a notice; a missing folder is never created, since it may be a drive
    that is not plugged in. A folder lost mid-session moves saving to the
    default folder, in new files named by the time of the move whose times
    count from the move; the part already flushed stays where it was. When
    no folder can be written, saving stops with a notice and the session
    goes on. Only the coordinator's thread calls write() and close().
    """

    def __init__(self, chosen: Path, default: Path, wall_start: datetime, plain_text: bool = True, srt: bool = False,
                 notify=lambda notice: None, now=datetime.now, clock=time.monotonic, name=session_name):
        self._default, self._wall_start, self._name = default, wall_start, name
        self._plain_text, self._srt = plain_text, srt
        self._notify, self._now, self._clock = notify, now, clock
        self._started = clock()  # the session clock's zero, within a few milliseconds
        self.folder: Path | None = None
        self._writers: list = []
        if self._open([chosen, default], wall_start, 0.0) and self.folder != chosen:
            self._tell(SAVING_MOVED, t("The save folder {chosen} is not available. This session's transcript is saved "
                                       "in {folder}.", chosen=chosen, folder=self.folder))

    def write(self, line: Line) -> None:
        if not self._writers:
            return
        try:
            for writer in self._writers:
                writer.write(line)
            return
        except OSError as error:
            lost, error_name = self.folder, type(error).__name__
        _close_quietly(self._writers)
        self._writers, self.folder = [], None
        log_event("saving_moved", "transcript", error=error_name)
        moved_at = self._now()
        if self._open([self._default], moved_at, self._clock() - self._started):
            self._tell(SAVING_MOVED, t("The save folder {lost} was lost. The transcript goes on in {folder}, in new "
                                       "files from {moved_at:%H:%M}.", lost=lost, folder=self.folder, moved_at=moved_at))
            self.write(line)

    def close(self) -> None:
        _close_quietly(self._writers)
        self._writers = []

    def _open(self, folders: list[Path], at: datetime, offset: float) -> bool:
        for folder in dict.fromkeys(folders):  # each once, in order
            if (writers := self._open_in(folder, at, offset)) is not None:
                self._writers, self.folder = writers, folder
                return True
        log_event("saving_stopped", "transcript")
        self._tell(SAVING_STOPPED, t("The transcript can't be saved: no save folder can be written. Subtitles continue."))
        return False

    def _open_in(self, folder: Path, at: datetime, offset: float) -> list | None:
        writers = []
        try:
            if folder == self._default:
                folder.mkdir(parents=True, exist_ok=True)
            if not folder.is_dir():
                return None
            name = self._name(folder, at)  # shared with the audio file, so one session's files share one name
            if self._plain_text:
                writers.append(PlainTextTranscript(folder / f"{name}.txt", self._wall_start))
            if self._srt:
                writers.append(SrtTranscript(folder / f"{name}.srt", offset))
        except OSError:
            _close_quietly(writers)
            return None
        return writers

    def _tell(self, kind: str, message: str) -> None:
        self._notify(SavingNotice(kind, message))
