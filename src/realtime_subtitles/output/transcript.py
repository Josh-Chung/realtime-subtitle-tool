"""The transcript file: plain text and SRT (TF2-TF4).

Each writer gets lines already in spoken order (output/ordering.py, TF5) and
writes one entry or cue per final, flushed at once, so a process killed
mid-session leaves every written entry intact. Files are UTF-8 without BOM,
with plain line ends, and are only ever created: an existing file is never
overwritten (SF3, the user's files). A line break inside a text becomes a
space, so a translator's reply can never split an entry or end a cue early.
"""

import re
from datetime import datetime, timedelta
from pathlib import Path

from realtime_subtitles.pipeline.coordinator import TRANSLATED, Line
from realtime_subtitles.recognition.engine import MICROPHONE

NOT_TRANSLATED_MARK = "(not translated)"
MIN_CUE_SECONDS = 1.0  # TF4: a short phrase stays readable
PLAIN_MARKS = {MICROPHONE: "[Mic]"}  # every other source is the PC
PLAIN_MARK_WIDTH = len("[Mic] ")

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
        mark = PLAIN_MARKS.get(line.final.source, "[PC]").ljust(PLAIN_MARK_WIDTH)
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
            original = f"[Mic] {original}"
        self._file.write(f"{self._count}\n{_srt_time(start)} --> {_srt_time(end)}\n{original}\n{_translation(line)}\n\n")
        self._file.flush()

    def close(self) -> None:
        self._file.close()
