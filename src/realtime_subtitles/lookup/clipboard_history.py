"""Removing the tool's own copy from Windows' clipboard history (#7 F1, Josh at the PRD review).

A program that copies cannot keep its copy out of the history; only the
program that writes the clipboard can (clipboard.py's put-back does). So
after reading by copying, the tool deletes the one history entry that holds
exactly the copied text and was made after the copy began. It waits up to
HISTORY_WAIT_SECONDS for that entry to appear, never deletes any other, and
never clears the history. Entries older than the copy are never even read:
the user's own history stays unread (B1).

Through Python's WinRT bindings (MIT): Clipboard.IsHistoryEnabled,
IsRoamingEnabled (cloud sync), GetHistoryItemsAsync and
DeleteItemFromHistory (Microsoft's pages, read 2026-12-19). Microsoft says the calling app must be "in focus"; whether a
background desktop process may delete is what --check-clipboard-history
answers on a real PC. Calls run on the caller's thread, which must be in a
COM apartment (the lookup worker's multithreaded one), each waiting at most
HISTORY_CALL_SECONDS.
"""

import time
from datetime import datetime

from winrt.windows.applicationmodel.datatransfer import (Clipboard, ClipboardHistoryItemsResultStatus,
                                                         StandardDataFormats)
from winrt.windows.foundation import AsyncStatus

# An entry Windows makes shows within 0.35 s (the marker check, 2026-12-19). A copy put back at once is mostly
# never kept: the put-back replaces it before Windows' history service reads it (Josh's Telegram try, 2026-12-19).
HISTORY_WAIT_SECONDS = 0.5
POLL_SECONDS = 0.05
HISTORY_CALL_SECONDS = 1.0

# outcomes
OK = "ok"  # the history was listed
DELETED = "deleted"
NOT_FOUND = "not found"
HISTORY_OFF = "history off"
REFUSED = "refused"  # Windows denied the listing or the delete
FAILED = "failed"  # an error or a time-out


class WindowsHistory:
    """Windows' clipboard history; each call waits at most timeout seconds."""

    def items(self, timeout: float) -> tuple[str, list]:
        """(outcome, [(item, timestamp)]), newest first as Windows gives them."""
        if not Clipboard.is_history_enabled():
            return HISTORY_OFF, []
        operation = Clipboard.get_history_items_async()
        if operation.wait(timeout) != AsyncStatus.COMPLETED:
            return FAILED, []
        result = operation.get_results()
        if result.status == ClipboardHistoryItemsResultStatus.CLIPBOARD_HISTORY_DISABLED:
            return HISTORY_OFF, []
        if result.status != ClipboardHistoryItemsResultStatus.SUCCESS:
            return REFUSED, []
        return OK, [(item, item.timestamp) for item in result.items]

    def text(self, item, timeout: float) -> str | None:
        """The entry's text; None if it holds no text or Windows does not give it within timeout."""
        content = item.content
        if not content.contains(StandardDataFormats.text):
            return None
        operation = content.get_text_async()
        if operation.wait(timeout) != AsyncStatus.COMPLETED:
            return None
        return operation.get_results()

    def delete(self, item) -> bool:
        """Delete this one entry from clipboard history; whether Windows did."""
        return Clipboard.delete_item_from_history(item)

    def ids(self, timeout: float = HISTORY_CALL_SECONDS) -> list[str] | None:
        """Every entry's id, newest first; None when the history cannot be listed. No entry is read."""
        outcome, items = self.items(timeout)
        return [item.id for item, _ in items] if outcome == OK else None


def history_and_sync() -> tuple[bool, bool]:
    """(clipboard history on, cloud sync on), for the copy offer's words; both True when Windows will not say."""
    try:
        return Clipboard.is_history_enabled(), Clipboard.is_roaming_enabled()
    except OSError:
        return True, True


def delete_copy(text: str, since: datetime, history=None, wait: float = HISTORY_WAIT_SECONDS,
                gap: float = POLL_SECONDS, timeout: float = HISTORY_CALL_SECONDS) -> str:
    """Delete the newest history entry holding exactly text and made at or after since; one outcome above."""
    history = history or WindowsHistory()
    deadline = time.monotonic() + wait
    try:
        while True:
            outcome, items = history.items(timeout)
            if outcome != OK:
                return outcome
            newer = [item for item, stamp in items if stamp >= since]  # older entries stay unread
            mine = next((item for item in newer if history.text(item, timeout) == text), None)
            if mine is not None:
                return DELETED if history.delete(mine) else REFUSED
            if time.monotonic() >= deadline:
                return NOT_FOUND
            time.sleep(gap)
    except OSError:  # a WinRT failure arrives as an OSError carrying its HRESULT
        return FAILED
