"""The Windows clipboard, for reading by copying (#7 F1): what it holds, and putting that back.

save() keeps every format held in global memory: text, rich text, HTML,
images as DIBs, file lists, and the registered formats programs add. It
leaves out formats held as GDI handles (bitmaps, metafiles, palettes;
Windows makes a bitmap from a DIB again on request), the owner-display
formats, and the private and GDI-object ranges, whose handles are not
global memory.

put() writes under a hidden message-only window of its own: a clipboard
opened without a window cannot be written, since emptying it then leaves it
with no owner. With keep_out_of_history it adds the registered formats
CanIncludeInClipboardHistory and CanUploadToCloudClipboard, each a DWORD 0,
so Windows keeps the write out of clipboard history and cloud sync
(Microsoft's clipboard-formats page, updated 2025-04-15, read 2026-12-19).

copied_text() reads a copy's text and the sequence number together, while
the clipboard is open, so a program that writes its copy in several steps
has finished; restore(if_number=) then puts back only if the clipboard has
not changed since, so a copy the user made meanwhile is never overwritten.

Each call opens the clipboard, trying again for a moment while another
program holds it, and closes it before returning. Nothing here logs or
prints what the clipboard holds (B1).
"""

import ctypes
import time
from contextlib import contextmanager
from ctypes import c_size_t, c_void_p, c_wchar_p
from ctypes.wintypes import BOOL, DWORD, HANDLE, HWND, UINT
from dataclasses import dataclass

OPEN_TRIES = 20
OPEN_GAP_SECONDS = 0.01  # another program may hold the clipboard for a moment

CF_UNICODETEXT = 13
# CF_BITMAP, CF_METAFILEPICT, CF_PALETTE, CF_ENHMETAFILE, CF_OWNERDISPLAY, CF_DSPBITMAP, CF_DSPMETAFILEPICT,
# CF_DSPENHMETAFILE: handles, not global memory
_HANDLE_FORMATS = frozenset({2, 3, 9, 14, 0x80, 0x82, 0x83, 0x8E})
_PRIVATE_AND_GDI = range(0x200, 0x400)  # CF_PRIVATEFIRST-CF_PRIVATELAST, CF_GDIOBJFIRST-CF_GDIOBJLAST
KEEP_OUT_FORMATS = ("CanIncludeInClipboardHistory", "CanUploadToCloudClipboard")
_NO = (0).to_bytes(4, "little")  # a DWORD 0
GMEM_MOVEABLE = 0x0002
HWND_MESSAGE = HWND(-3)

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
for _function, _argtypes, _restype in (
        (_user32.OpenClipboard, [HWND], BOOL),
        (_user32.CloseClipboard, [], BOOL),
        (_user32.EmptyClipboard, [], BOOL),
        (_user32.EnumClipboardFormats, [UINT], UINT),
        (_user32.GetClipboardData, [UINT], HANDLE),
        (_user32.SetClipboardData, [UINT, HANDLE], HANDLE),
        (_user32.GetClipboardSequenceNumber, [], DWORD),
        (_user32.RegisterClipboardFormatW, [c_wchar_p], UINT),
        (_user32.CreateWindowExW, [DWORD, c_wchar_p, c_wchar_p, DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, HWND, HANDLE, HANDLE, c_void_p], HWND),
        (_user32.DestroyWindow, [HWND], BOOL),
        (_kernel32.GlobalAlloc, [UINT, c_size_t], HANDLE),
        (_kernel32.GlobalLock, [HANDLE], c_void_p),
        (_kernel32.GlobalUnlock, [HANDLE], BOOL),
        (_kernel32.GlobalSize, [HANDLE], c_size_t),
        (_kernel32.GlobalFree, [HANDLE], HANDLE)):
    _function.argtypes, _function.restype = _argtypes, _restype


class ClipboardError(OSError):
    """The clipboard could not be opened, emptied or written."""


@dataclass(frozen=True)
class Saved:
    """What the clipboard held: (format, bytes), in Windows' order."""

    formats: tuple[tuple[int, bytes], ...]


def kept(format_id: int) -> bool:
    """Whether save() keeps this format: held in global memory, not as a handle."""
    return format_id not in _HANDLE_FORMATS and format_id not in _PRIVATE_AND_GDI


