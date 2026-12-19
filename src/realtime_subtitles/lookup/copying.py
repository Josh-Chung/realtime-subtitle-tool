"""Reading the selection by copying (#7 F1): Ctrl+C sent to the program in front, the clipboard put back.

Only when UI Automation could not read the selection and the user allowed
copying. In order:

1. The window in front must still be the one in front when the lookup began,
   and one that may copy: never a terminal or an editor holding one, where
   Ctrl+C means stop, nor Kindle, where it copies nothing (never_copies);
   never this tool itself, and never a
   program run as administrator, or one Windows will not say about.
2. Every key must be released, the hotkey's included, waiting up to
   KEY_RELEASE_SECONDS; no fake release is ever sent, since a fake Alt
   release can open a program's menu bar.
3. Clipboard history's entry ids are listed (ids only, never an entry's
   content), the clipboard saved, and its sequence number and the time noted.
4. Ctrl+C is sent; if the sequence number does not move within
   COPY_WAIT_SECONDS, the program copied nothing and nothing was touched.
5. The copy's text is read, and the saved clipboard put back unless the user
   copied something meanwhile, kept out of clipboard history.
6. The copy's own history entry is deleted (clipboard_history.py), and the
   ids are listed again: an id gone means the copy pushed the oldest entry out
   of a full history (Windows keeps 25), which the popup tells (Josh's choice
   B, 2026-12-19).

Saving and reading call into the program that copied (delayed rendering), so
each gives up after CLIPBOARD_SECONDS: a hung program never holds up the
lookup. Win32 values are from the Windows SDK 10.0.26100.0 headers
(um/WinUser.h, um/winnt.h), read 2026-12-19. The text is returned, never
logged (B1).
"""

import ctypes
import os
import threading
import time
from ctypes import POINTER, Structure, Union, byref, c_short, c_size_t
from ctypes.wintypes import BOOL, DWORD, HANDLE, HWND, LONG, LPWSTR, UINT, WORD
from dataclasses import dataclass
from datetime import datetime, timezone

from realtime_subtitles.lookup import clipboard
from realtime_subtitles.lookup.clipboard_history import NOT_FOUND, WindowsHistory, delete_copy
from realtime_subtitles.lookup.selection import PROCESS_QUERY_LIMITED_INFORMATION, program_name

KEY_RELEASE_SECONDS = 1.0
KEY_POLL_SECONDS = 0.02
COPY_WAIT_SECONDS = 0.5  # the PRD: about 500 ms for the program to copy
COPY_POLL_SECONDS = 0.01
CLIPBOARD_SECONDS = 2.0

INPUT_KEYBOARD, KEYEVENTF_KEYUP = 1, 0x0002  # WinUser.h
VK_CONTROL, VK_C = 0x11, 0x43  # WinUser.h: VK_A - VK_Z are ASCII 'A' - 'Z'
KEYBOARD_KEYS = range(0x08, 0xFF)  # VK_BACK to VK_OEM_CLEAR; below are the mouse buttons
TOKEN_QUERY, TOKEN_ELEVATION = 0x0008, 20  # winnt.h; TokenElevation is the 20th TOKEN_INFORMATION_CLASS

# Window classes and programs where Ctrl+C stops a command (the PRD). Windows Terminal's class was seen on
# Josh's PC (2026-12-19); a console window's class is not documented by Microsoft, so the console programs are
# named too. JetBrains IDEs follow JetBrains' "<IDE name>64.exe" (its support article "How to start IDE from
# the command line", read 2026-12-19).
TERMINAL_CLASSES = frozenset({"ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS", "mintty"})
NEVER_COPY_PROGRAMS = frozenset({
    "windowsterminal.exe", "openconsole.exe", "conhost.exe", "cmd.exe", "powershell.exe", "pwsh.exe", "mintty.exe",
    "code.exe", "code - insiders.exe",
    *(f"{ide}64.exe" for ide in ("idea", "pycharm", "webstorm", "phpstorm", "clion", "goland", "rider", "rubymine",
                                 "datagrip", "dataspell", "rustrover")),
    "kindle.exe",  # Ctrl+C copies nothing: only its own Copy button does (Josh, 2026-12-19); it waits for OCR
})

