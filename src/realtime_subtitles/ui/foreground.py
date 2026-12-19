"""The program in front (#7): which window had the keyboard as a lookup began, and giving it back; and,
for the copy offer, which holds no keyboard, whether a mouse button or Esc is held, and a style that
leaves the program in front when the popup is clicked.

A program may bring a window to the front only while it is in front itself
(Windows' foreground rules), which the popup is when Esc or Cancel reaches
it; SetForegroundWindow then hands the keyboard back.
"""

import ctypes
from ctypes import c_void_p
from ctypes import c_int, c_short, c_ssize_t, c_uint
from ctypes.wintypes import BOOL

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.GetForegroundWindow.argtypes, _user32.GetForegroundWindow.restype = [], c_void_p
_user32.SetForegroundWindow.argtypes, _user32.SetForegroundWindow.restype = [c_void_p], BOOL
_user32.GetAsyncKeyState.argtypes, _user32.GetAsyncKeyState.restype = [c_int], c_short
_user32.GetWindowLongPtrW.argtypes, _user32.GetWindowLongPtrW.restype = [c_void_p, c_int], c_ssize_t
_user32.SetWindowLongPtrW.argtypes, _user32.SetWindowLongPtrW.restype = [c_void_p, c_int, c_ssize_t], c_ssize_t
_user32.SetWindowPos.argtypes = [c_void_p, c_void_p, c_int, c_int, c_int, c_int, c_uint]
_user32.SetWindowPos.restype = BOOL

# WinUser.h, Windows SDK 10.0.26100.0
VK_LBUTTON, VK_RBUTTON, VK_ESCAPE = 0x01, 0x02, 0x1B
GWL_EXSTYLE, WS_EX_NOACTIVATE = -20, 0x08000000
SWP_NOSIZE, SWP_NOMOVE, SWP_NOZORDER, SWP_NOACTIVATE, SWP_FRAMECHANGED = 0x0001, 0x0002, 0x0004, 0x0010, 0x0020


def foreground_window() -> int:
    """The window in front now; 0 when there is none."""
    return _user32.GetForegroundWindow() or 0


def key_down(code: int) -> bool:
    """Whether this key or mouse button is held now, whichever program has the keyboard."""
    return _user32.GetAsyncKeyState(code) < 0


def no_activate_style(style: int, on: bool) -> int:
    """This extended style with WS_EX_NOACTIVATE added or removed, and nothing else changed."""
    return style | WS_EX_NOACTIVATE if on else style & ~WS_EX_NOACTIVATE


def keep_out_of_front(window: int, on: bool) -> None:
    """While on, a click on this window leaves the program in front where it is: with WS_EX_NOACTIVATE a window
    "does not become the foreground window when the user clicks it" (learn.microsoft.com, Extended Window
    Styles, updated 2025-07-16). Some window data is cached until SetWindowPos (SetWindowLongPtrW's page)."""
    _user32.SetWindowLongPtrW(window, GWL_EXSTYLE, no_activate_style(_user32.GetWindowLongPtrW(window, GWL_EXSTYLE), on))
    _user32.SetWindowPos(window, None, 0, 0, 0, 0,
                         SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED)


def give_focus(window: int) -> None:
    """Bring this window to the front; 0 does nothing."""
    if window:
        _user32.SetForegroundWindow(window)
