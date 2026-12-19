"""The program in front (#7): which window had the keyboard as a lookup began, and giving it back; and,
for the copy offer, which holds no keyboard, whether a mouse button or Esc is held.

A program may bring a window to the front only while it is in front itself
(Windows' foreground rules), which the popup is when Esc or Cancel reaches
it; SetForegroundWindow then hands the keyboard back.
"""

import ctypes
from ctypes import c_void_p
from ctypes import c_int, c_short
from ctypes.wintypes import BOOL

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.GetForegroundWindow.argtypes, _user32.GetForegroundWindow.restype = [], c_void_p
_user32.SetForegroundWindow.argtypes, _user32.SetForegroundWindow.restype = [c_void_p], BOOL
_user32.GetAsyncKeyState.argtypes, _user32.GetAsyncKeyState.restype = [c_int], c_short

VK_LBUTTON, VK_RBUTTON, VK_ESCAPE = 0x01, 0x02, 0x1B  # WinUser.h, Windows SDK 10.0.26100.0


def foreground_window() -> int:
    """The window in front now; 0 when there is none."""
    return _user32.GetForegroundWindow() or 0


def key_down(code: int) -> bool:
    """Whether this key or mouse button is held now, whichever program has the keyboard."""
    return _user32.GetAsyncKeyState(code) < 0


def give_focus(window: int) -> None:
    """Bring this window to the front; 0 does nothing."""
    if window:
        _user32.SetForegroundWindow(window)
