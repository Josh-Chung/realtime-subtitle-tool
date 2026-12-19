"""--check-clipboard-history: copy a marker, delete it from clipboard history, put the clipboard back (#7 F1).

F1's first step, run only with the user's yes, since it writes the real
clipboard. It saves what the clipboard holds, copies a marker text nobody
else would copy, deletes that one entry from Windows' clipboard history,
and puts back what the clipboard held, kept out of history. Then it checks
that the history holds the same entries as before, the put-back included,
and that the clipboard holds the same formats and bytes. The clipboard is
put back whatever happens in between. It prints counts, outcomes and times,
never what the clipboard or the history holds (B1).

It does not run on a full history: Windows keeps HISTORY_LIMIT entries and
removes the oldest unpinned one to make room for a new copy (Microsoft's
"Using the clipboard" support article, read 2026-12-19), so the marker would
cost the user that entry, as the first run on Josh's PC did (2026-12-19).
"""

import secrets
import time
from datetime import datetime, timezone

from realtime_subtitles.audio.core_audio import run_on_com_thread
from realtime_subtitles.lookup import clipboard
from realtime_subtitles.lookup.clipboard_history import DELETED, HISTORY_CALL_SECONDS, OK, WindowsHistory, delete_copy

SETTLE_SECONDS = 1.0  # Windows adds a history entry a moment after a copy
HISTORY_LIMIT = 25


def now() -> datetime:
    """The time now, in UTC, as clipboard history's timestamps are."""
    return datetime.now(timezone.utc)


def check_command(out, board=clipboard, history=None, delete=delete_copy, sleep=time.sleep) -> int:
    """0 when the marker was deleted, no other entry changed and the clipboard came back whole; otherwise 1."""
    return run_on_com_thread(_check, out, board, history or WindowsHistory(), delete, sleep)


def _check(out, board, history, delete, sleep) -> int:
    listed, _ = history.items(HISTORY_CALL_SECONDS)
    if listed != OK:
        out.write(f"Clipboard history cannot be checked: {listed}. Nothing was touched.\n")
        return 1
    before = history.ids()
    if len(before) >= HISTORY_LIMIT:
        out.write(f"Your clipboard history is full ({len(before)} entries): the marker would push out its oldest "
                  "unpinned entry. Delete one entry in Win+V, then run this again. Nothing was touched.\n")
        return 1
    try:
        saved = board.save()
    except clipboard.ClipboardError as error:
        out.write(f"The clipboard could not be opened ({error.strerror or error}). Nothing was touched.\n")
        return 1
    out.write(f"Saved your clipboard: {len(saved.formats)} formats. Clipboard history: {len(before)} entries.\n")

    marker = f"rst-history-check-{secrets.token_hex(4)}"
    outcome, took, after_delete = "not run", 0, None
    try:
        since = now()
        board.put_text(marker, keep_out_of_history=False)  # into the history, as a program's copy would go
        out.write(f"Copied the marker {marker}.\n")
        began = time.perf_counter()
        outcome = delete(marker, since, history)
        took = round((time.perf_counter() - began) * 1000)
        after_delete = history.ids()
    except Exception as error:  # whatever happened, the clipboard goes back below
        outcome = f"crashed ({type(error).__name__})"
    try:
        unwritten = board.restore(saved)
    except clipboard.ClipboardError as error:
        out.write(f"YOUR CLIPBOARD COULD NOT BE PUT BACK ({error.strerror or error}); it holds the marker.\n")
        return 1

    sleep(SETTLE_SECONDS)
    after_restore = history.ids()
    again = dict(board.save().formats)
    identical = sum(1 for format_id, data in saved.formats if again.get(format_id) == data)
    out.write(f"Deleting the marker from clipboard history: {outcome} ({took} ms)\n")
    out.write(f"Other history entries unchanged after the delete: {_yes(after_delete == before)} "
              f"({len(before)} before, {_count(after_delete)} after)\n")
    out.write(f"Your clipboard put back: {identical} of {len(saved.formats)} formats identical"
              f"{f', {len(unwritten)} not written' if unwritten else ''}\n")
    out.write(f"The put-back added no history entry: {_yes(after_restore == after_delete)} "
              f"({_count(after_restore)} entries)\n")
    passed = (outcome == DELETED and after_delete == before and after_restore == after_delete
              and identical == len(saved.formats) and not unwritten)
    out.write(f"Result: {'PASS' if passed else 'FAIL'}\n")
    return 0 if passed else 1


def _yes(flag: bool) -> str:
    return "yes" if flag else "NO"


def _count(ids) -> str:
    return "unknown" if ids is None else str(len(ids))
