"""Reading the text selected in another program through UI Automation (F1).

UI Automation is the way Windows lets a program ask another for what is on
screen; a program that offers the Text pattern answers with its selection.
Nothing is copied and nothing is pressed, so the clipboard is never touched.

The project's own minimal COM definitions, as in audio/core_audio.py. Every
GUID, method order and constant here was read from the Windows SDK
10.0.26100.0 headers on 2026-12-19 -- um/UIAutomationClient.h,
um/UIAutomationCore.h, um/winnt.h, um/WinBase.h -- never from memory (B4). A
COM method is a slot in a table, so each interface lists the header's
methods in order, up to the last one this module calls; a slot it never
calls is a nameless placeholder.

The reading runs on a thread of its own, in the multithreaded apartment, so
a program that answers slowly never holds up the caller: after the time
limit the caller gets TIMED_OUT and the thread finishes alone, its COM
objects dying with it. The text is returned, never logged (B1).
"""

import ctypes
import threading
import time
from collections.abc import Callable
from ctypes import POINTER, byref, c_int, c_void_p
from ctypes.wintypes import BOOL, DWORD, HANDLE, LPWSTR
from dataclasses import dataclass
from pathlib import PureWindowsPath

import comtypes
from comtypes import BSTR, COMMETHOD, GUID, HRESULT, COMError, IUnknown

from realtime_subtitles.audio.core_audio import com_apartment

CLSID_CUI_AUTOMATION = GUID("{FF48DBA4-60EF-4201-AA87-54103EEF594E}")  # UIAutomationClient.h, CUIAutomation
UIA_TEXT_PATTERN_ID = 10014  # UIAutomationClient.h
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000  # winnt.h

UIA_SECONDS = 0.25  # PRD F1: UI Automation gets about 250 ms
PARENT_STEPS = 16  # how far above the focused element a Text pattern is looked for
RETRIES = 2  # a Chromium-based program builds its accessibility tree only when first asked (the PRD's probe)
RETRY_GAP_SECONDS = 0.25

READ = "read"
NOTHING_SELECTED = "nothing selected"
NO_TEXT_PATTERN = "no text pattern"  # the program does not offer its text this way
FAILED = "failed"  # Windows reported an error
TIMED_OUT = "timed out"


@dataclass(frozen=True)
class Reading:
    """What reading the selection found: its outcome, the text, and the program."""

    outcome: str
    text: str = ""
    program: str = ""  # the program's file name, such as "Discord.exe"; "" if Windows would not say


def _unused(name: str):
    """A slot this module never calls, declared only to keep the later slots in place."""
    return COMMETHOD([], HRESULT, f"_unused_{name}")


class IUIAutomationTextRange(IUnknown):
    """UI Automation's IUIAutomationTextRange (UIAutomationClient.h), up to the last method this module calls."""

    _iid_ = GUID("{A543CC6A-F4AE-494B-8239-C814481187A8}")
    _methods_ = [
        *(_unused(name) for name in ("Clone", "Compare", "CompareEndpoints", "ExpandToEnclosingUnit",
                                     "FindAttribute", "FindText", "GetAttributeValue", "GetBoundingRectangles",
                                     "GetEnclosingElement")),
        COMMETHOD([], HRESULT, "GetText", (["in"], c_int, "maxLength"), (["out"], POINTER(BSTR), "text")),
    ]


class IUIAutomationTextRangeArray(IUnknown):
    """UI Automation's IUIAutomationTextRangeArray (UIAutomationClient.h), up to the last method this module calls."""

    _iid_ = GUID("{CE4AE76A-E717-4C98-81EA-47371D028EB6}")
    _methods_ = [
        COMMETHOD([], HRESULT, "get_Length", (["out"], POINTER(c_int), "length")),
        COMMETHOD([], HRESULT, "GetElement", (["in"], c_int, "index"),
                  (["out"], POINTER(POINTER(IUIAutomationTextRange)), "element")),
    ]


class IUIAutomationTextPattern(IUnknown):
    """UI Automation's IUIAutomationTextPattern (UIAutomationClient.h), up to the last method this module calls."""

    _iid_ = GUID("{32EBA289-3583-42C9-9C59-3B6D9A1E9B6A}")
    _methods_ = [
        _unused("RangeFromPoint"),
        _unused("RangeFromChild"),
        COMMETHOD([], HRESULT, "GetSelection", (["out"], POINTER(POINTER(IUIAutomationTextRangeArray)), "ranges")),
    ]


class IUIAutomationElement(IUnknown):
    """UI Automation's IUIAutomationElement (UIAutomationClient.h), up to the last method this module calls."""

    _iid_ = GUID("{D22108AA-8AC5-49A5-837B-37BBB3D7591E}")
    _methods_ = [
        *(_unused(name) for name in ("SetFocus", "GetRuntimeId", "FindFirst", "FindAll", "FindFirstBuildCache",
                                     "FindAllBuildCache", "BuildUpdatedCache", "GetCurrentPropertyValue",
                                     "GetCurrentPropertyValueEx", "GetCachedPropertyValue",
                                     "GetCachedPropertyValueEx", "GetCurrentPatternAs", "GetCachedPatternAs")),
        COMMETHOD([], HRESULT, "GetCurrentPattern", (["in"], c_int, "patternId"),
                  (["out"], POINTER(POINTER(IUnknown)), "patternObject")),
        *(_unused(name) for name in ("GetCachedPattern", "GetCachedParent", "GetCachedChildren")),
        COMMETHOD([], HRESULT, "get_CurrentProcessId", (["out"], POINTER(c_int), "retVal")),
    ]


