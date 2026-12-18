"""Global hotkeys: show or hide the window, start or stop the session (DI4).

Each is a combination such as "Ctrl+Alt+S", kept in the settings. Windows
owns global hotkeys: RegisterHotKey either gives a combination to this app
or refuses it because another program holds it. A refusal is reported in
words, and the user picks another. A combination needs Ctrl, Alt or Win: a
bare key, or Shift with a key, would take that key away from every program
the user types into. A press arrives as WM_HOTKEY at a hidden native
window, which emits pressed(name).
"""

import ctypes
from ctypes import wintypes

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget

from realtime_subtitles.infra.log import log_event
from realtime_subtitles.infra.wording import t

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN = 0x1, 0x2, 0x4, 0x8
MOD_NOREPEAT = 0x4000  # holding the keys down counts as one press
WM_HOTKEY = 0x0312
_MODIFIERS = {"ctrl": MOD_CONTROL, "control": MOD_CONTROL, "alt": MOD_ALT, "shift": MOD_SHIFT, "win": MOD_WIN}
_NEEDS_ONE_OF = MOD_CONTROL | MOD_ALT | MOD_WIN
_NAMED_KEYS = {
    "space": 0x20, "pageup": 0x21, "pagedown": 0x22, "end": 0x23, "home": 0x24,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "insert": 0x2D, "delete": 0x2E, "pause": 0x13,
}
_VK_F1, _F_KEYS = 0x70, 24
_NATIVE_MESSAGE = b"windows_generic_MSG"

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
_user32.RegisterHotKey.restype = wintypes.BOOL
_user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.UnregisterHotKey.restype = wintypes.BOOL


def _virtual_key(key: str) -> int | None:
    if len(key) == 1 and key.isascii() and key.isalnum():
        return ord(key.upper())
    if key in _NAMED_KEYS:
        return _NAMED_KEYS[key]
    if key[:1] == "f" and key[1:].isdigit() and 1 <= int(key[1:]) <= _F_KEYS:
        return _VK_F1 + int(key[1:]) - 1
    return None


def parse(text: str) -> tuple[int, int] | None:
    """(Windows modifiers, virtual key) for a combination such as "Ctrl+Alt+S"; None if it can't be a hotkey."""
    parts = [part.strip().lower() for part in text.split("+")]
    if any(not part for part in parts):
        return None
    *names, key = parts
    if any(name not in _MODIFIERS for name in names):
        return None
    modifiers = 0
    for name in names:
        modifiers |= _MODIFIERS[name]
    virtual_key = _virtual_key(key)
    if virtual_key is None or not modifiers & _NEEDS_ONE_OF:
        return None
    return modifiers, virtual_key


_FROM_QT = {"meta": "Win", "pgup": "PageUp", "pgdown": "PageDown", "ins": "Insert", "del": "Delete"}


def from_qt(text: str) -> str:
    """A combination as Qt writes it ("Meta+PgUp") in the words parse() reads ("Win+PageUp")."""
    return "+".join(_FROM_QT.get(part.lower(), part) for part in text.split("+"))


_TO_QT = {ours.lower(): qt for qt, ours in {"Meta": "Win", "PgUp": "PageUp", "PgDown": "PageDown", "Ins": "Insert",
                                           "Del": "Delete"}.items()}


def to_qt(text: str) -> str:
    """A combination in the words parse() reads ("Win+PageUp") as Qt writes it ("Meta+PgUp")."""
    return "+".join(_TO_QT.get(part.strip().lower(), part.strip()) for part in text.split("+"))


class HotkeyHost(QWidget):
    """Never shown: only its native window is used, to receive the presses. GUI thread only."""

    pressed = Signal(str)

    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool)
        self._ids: dict[str, int] = {}
        self._registered: set[str] = set()

    def hotkey_id(self, name: str) -> int:
        """The id Windows knows this hotkey by: fixed per name for this run."""
        return self._ids.setdefault(name, len(self._ids) + 1)

    def register(self, name: str, text: str) -> str | None:
        """Take the combination for this hotkey, freeing its old one; a message if it can't be had."""
        self._unregister(name)
        combination = parse(text)
        if combination is None:
            return t('"{combination}" can\'t be a hotkey: use Ctrl, Alt or Win with a letter, a digit or F1 to F24.',
                     combination=text)
        modifiers, key = combination
        if not _user32.RegisterHotKey(int(self.winId()), self.hotkey_id(name), modifiers | MOD_NOREPEAT, key):
            log_event("hotkey_refused", hotkey=self.hotkey_id(name), error=ctypes.get_last_error())
            return t("{combination} is taken by another program. Pick another combination in settings.", combination=text)
        self._registered.add(name)
        return None

    def _unregister(self, name: str) -> None:
        if name in self._registered:
            _user32.UnregisterHotKey(int(self.winId()), self.hotkey_id(name))
            self._registered.discard(name)

    def unregister_all(self) -> None:
        for name in list(self._registered):
            self._unregister(name)

    def nativeEvent(self, event_type, message):
        if bytes(event_type) == _NATIVE_MESSAGE:
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY:
                for name, hotkey_id in self._ids.items():
                    if hotkey_id == msg.wParam and name in self._registered:
                        self.pressed.emit(name)
                        return True, 0
        return False, 0
