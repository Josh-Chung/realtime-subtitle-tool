"""Which interface language a run uses: the Language setting, or Windows' display language (issue #5).

Windows is asked through two Kernel32 calls, as Microsoft documents them (learn.microsoft.com, read 2026-12-18):
GetUserDefaultUILanguage "returns the language identifier for the user UI language for the current user" (page
updated 2024-02-22), and LCIDToLocaleName turns it into a name such as zh-TW; called with a size of 0 it gives the
size it needs (page updated 2025-07-01). A language identifier is a locale identifier with the default sort order.
"""

import ctypes

from realtime_subtitles.infra.wording import ENGLISH, LANGUAGES, SIMPLIFIED, TRADITIONAL

FOLLOW_WINDOWS = "follow_windows"  # the setting's default
_TRADITIONAL_REGIONS = ("tw", "hk", "mo")  # Taiwan; Hong Kong and Macao read the Taiwan wording too


def windows_display_language() -> str:
    """The current user's Windows display language as a locale name, or "" if Windows cannot say."""
    try:
        kernel32 = ctypes.windll.kernel32
        language_id = kernel32.GetUserDefaultUILanguage()
        size = kernel32.LCIDToLocaleName(language_id, None, 0, 0)
        name = ctypes.create_unicode_buffer(max(size, 1))
        return name.value if size and kernel32.LCIDToLocaleName(language_id, name, size, 0) else ""
    except (AttributeError, OSError):  # not Windows, or the call is missing
        return ""


def pick_language(setting: str, windows: str) -> str:
    """The setting's language; for Follow Windows (or a value the app does not know), Windows' Chinese, else English."""
    if setting in LANGUAGES:
        return setting
    parts = windows.lower().split("-")
    if parts[0] != "zh":
        return ENGLISH
    if "hans" in parts:
        return SIMPLIFIED
    return TRADITIONAL if "hant" in parts or any(region in parts for region in _TRADITIONAL_REGIONS) else SIMPLIFIED