# outcomes
COPIED = "copied"
NOT_ALLOWED = "not allowed"  # another window in front, or a program that must not copy
KEYS_HELD = "keys held"
NO_COPY = "no copy"  # the program copied nothing
NOT_TEXT = "not text"  # it copied something that holds no text
CLIPBOARD_BUSY = "clipboard busy"  # it could not be opened, or a program held it past the time limit


@dataclass(frozen=True)
class Copied:
    """What reading by copying found, and what it left behind."""

    outcome: str
    text: str = ""
    history: str = ""  # what became of the copy's history entry (clipboard_history's outcomes); "" if no copy
    pushed_out: bool = False  # the copy pushed the oldest entry out of a full history
    put_back: bool = True  # False: the user's clipboard could not be put back


class MOUSEINPUT(Structure):
    """Windows' MOUSEINPUT (WinUser.h): here only so INPUT's union has its real size."""

    _fields_ = [("dx", LONG), ("dy", LONG), ("mouseData", DWORD), ("dwFlags", DWORD), ("time", DWORD),
                ("dwExtraInfo", c_size_t)]


class KEYBDINPUT(Structure):
    """Windows' KEYBDINPUT (WinUser.h): one key going down or up."""

    _fields_ = [("wVk", WORD), ("wScan", WORD), ("dwFlags", DWORD), ("time", DWORD), ("dwExtraInfo", c_size_t)]


class HARDWAREINPUT(Structure):
    """Windows' HARDWAREINPUT (WinUser.h): here only so INPUT's union has its real size."""

    _fields_ = [("uMsg", DWORD), ("wParamL", WORD), ("wParamH", WORD)]


class _INPUTUNION(Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(Structure):
    """Windows' INPUT (WinUser.h): one event for SendInput."""

    _anonymous_ = ("u",)
    _fields_ = [("type", DWORD), ("u", _INPUTUNION)]


_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
for _function, _argtypes, _restype in (
        (_user32.GetForegroundWindow, [], ctypes.c_void_p),
        (_user32.GetAsyncKeyState, [ctypes.c_int], c_short),
        (_user32.SendInput, [UINT, POINTER(INPUT), ctypes.c_int], UINT),
        (_user32.GetClassNameW, [HWND, LPWSTR, ctypes.c_int], ctypes.c_int),
        (_user32.GetWindowThreadProcessId, [HWND, POINTER(DWORD)], DWORD),
        (_kernel32.OpenProcess, [DWORD, BOOL, DWORD], HANDLE),
        (_kernel32.CloseHandle, [HANDLE], BOOL),
        (_advapi32.OpenProcessToken, [HANDLE, DWORD, POINTER(HANDLE)], BOOL),
        (_advapi32.GetTokenInformation, [HANDLE, ctypes.c_int, ctypes.c_void_p, DWORD, POINTER(DWORD)], BOOL)):
    _function.argtypes, _function.restype = _argtypes, _restype


def foreground_window() -> int:
    """The window in front now; 0 when there is none."""
    return _user32.GetForegroundWindow() or 0


def never_copies(window_class: str, program: str) -> bool:
    """Whether Ctrl+C must not go to this window: a terminal, or an editor holding one, where it means stop, or a
    program where it copies nothing."""
    return window_class in TERMINAL_CLASSES or program.lower() in NEVER_COPY_PROGRAMS


def run_as_administrator(process_id: int) -> bool:
    """True when the program runs as administrator, or Windows will not let this tool look."""
    process = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, process_id)
    if not process:
        return True
    try:
        token = HANDLE()
        if not _advapi32.OpenProcessToken(process, TOKEN_QUERY, byref(token)):
            return True
        try:
            elevated, size = DWORD(), DWORD()
            if not _advapi32.GetTokenInformation(token, TOKEN_ELEVATION, byref(elevated), ctypes.sizeof(elevated),
                                                 byref(size)):
                return True
            return bool(elevated.value)
        finally:
            _kernel32.CloseHandle(token)
    finally:
        _kernel32.CloseHandle(process)


def copy_allowed(window: int) -> bool:
    """Whether Ctrl+C may be sent to this window (step 1 above)."""
    name = ctypes.create_unicode_buffer(256)
    _user32.GetClassNameW(window, name, len(name))
    process_id = DWORD()
    _user32.GetWindowThreadProcessId(window, byref(process_id))
    return (process_id.value not in (0, os.getpid()) and not never_copies(name.value, program_name(process_id.value))
            and not run_as_administrator(process_id.value))


