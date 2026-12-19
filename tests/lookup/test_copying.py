"""F1: reading the selection by copying, with the user's clipboard put back (#7).

Fakes stand in for the clipboard, the keyboard and clipboard history: no test
here presses a real key or touches the real clipboard (MEMORY rule 12).
"""

import ctypes
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest

from realtime_subtitles.lookup import copying
from realtime_subtitles.lookup.clipboard import ClipboardError, Saved
from realtime_subtitles.lookup.clipboard_history import DELETED, NOT_FOUND
from realtime_subtitles.lookup.copying import (CLIPBOARD_BUSY, COPIED, KEYS_HELD, NO_COPY, NOT_ALLOWED, NOT_TEXT,
                                               never_copies, read_by_copying, run_as_administrator)

WINDOW = 0x1234
USERS = Saved(((13, "the user's own copy".encode("utf-16-le") + b"\0\0"), (0xC0A1, b"<html>")))
START = datetime(2026, 12, 19, 4, 0, 0, tzinfo=timezone.utc)


class FakeBoard:
    """The clipboard: its sequence number, what it holds, and what happened to it, in order."""

    def __init__(self, busy=False, hangs=False, restore_fails=False):
        self.number, self.text = 10, None
        self.busy, self.hangs, self.restore_fails = busy, hangs, restore_fails
        self.events, self.restored = [], None
        self.user_copies_after_read = False
        self.release = threading.Event()

    def save(self):
        if self.hangs:
            self.release.wait(5)
        if self.busy:
            raise ClipboardError(5, "another program holds the clipboard")
        self.events.append("save")
        return USERS

    def sequence_number(self):
        return self.number

    def copied_text(self):
        self.events.append("read")
        number = self.number
        if self.user_copies_after_read:
            self.number += 1
        return self.text, number

    def restore(self, saved, if_number=None):
        self.events.append("restore")
        if self.restore_fails:
            raise ClipboardError(5, "the clipboard could not be emptied")
        if if_number is not None and if_number != self.number:
            return None
        self.restored = saved
        return []


class FakeKeys:
    """The keyboard: keys still held for the first held_for asks; Ctrl+C makes the program copy copies."""

    def __init__(self, board, copies="the selection", held_for=0):
        self.board, self.copies, self.held_for = board, copies, held_for
        self.asked = self.pressed = 0

    def held(self):
        self.asked += 1
        return self.asked <= self.held_for

    def press_copy(self):
        self.pressed += 1
        self.board.events.append("ctrl+c")
        if self.copies is not False:
            self.board.number += 3  # a program's copy changes the clipboard more than once
            self.board.text = self.copies
        return True


class FakeHistory:
    """Clipboard history's entry ids, one list per ask; None when it cannot be listed."""

    def __init__(self, *asks):
        self.asks = list(asks)

    def ids(self):
        return self.asks.pop(0) if self.asks else None


class Deleter:
    def __init__(self, outcome=DELETED):
        self.outcome, self.calls = outcome, []

    def __call__(self, text, since, history):
        self.calls.append((text, since))
        return self.outcome


@pytest.fixture
def copy():
    def make(board=None, keys=None, history=None, delete=None, front=WINDOW, allowed=True, **limits):
        board = board or FakeBoard()
        keys = keys or FakeKeys(board)
        delete = delete or Deleter()
        clock = iter(START + timedelta(seconds=n) for n in range(100))
        copied = read_by_copying(WINDOW, board=board, keys=keys, history=history or FakeHistory(),
                                 delete=delete, front=lambda: front, allowed=lambda window: allowed,
                                 now=lambda: next(clock), **{"wait_keys": 0.2, "wait_copy": 0.2, **limits})
        return copied, board, keys, delete
    return make


def test_the_selection_is_copied_read_and_the_user_s_clipboard_put_back(copy):
    copied, board, keys, delete = copy()
    assert (copied.outcome, copied.text, copied.put_back) == (COPIED, "the selection", True)
    assert board.events == ["save", "ctrl+c", "read", "restore"]
    assert board.restored == USERS and keys.pressed == 1


@pytest.mark.parametrize("front, allowed", [(0x9999, True), (WINDOW, False)])
def test_nothing_is_pressed_in_another_window_or_a_program_that_must_never_copy(copy, front, allowed):
    copied, board, keys, delete = copy(front=front, allowed=allowed)
    assert copied.outcome == NOT_ALLOWED
    assert keys.asked == keys.pressed == 0 and board.events == [] and delete.calls == []  # no wait for the keys


def test_copying_waits_until_the_hotkey_s_keys_are_released(copy):
    board = FakeBoard()
    copied, board, keys, delete = copy(board=board, keys=FakeKeys(board, held_for=3))
    assert copied.outcome == COPIED and keys.asked == 4 and keys.pressed == 1


def test_keys_still_held_at_the_time_limit_stop_it_before_anything_is_touched(copy):
    board = FakeBoard()
    copied, board, keys, delete = copy(board=board, keys=FakeKeys(board, held_for=10_000), wait_keys=0.05)
    assert copied.outcome == KEYS_HELD and keys.pressed == 0 and board.events == []