def unicode_text(text: str) -> bytes:
    """Text as CF_UNICODETEXT holds it: UTF-16, ending in a null."""
    return text.encode("utf-16-le") + b"\0\0"


def from_unicode_text(data: bytes) -> str:
    """CF_UNICODETEXT's bytes as text, up to the first null."""
    text = data.decode("utf-16-le", errors="replace")
    return text.split("\0", 1)[0]


def sequence_number() -> int:
    """Windows' count of clipboard changes: a copy changes it."""
    return _user32.GetClipboardSequenceNumber()


def save() -> Saved:
    """Everything the clipboard holds in global memory; raises ClipboardError when it cannot be opened."""
    formats = []
    with _opened():
        format_id = _user32.EnumClipboardFormats(0)
        while format_id:
            if kept(format_id) and (data := _read(format_id)) is not None:
                formats.append((format_id, data))
            format_id = _user32.EnumClipboardFormats(format_id)
    return Saved(tuple(formats))


def copied_text() -> tuple[str | None, int]:
    """(the clipboard's text or None, its sequence number), read in one opening; raises ClipboardError."""
    with _opened():
        data = _read(CF_UNICODETEXT)
        return (None if data is None else from_unicode_text(data)), sequence_number()


def put(formats, keep_out_of_history: bool, if_number: int | None = None) -> list[int] | None:
    """Empty the clipboard and write these (format, bytes); the formats that could not be written.

    Raises ClipboardError when the clipboard cannot be opened or emptied. With
    nothing to write, it is only emptied. With if_number, nothing is done and
    None returned when the sequence number has moved on from it.
    """
    failed = []
    with _opened():
        if if_number is not None and sequence_number() != if_number:
            return None
        if not _user32.EmptyClipboard():
            raise ClipboardError(ctypes.get_last_error(), "the clipboard could not be emptied")
        extra = [(_user32.RegisterClipboardFormatW(name), _NO) for name in KEEP_OUT_FORMATS] \
            if keep_out_of_history and formats else []
        for format_id, data in [*formats, *extra]:
            if not _write(format_id, data):
                failed.append(format_id)
    return failed


def put_text(text: str, keep_out_of_history: bool) -> list[int]:
    """Empty the clipboard and write text alone, as put() does; the formats that could not be written."""
    return put([(CF_UNICODETEXT, unicode_text(text))], keep_out_of_history)


def restore(saved: Saved, if_number: int | None = None) -> list[int] | None:
    """Put back what save() kept, out of clipboard history and cloud sync; the formats that could not be written.

    With if_number, only if the clipboard has not changed since (None if it has).
    """
    return put(saved.formats, keep_out_of_history=True, if_number=if_number)


@contextmanager
def _opened():
    window = _user32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None)
    if not window:
        raise ClipboardError(ctypes.get_last_error(), "no window to own the clipboard")
    try:
        for _ in range(OPEN_TRIES):
            if _user32.OpenClipboard(window):
                break
            time.sleep(OPEN_GAP_SECONDS)
        else:
            raise ClipboardError(ctypes.get_last_error(), "another program holds the clipboard")
        try:
            yield
        finally:
            _user32.CloseClipboard()
    finally:
        _user32.DestroyWindow(window)


def _read(format_id: int) -> bytes | None:
    handle = _user32.GetClipboardData(format_id)
    if not handle:
        return None
    pointer = _kernel32.GlobalLock(handle)
    if not pointer:
        return None
    try:
        return ctypes.string_at(pointer, _kernel32.GlobalSize(handle))
    finally:
        _kernel32.GlobalUnlock(handle)


def _write(format_id: int, data: bytes) -> bool:
    handle = _kernel32.GlobalAlloc(GMEM_MOVEABLE, max(len(data), 1))
    if not handle:
        return False
    pointer = _kernel32.GlobalLock(handle)
    if not pointer:
        _kernel32.GlobalFree(handle)
        return False
    ctypes.memmove(pointer, data, len(data))
    _kernel32.GlobalUnlock(handle)
    if not _user32.SetClipboardData(format_id, handle):
        _kernel32.GlobalFree(handle)  # still ours: Windows takes it only on success
        return False
    return True
