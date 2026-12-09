"""Start-up self-check (phase-2-execution.md Step 1).

Each check is a pure function over plain data and returns a CheckResult; a
failing check names its fix. Nothing here opens an audio device (B3).
"""

import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from realtime_subtitles.audio.devices import INPUT, LOOPBACK, AudioDevice, list_wasapi_devices

PASS = "PASS"
FAIL = "FAIL"
SKIP = "SKIP"

REQUIRED_PYTHON = (3, 12)
# The floor subtitle-output.md AF5 sets for saving audio. The model download
# size joins this check when the model manifest exists (milestone M1).
MIN_FREE_BYTES = 1_000_000_000


@dataclass(frozen=True)
class CheckResult:
    """The outcome of one check: what was found and, on failure, the fix."""

    name: str
    status: str
    detail: str
    fix: str = ""


def check_python(version: tuple[int, ...]) -> CheckResult:
    """Pass when the interpreter is the 3.12 line the stack is locked to."""
    found = ".".join(str(part) for part in version[:3])
    if tuple(version[:2]) == REQUIRED_PYTHON:
        return CheckResult("Python", PASS, f"Python {found}")
    return CheckResult(
        "Python",
        FAIL,
        f"Python {found}; the project needs 3.12",
        "Install Python 3.12 from python.org, then recreate .venv with it",
    )


def _default_of(devices: list[AudioDevice], kind: str) -> AudioDevice | None:
    """Windows' default device of one kind, else the first of that kind."""
    of_kind = [device for device in devices if device.kind == kind]
    return next((device for device in of_kind if device.is_default), of_kind[0] if of_kind else None)


def _describe_channels(count: int) -> str:
    """Name the inputs the user can pick from (CA2)."""
    if count == 2:
        return "2 channels (Input 1, Input 2)"
    return "1 channel" if count == 1 else f"{count} channels"


def check_pc_audio(devices: list[AudioDevice]) -> CheckResult:
    """Pass when a playback device can be captured through loopback (CA1)."""
    device = _default_of(devices, LOOPBACK)
    if device is None:
        return CheckResult(
            "PC audio",
            FAIL,
            "No playback device that can be captured (WASAPI loopback)",
            "Connect or turn on a playback device in Windows Sound settings",
        )
    return CheckResult("PC audio", PASS, f"{device.display_name}, {device.sample_rate} Hz")


def check_microphone(devices: list[AudioDevice]) -> CheckResult:
    """Pass when a recording device exists; name it and its inputs (CA1, CA2)."""
    device = _default_of(devices, INPUT)
    if device is None:
        return CheckResult(
            "Microphone",
            FAIL,
            "No recording device found",
            "Connect a microphone, or turn one on in Windows Sound settings",
        )
    return CheckResult(
        "Microphone",
        PASS,
        f"{device.display_name}, {_describe_channels(device.channels)}, {device.sample_rate} Hz",
    )


def device_listing_failed(error: Exception) -> CheckResult:
    """Report a failure to list devices instead of crashing (CA3)."""
    if isinstance(error, ImportError):
        fix = "Install the locked requirements into .venv (see requirements.in)"
    else:
        fix = "Check that the Windows Audio service is running, then try again"
    return CheckResult(
        "Audio devices",
        FAIL,
        f"Could not list audio devices ({type(error).__name__})",
        fix,
    )


def check_disk(free_bytes: int, drive: str) -> CheckResult:
    """Pass when the drive has room for models and saved files."""
    free = f"{free_bytes / 1e9:.1f} GB free on {drive}"
    if free_bytes >= MIN_FREE_BYTES:
        return CheckResult("Disk space", PASS, free)
    return CheckResult(
        "Disk space",
        FAIL,
        f"{free}; at least {MIN_FREE_BYTES / 1e9:.0f} GB is needed",
        f"Free up space on {drive}",
    )


def skipped(name: str, reason: str) -> CheckResult:
    """A check that cannot run yet; reported, never counted as passed or failed."""
    return CheckResult(name, SKIP, f"not checked yet: {reason}")


def exit_code(results: list[CheckResult]) -> int:
    """0 when nothing failed; skipped checks do not fail the run."""
    return 1 if any(result.status == FAIL for result in results) else 0


def format_report(results: list[CheckResult]) -> str:
    """One line per check, plus the fix under each failure."""
    lines = []
    for result in results:
        lines.append(f"{result.status}  {result.name}: {result.detail}")
        if result.status == FAIL and result.fix:
            lines.append(f"      Fix: {result.fix}")
    return "\n".join(lines)


def write_report(text: str, stream: TextIO) -> None:
    """Write the report; a character the output cannot show becomes "?".

    Piped output on English-language Windows is cp1252, which cannot encode a
    Chinese device name; the report must still print rather than crash.
    """
    encoding = getattr(stream, "encoding", None) or "utf-8"
    stream.write(text.encode(encoding, errors="replace").decode(encoding) + "\n")


def run_checks() -> list[CheckResult]:
    """Gather the real facts from this PC and check them."""
    results = [check_python(sys.version_info[:3])]
    try:
        devices = list_wasapi_devices()
    except Exception as error:  # any listing failure is reported, never raised (CA3)
        results.append(device_listing_failed(error))
    else:
        results += [check_pc_audio(devices), check_microphone(devices)]
    home_drive = Path.home().anchor.rstrip("\\") or str(Path.home())
    results.append(check_disk(shutil.disk_usage(Path.home()).free, home_drive))
    results.append(skipped("Network", "arrives with the model manifest (milestone M1)"))
    results.append(skipped("Translator key", "arrives with translation (milestone M4)"))
    return results


def main() -> int:
    """Print the report and return the exit code."""
    results = run_checks()
    write_report(format_report(results), sys.stdout)
    return exit_code(results)


if __name__ == "__main__":
    raise SystemExit(main())
