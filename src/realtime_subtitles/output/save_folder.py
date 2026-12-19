"""The save folder: one folder for the transcript and audio files (SF1-SF3).

The setting may start with {Documents}: the user's own Documents folder,
wherever Windows keeps it (it can be moved to another drive, or into
OneDrive), asked from Windows itself. A folder inside OneDrive is detected
from OneDrive's environment variables (SF2). A session's files share one
name, its start minute; a second session in the same minute gets " (2)",
so a file is never overwritten.
"""

import ctypes
import os
import uuid
from ctypes import wintypes
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

ONEDRIVE_VARIABLES = ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")
SESSION_SUFFIXES = (".txt", ".srt", ".mp3")  # every file one session can have
SAVING_MOVED = "moved"  # SF3: saving goes on in another folder
SAVING_STOPPED = "stopped"  # nothing can be written; subtitles continue
_DOCUMENTS = "{Documents}"
# FOLDERID_Documents (KnownFolders.h); the M5 test checks the answer against
# the Documents path Windows records for the user
_FOLDERID_DOCUMENTS = uuid.UUID("FDD39AD0-238F-46AF-ADB4-6C85480369C7")


@dataclass(frozen=True)
class SavingNotice:
    """A change in where, or whether, the session's files are saved, with the words the user sees."""

    kind: str
    message: str
    name: str = "transcript"  # which saving switch's file: "transcript", "audio" or "lookups"


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]


_shell32 = ctypes.WinDLL("shell32")
_ole32 = ctypes.WinDLL("ole32")
_shell32.SHGetKnownFolderPath.argtypes = [ctypes.POINTER(_GUID), wintypes.DWORD, wintypes.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
_shell32.SHGetKnownFolderPath.restype = ctypes.c_long
_ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
_ole32.CoTaskMemFree.restype = None


def documents_folder() -> Path:
    """The user's Documents folder, as Windows knows it."""
    guid = _GUID.from_buffer_copy(_FOLDERID_DOCUMENTS.bytes_le)
    out = ctypes.c_void_p()
    result = _shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out))
    try:
        if result != 0:
            raise OSError(f"SHGetKnownFolderPath failed: {result & 0xFFFFFFFF:#010x}")
        return Path(ctypes.wstring_at(out.value))
    finally:
        _ole32.CoTaskMemFree(out)


def resolve(setting: str) -> Path:
    """The folder a save-folder setting names."""
    if setting.startswith(_DOCUMENTS):
        return documents_folder() / setting[len(_DOCUMENTS):].lstrip("\\/")
    return Path(setting)


def _inside(folder: Path, root: Path) -> bool:
    folder, root = os.path.normcase(os.path.abspath(folder)), os.path.normcase(os.path.abspath(root))
    return folder == root or folder.startswith(root.rstrip(os.sep) + os.sep)


def in_onedrive(folder: Path, environ=None) -> bool:
    """SF2: whether OneDrive uploads what is saved in folder."""
    environ = os.environ if environ is None else environ
    return any(_inside(folder, Path(root)) for name in ONEDRIVE_VARIABLES if (root := environ.get(name, "").strip()))


def session_name(folder: Path, start: datetime, suffixes=SESSION_SUFFIXES) -> str:
    """The name a session's files share in folder: its start minute, made unique."""
    base = start.strftime("%Y-%m-%d_%H-%M")
    count = 1
    while True:
        name = base if count == 1 else f"{base} ({count})"
        if not any((folder / (name + suffix)).exists() for suffix in suffixes):
            return name
        count += 1
