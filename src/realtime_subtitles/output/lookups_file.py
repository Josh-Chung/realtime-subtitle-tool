"""The lookups file (#7 F6): each translated lookup, while Save lookups is on.

One file a day, lookups_YYYY-MM-DD.txt, in the save folder (SF1). Each
lookup opens it, is added and closes it at once, so nothing waits in
memory, and a file is only ever added to, never written over. A lookup is
its time, the text, its translation and a blank line, in UTF-8 without BOM
with plain line ends; a line break inside a text becomes a space, as in the
transcript, so every lookup is those four lines. A private part the user
hid from the translator is saved as [hidden] (URD requirement 9).

A save folder that is missing or cannot be written sends the lookup to the
default folder (created if need be), as transcripts do; a missing folder is
never created, since it may be a drive that is not plugged in. When no
folder can be written, the lookup is not saved. Each says so once, until
where lookups go changes. The text and its translation never reach the
log (B1).
"""

import re
from datetime import datetime
from pathlib import Path

from realtime_subtitles.infra.log import log_event
from realtime_subtitles.infra.wording import t
from realtime_subtitles.output.save_folder import SAVING_MOVED, SAVING_STOPPED, SavingNotice

HIDDEN_MARK = "[hidden]"
LOOKUPS = "lookups"  # the saving switch its notices name

_BREAKS = re.compile(r"\s*[\r\n]+\s*")  # the transcript's rule (output/transcript.py), its second use


def _one_line(text: str) -> str:
    return _BREAKS.sub(" ", text).strip()


def _hidden(text: str, hidden: tuple[str, ...]) -> str:
    for part in sorted(hidden, key=len, reverse=True):  # a longer part first, so none is left half hidden
        text = text.replace(part, HIDDEN_MARK)
    return text


class LookupsFile:
    """add() is called from one thread: the lookup flow's own."""

    def __init__(self, default: Path, notify=lambda notice: None, now=datetime.now):
        self._default, self._notify, self._now = default, notify, now
        self._last: tuple | None = None  # (the chosen folder, the folder the last lookup went to, or None)

    def add(self, chosen: Path, text: str, translation: str, hidden: tuple[str, ...] = ()) -> None:
        """Adds a lookup to the day's file; never raises for a folder that cannot be written."""
        at = self._now()
        entry = f"{at:%H:%M:%S}\n{_one_line(_hidden(text, hidden))}\n{_one_line(_hidden(translation, hidden))}\n\n"
        error = ""
        for folder in dict.fromkeys([chosen, self._default]):  # each once, in order
            try:
                if folder == self._default:
                    folder.mkdir(parents=True, exist_ok=True)
                with open(folder / f"lookups_{at:%Y-%m-%d}.txt", "a", encoding="utf-8", newline="\n") as file:
                    file.write(entry)
            except OSError as failed:
                error = error or type(failed).__name__
                continue
            self._went(chosen, folder, error)
            return
        self._went(chosen, None, error)

    def _went(self, chosen: Path, folder: Path | None, error: str) -> None:
        """Says where lookups go when it is not the chosen folder, once until that changes."""
        last, self._last = self._last, (chosen, folder)
        if folder == chosen or (chosen, folder) == last:
            return
        details = {"error": error} if error else {}
        if folder is None:
            log_event("saving_stopped", LOOKUPS, **details)
            self._notify(SavingNotice(SAVING_STOPPED, t("Lookups can't be saved: no save folder can be written."),
                                      LOOKUPS))
        else:
            log_event("saving_moved", LOOKUPS, **details)
            self._notify(SavingNotice(SAVING_MOVED, t("The save folder {chosen} is not available. Lookups are saved "
                                                      "in {folder}.", chosen=chosen, folder=folder), LOOKUPS))