def copy_events():
    """Ctrl down, C down, C up, Ctrl up."""
    events = (INPUT * 4)()
    for event, (key, flags) in zip(events, ((VK_CONTROL, 0), (VK_C, 0), (VK_C, KEYEVENTF_KEYUP),
                                            (VK_CONTROL, KEYEVENTF_KEYUP))):
        event.type, event.ki.wVk, event.ki.dwFlags = INPUT_KEYBOARD, key, flags
    return events


class Keyboard:
    """The real keyboard: whether a key is held, and the Ctrl+C sent to the program in front."""

    def held(self) -> bool:
        """Whether any key is down now."""
        return any(_user32.GetAsyncKeyState(key) < 0 for key in KEYBOARD_KEYS)

    def press_copy(self) -> bool:
        """Send Ctrl+C to the program in front; False if Windows took none of it."""
        events = copy_events()
        return _user32.SendInput(len(events), events, ctypes.sizeof(INPUT)) == len(events)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def read_by_copying(window: int, board=clipboard, keys=None, history=None, delete=delete_copy,
                    front=foreground_window, allowed=copy_allowed, now=_now, wait_keys: float = KEY_RELEASE_SECONDS,
                    wait_copy: float = COPY_WAIT_SECONDS, limit: float = CLIPBOARD_SECONDS) -> Copied:
    """Copy the selection of window, the program in front as the lookup began; call it in a COM apartment."""
    keys, history = keys or Keyboard(), history or WindowsHistory()
    if front() != window or not allowed(window):
        return Copied(NOT_ALLOWED)
    if not _released(keys, wait_keys):
        return Copied(KEYS_HELD)
    if front() != window:  # the user may have moved on while the keys came up
        return Copied(NOT_ALLOWED)
    before = history.ids()
    try:
        saved = _within(limit, board.save)
    except (clipboard.ClipboardError, TimeoutError):
        return Copied(CLIPBOARD_BUSY)
    number, since = board.sequence_number(), now()
    if not keys.press_copy() or not _moved(board, number, wait_copy):
        return Copied(NO_COPY)
    try:
        text, copied_number = _within(limit, board.copied_text)
    except (clipboard.ClipboardError, TimeoutError):
        text, copied_number = None, None
    put_back = _put_back(board, saved, copied_number, limit)
    if not text:
        return Copied(NOT_TEXT, history=NOT_FOUND, put_back=put_back)
    outcome = delete(text, since, history)
    after = history.ids() if before is not None else None
    pushed_out = after is not None and any(entry not in after for entry in before)
    return Copied(COPIED, text, outcome, pushed_out, put_back)


def _released(keys, wait: float) -> bool:
    deadline = time.monotonic() + wait
    while keys.held():
        if time.monotonic() >= deadline:
            return False
        time.sleep(KEY_POLL_SECONDS)
    return True


def _moved(board, number: int, wait: float) -> bool:
    deadline = time.monotonic() + wait
    while board.sequence_number() == number:
        if time.monotonic() >= deadline:
            return False
        time.sleep(COPY_POLL_SECONDS)
    return True


def _put_back(board, saved, copied_number: int | None, limit: float) -> bool:
    """Put the user's clipboard back unless they copied meanwhile; False when it could not be put back."""
    try:  # a copy that could not be read is still the program's: it goes back unconditionally
        unwritten = _within(limit, lambda: board.restore(saved, if_number=copied_number))
    except (clipboard.ClipboardError, TimeoutError):
        return False
    return not unwritten  # None: the user's newer copy stays; [] all written


def _within(seconds: float, function):
    """function's result, from a thread of its own given up after seconds (TimeoutError); its error re-raised."""
    result, failure = [], []

    def run() -> None:
        try:
            result.append(function())
        except Exception as error:
            failure.append(error)

    thread = threading.Thread(target=run, name="clipboard", daemon=True)
    thread.start()
    thread.join(seconds)
    if failure:
        raise failure[0]
    if not result:
        raise TimeoutError
    return result[0]