class IUIAutomationTreeWalker(IUnknown):
    """UI Automation's IUIAutomationTreeWalker (UIAutomationClient.h), up to the last method this module calls."""

    _iid_ = GUID("{4042C624-389C-4AFC-A630-9DF854A541FC}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetParentElement", (["in"], POINTER(IUIAutomationElement), "element"),
                  (["out"], POINTER(POINTER(IUIAutomationElement)), "parent")),
    ]


class IUIAutomation(IUnknown):
    """UI Automation's IUIAutomation (UIAutomationClient.h), up to the last method this module calls."""

    _iid_ = GUID("{30CBE57D-D9D0-452A-AB13-7AC5AC4825EE}")
    _methods_ = [
        *(_unused(name) for name in ("CompareElements", "CompareRuntimeIds", "GetRootElement")),
        COMMETHOD([], HRESULT, "ElementFromHandle", (["in"], c_void_p, "hwnd"),
                  (["out"], POINTER(POINTER(IUIAutomationElement)), "element")),
        _unused("ElementFromPoint"),
        COMMETHOD([], HRESULT, "GetFocusedElement", (["out"], POINTER(POINTER(IUIAutomationElement)), "element")),
        *(_unused(name) for name in ("GetRootElementBuildCache", "ElementFromHandleBuildCache",
                                     "ElementFromPointBuildCache", "GetFocusedElementBuildCache",
                                     "CreateTreeWalker")),
        COMMETHOD([], HRESULT, "get_ControlViewWalker", (["out"], POINTER(POINTER(IUIAutomationTreeWalker)), "walker")),
    ]


_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_OpenProcess = _kernel32.OpenProcess
_OpenProcess.argtypes, _OpenProcess.restype = [DWORD, BOOL, DWORD], HANDLE
_QueryFullProcessImageNameW = _kernel32.QueryFullProcessImageNameW
_QueryFullProcessImageNameW.argtypes, _QueryFullProcessImageNameW.restype = [HANDLE, DWORD, LPWSTR, POINTER(DWORD)], BOOL
_CloseHandle = _kernel32.CloseHandle
_CloseHandle.argtypes, _CloseHandle.restype = [HANDLE], BOOL


def program_name(process_id: int) -> str:
    """The file name of a running program, or "" if Windows will not say (one run as administrator, say)."""
    process = _OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, process_id)
    if not process:
        return ""
    try:
        size = DWORD(32_768)  # the longest path Windows allows, in characters
        path = ctypes.create_unicode_buffer(size.value)
        if not _QueryFullProcessImageNameW(process, 0, path, byref(size)):
            return ""
        return PureWindowsPath(path.value).name
    finally:
        _CloseHandle(process)


def focused_element(automation):
    """Where reading starts: the element that has the keyboard focus, in whichever program has it."""
    return automation.GetFocusedElement()


def _selection_of(automation, element) -> Reading:
    """The selection of this element, or of its nearest parent that offers the Text pattern."""
    program = program_name(element.get_CurrentProcessId())
    walker = automation.get_ControlViewWalker()
    for _ in range(PARENT_STEPS):
        if not element:
            break
        pattern = element.GetCurrentPattern(UIA_TEXT_PATTERN_ID)
        if pattern:
            ranges = pattern.QueryInterface(IUIAutomationTextPattern).GetSelection()
            parts = [ranges.GetElement(i).GetText(-1) for i in range(ranges.get_Length())] if ranges else []
            text = "\n".join(part for part in parts if part)
            return Reading(READ if text else NOTHING_SELECTED, text, program)
        element = walker.GetParentElement(element)
    return Reading(NO_TEXT_PATTERN, "", program)


def _read(start: Callable) -> Reading:
    """One reading; its COM objects die when it returns, still inside the caller's apartment."""
    try:
        automation = comtypes.CoCreateInstance(CLSID_CUI_AUTOMATION, IUIAutomation, comtypes.CLSCTX_INPROC_SERVER)
        element = start(automation)
        return _selection_of(automation, element) if element else Reading(NO_TEXT_PATTERN)
    except (COMError, OSError):
        return Reading(FAILED)


def read_selection(start: Callable = focused_element, timeout: float = UIA_SECONDS, retries: int = RETRIES) -> Reading:
    """Read the selected text; with no Text pattern, ask again up to retries times, RETRY_GAP_SECONDS apart.

    A time-out, an error or an empty selection is final: a slow program is not
    faster a moment later.
    """
    reading = _read_once(start, timeout)
    for _ in range(retries):
        if reading.outcome != NO_TEXT_PATTERN:
            break
        time.sleep(RETRY_GAP_SECONDS)
        reading = _read_once(start, timeout)
    return reading


def _read_once(start: Callable, timeout: float) -> Reading:
    """One reading, on a thread of its own, given up after timeout seconds."""
    result: list[Reading] = []

    def run() -> None:
        with com_apartment():
            result.append(_read(start))

    thread = threading.Thread(target=run, name="read-selection", daemon=True)
    thread.start()
    thread.join(timeout)
    return result[0] if result else Reading(TIMED_OUT)
