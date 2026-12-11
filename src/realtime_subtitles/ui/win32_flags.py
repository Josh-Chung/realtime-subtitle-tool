"""The subtitle window's Win32 styles, read back from the live window (DI1, the M5 gate).

Qt sets them: "stays on top" becomes WS_EX_TOPMOST, and "transparent for
input" becomes WS_EX_TRANSPARENT on a layered window, which Windows reads
as click-through -- every click goes to the program beneath. Reading them
back from Windows proves the window really is what Qt was asked for.
"""

import ctypes

GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x00000008
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
_user32.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]


def extended_style(window_id: int) -> int:
    """The window's extended style bits, as Windows holds them now."""
    return _user32.GetWindowLongPtrW(window_id, GWL_EXSTYLE)


def is_topmost(window_id: int) -> bool:
    return bool(extended_style(window_id) & WS_EX_TOPMOST)


def is_click_through(window_id: int) -> bool:
    style = extended_style(window_id)
    return bool(style & WS_EX_TRANSPARENT) and bool(style & WS_EX_LAYERED)