def test_when_the_program_copies_nothing_the_clipboard_is_left_untouched(copy):
    board = FakeBoard()
    copied, board, keys, delete = copy(board=board, keys=FakeKeys(board, copies=False), wait_copy=0.05)
    assert copied.outcome == NO_COPY
    assert board.events == ["save", "ctrl+c"] and delete.calls == []


def test_a_copy_the_user_made_meanwhile_is_never_overwritten(copy):
    board = FakeBoard()
    board.user_copies_after_read = True
    copied, board, keys, delete = copy(board=board)
    assert copied.outcome == COPIED and copied.put_back
    assert board.restored is None  # the clipboard now holds the user's newer copy


def test_a_busy_clipboard_stops_it_before_anything_is_pressed(copy):
    copied, board, keys, delete = copy(board=FakeBoard(busy=True))
    assert copied.outcome == CLIPBOARD_BUSY and keys.pressed == 0


def test_a_clipboard_a_hung_program_holds_is_given_up_after_the_time_limit(copy):
    board = FakeBoard(hangs=True)
    began = time.monotonic()
    copied, board, keys, delete = copy(board=board, limit=0.05)
    board.release.set()
    assert copied.outcome == CLIPBOARD_BUSY and keys.pressed == 0
    assert time.monotonic() - began < 1


def test_a_clipboard_that_could_not_be_put_back_is_reported(copy):
    copied, board, keys, delete = copy(board=FakeBoard(restore_fails=True))
    assert copied.outcome == COPIED and not copied.put_back


def test_a_copy_holding_no_text_still_puts_the_clipboard_back(copy):
    board = FakeBoard()
    copied, board, keys, delete = copy(board=board, keys=FakeKeys(board, copies=None))
    assert copied.outcome == NOT_TEXT and board.restored == USERS
    assert copied.history == NOT_FOUND and delete.calls == []  # no text to match its entry by, were there one


def test_the_copy_s_history_entry_is_deleted_by_its_text_from_when_the_copy_began(copy):
    copied, board, keys, delete = copy(delete=Deleter(NOT_FOUND))
    assert delete.calls == [("the selection", START)]
    assert copied.history == NOT_FOUND


FULL = [f"id{n}" for n in range(25)]


@pytest.mark.parametrize("before, after, pushed_out", [
    (FULL, FULL[:-1], True),  # the oldest entry is gone
    (FULL[:-1], FULL[:-1], False),  # room for the copy: nothing pushed out
    (None, None, False),  # history off, or Windows would not list it
])
def test_an_entry_pushed_out_of_a_full_history_is_noticed_by_its_id(copy, before, after, pushed_out):
    copied, board, keys, delete = copy(history=FakeHistory(before, after))
    assert copied.outcome == COPIED and copied.pushed_out is pushed_out


@pytest.mark.parametrize("window_class, program", [
    ("CASCADIA_HOSTING_WINDOW_CLASS", "WindowsTerminal.exe"),  # Windows Terminal (its class seen on Josh's PC)
    ("ConsoleWindowClass", ""),  # a console window
    ("", "cmd.exe"), ("", "pwsh.exe"), ("", "powershell.exe"),
    ("mintty", "mintty.exe"),  # Git Bash
    ("Chrome_WidgetWin_1", "Code.exe"), ("Chrome_WidgetWin_1", "CODE.EXE"),
    ("SunAwtFrame", "pycharm64.exe"), ("SunAwtFrame", "idea64.exe"),
    ("", "Kindle.exe"),  # Ctrl+C copies nothing there: only its own Copy button does (Josh, 2026-12-19)
])
def test_terminals_editors_that_hold_one_and_kindle_never_copy(window_class, program):
    """In a terminal Ctrl+C means stop, not copy (the PRD); in Kindle it does nothing, so the offer would only fail."""
    assert never_copies(window_class, program)


@pytest.mark.parametrize("window_class, program", [
    ("Chrome_WidgetWin_1", "chrome.exe"), ("Chrome_WidgetWin_1", "Discord.exe"), ("WeChatMainWndForPC", "WeChat.exe"),
])
def test_other_programs_may_copy(window_class, program):
    assert not never_copies(window_class, program)


def test_a_program_windows_will_not_let_us_look_into_counts_as_run_as_administrator():
    assert run_as_administrator(4)  # the System process: its token is not ours to read


def test_ctrl_c_is_sent_as_four_key_events_and_nothing_else():
    """No fake release of the user's own keys: a fake Alt release can open a program's menu bar."""
    events = copying.copy_events()
    keys = [(event.type, event.ki.wVk, event.ki.dwFlags) for event in events]
    assert keys == [(1, 0x11, 0), (1, 0x43, 0), (1, 0x43, 2), (1, 0x11, 2)]
    assert ctypes.sizeof(copying.INPUT) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)
