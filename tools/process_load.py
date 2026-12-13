"""Each program's CPU use while the timing tool runs (phase-2-execution.md Step 3).

Step 3 sets a session aside only when a record taken during it shows another
program's load overlapping the time a stream fell behind (RE7). This is that
record: every few seconds it reads each process's CPU time through Windows'
own calls -- no extra library -- and keeps the busiest few, by name and by
share of all cores, as Task Manager counts it. This tool's own process,
which runs the whole pipeline, is named as such. Only program names and
numbers are kept; the record stays in the data folder with the run's
numbers.
"""

import ctypes
import os
import threading
import time
from ctypes import wintypes

SAMPLE_SECONDS = 5.0  # how often each program's CPU time is read
KEPT = 5  # the busiest programs kept from each sample
OWN = "this tool (the app's pipeline)"

TH32CS_SNAPPROCESS = 0x00000002
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
FILETIME_SECONDS = 1e-7  # a FILETIME counts 100-nanosecond intervals


class _ProcessEntry(ctypes.Structure):  # PROCESSENTRY32W
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]


_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
_kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
_kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessEntry)]
_kernel32.Process32FirstW.restype = wintypes.BOOL
_kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessEntry)]
_kernel32.Process32NextW.restype = wintypes.BOOL
_kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_kernel32.OpenProcess.restype = wintypes.HANDLE
_kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
_kernel32.GetProcessTimes.restype = wintypes.BOOL
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.CloseHandle.restype = wintypes.BOOL
_INVALID_HANDLE = wintypes.HANDLE(-1).value


def _seconds(filetime: wintypes.FILETIME) -> float:
    return ((filetime.dwHighDateTime << 32) | filetime.dwLowDateTime) * FILETIME_SECONDS


def _cpu_seconds(pid: int) -> float | None:
    """A process's CPU time so far, kernel and user, or None when Windows will not open it."""
    handle = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        created, exited, kernel, user = (wintypes.FILETIME() for _ in range(4))
        if not _kernel32.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(kernel),
                                         ctypes.byref(user)):
            return None
        return _seconds(kernel) + _seconds(user)
    finally:
        _kernel32.CloseHandle(handle)


def process_times() -> dict[int, tuple[str, float]]:
    """Each running process's id: its program's name and its CPU time so far, in seconds."""
    snapshot = _kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snapshot in (None, _INVALID_HANDLE):
        return {}
    found: dict[int, tuple[str, float]] = {}
    try:
        entry = _ProcessEntry()
        entry.dwSize = ctypes.sizeof(_ProcessEntry)
        more = _kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            seconds = _cpu_seconds(entry.th32ProcessID) if entry.th32ProcessID else None
            if seconds is not None:
                found[entry.th32ProcessID] = (entry.szExeFile, seconds)
            more = _kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        _kernel32.CloseHandle(snapshot)
    return found


class ProcessLoad:
    """Samples every program's CPU use in the background; samples hold, per time, the busiest few by share."""

    def __init__(self, read=process_times, cores: int | None = None, every: float = SAMPLE_SECONDS,
                 kept: int = KEPT, own_pid: int | None = None):
        self._read, self._cores = read, cores or os.cpu_count() or 1
        self._every, self._kept = every, kept
        self._own = os.getpid() if own_pid is None else own_pid
        self.samples: list[dict] = []  # {"at": seconds into the run, "busiest": [[name, percent], ...]}
        self._before: dict[int, tuple[str, float]] | None = None
        self._at = 0.0
        self._stopping = threading.Event()
        self._thread: threading.Thread | None = None

    def sample(self, at: float) -> None:
        """Reads every program's CPU time now (at seconds into the run) and keeps the busiest since the last read."""
        now = self._read()
        if self._before is not None and at > self._at:
            spent = self._cores * (at - self._at)
            shares = [(OWN if pid == self._own else name, 100.0 * (seconds - self._before[pid][1]) / spent)
                      for pid, (name, seconds) in now.items()
                      if pid in self._before and self._before[pid][0] == name]  # an id used again is a new program
            busiest = sorted((s for s in shares if s[1] > 0), key=lambda s: -s[1])[:self._kept]
            self.samples.append({"at": round(at, 1), "busiest": [[name, round(share, 1)] for name, share in busiest]})
        self._before, self._at = now, at

    def start(self, clock=time.monotonic, started: float | None = None) -> None:
        """Samples every few seconds on its own thread, timed from started on clock, until stop()."""
        started = clock() if started is None else started

        def run():
            self.sample(clock() - started)
            while not self._stopping.wait(self._every):
                self.sample(clock() - started)

        self._thread = threading.Thread(target=run, name="process-load", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stopping.set()
        if self._thread is not None:
            self._thread.join()

    def busiest_during(self, start: float, end: float, kept: int = 3) -> list[list]:
        """The busiest programs from start to end, each by its average share over the samples covering it."""
        covering = [s for s in self.samples if start < s["at"] and s["at"] - self._every < end]
        if not covering:
            return []
        totals: dict[str, float] = {}
        for s in covering:
            for name, share in s["busiest"]:
                totals[name] = totals.get(name, 0.0) + share
        ranked = sorted(totals.items(), key=lambda item: -item[1])[:kept]
        return [[name, round(total / len(covering), 1)] for name, total in ranked]
