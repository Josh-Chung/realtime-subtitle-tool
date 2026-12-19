"""The lookup history (#7, F5): the last HISTORY_SIZE lookups of this run, newest first.

In memory only (B1): nothing here touches the disk, and the lookups are gone
when the app quits; only the lookups file, while its saving is on, keeps
them (F6). Each holds what the popup showed: the selected text whole, and
its translation with any hidden private part put back. Kept on the GUI
thread, where the popup shows each translation, so it needs no lock.
"""

from collections import deque
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

HISTORY_SIZE = 100  # URD open point 3


@dataclass(frozen=True)
class Lookup:
    time: datetime  # as its translation came
    text: str
    translation: str


class LookupHistory:
    def __init__(self, changed: Callable[[], None] = lambda: None, now: Callable[[], datetime] = datetime.now):
        self._lookups: deque[Lookup] = deque(maxlen=HISTORY_SIZE)
        self._changed, self._now = changed, now

    def add(self, text: str, translation: str) -> None:
        self._lookups.appendleft(Lookup(self._now(), text, translation))
        self._changed()

    def lookups(self) -> list[Lookup]:
        """Newest first; a copy, which a later lookup does not change."""
        return list(self._lookups)

    def clear(self) -> None:
        self._lookups.clear()
        self._changed()
