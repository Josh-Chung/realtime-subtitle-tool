"""Spoken order for saved lines (TF5).

The transcript file lists finals by start time across both sources. A line
is handed to the files once its translation has arrived or failed, and only
when nothing spoken before it can still turn up: no earlier line still
waiting for its translation, and no sentence still open on either source that
started earlier (its final will come later, with the earlier start).

An open sentence is known from its partials. A source's newest partial gives
its open sentence's start, so a sentence whose final never came -- left empty
by the cleanup -- stops holding lines back as soon as that source speaks
again. At Stop every line left is handed out, whatever is still open.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # the coordinator imports this module
    from realtime_subtitles.pipeline.coordinator import Line


class SpokenOrder:
    """Used from the coordinator's thread only."""

    def __init__(self):
        self._waiting: dict[int, Line] = {}  # by line number
        self._finished: set[int] = set()
        self._open: dict[str, float] = {}  # source -> start of its open sentence

    def add(self, line: Line) -> None:
        """A new line: it holds back every line spoken after it until it is finished."""
        self._waiting[line.number] = line

    def finish(self, line: Line) -> None:
        """The line's translation arrived or failed: line is its finished version."""
        self._waiting[line.number] = line
        self._finished.add(line.number)

    def sentence_open(self, source: str, start: float) -> None:
        """A partial: the source's open sentence started at start."""
        self._open[source] = start

    def sentence_closed(self, source: str) -> None:
        """The source's open sentence ended: a final, or a final nobody saves."""
        self._open.pop(source, None)

    def take_ready(self) -> list[Line]:
        """The lines that can be written now, in spoken order; each is handed out once."""
        earliest_open = min(self._open.values(), default=float("inf"))
        ready = []
        for line in self._in_spoken_order():
            if line.number not in self._finished or line.final.start > earliest_open:
                break
            ready.append(self._waiting.pop(line.number))
            self._finished.discard(line.number)
        return ready

    def take_all(self) -> list[Line]:
        """Stop: every line left, in spoken order."""
        lines = self._in_spoken_order()
        self._waiting.clear()
        self._finished.clear()
        return lines

    def _in_spoken_order(self) -> list[Line]:
        return sorted(self._waiting.values(), key=lambda line: (line.final.start, line.number))
