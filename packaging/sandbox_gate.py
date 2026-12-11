"""Run the built exe in a clean Windows Sandbox (packaging-and-release.md PK5).

Writes a .wsb configuration and a run script into a results folder under the
gitignored .tmp/ (both name folders on this PC), starts Windows Sandbox,
waits for the exit code and for the Sandbox to shut itself down, and prints
what the exe decoded. The sandbox has no network and no microphone; the build
and the model are mapped read-only, and the model is never copied into the
build (RE5).

Run from the repository root after building:
    .venv/Scripts/python packaging/sandbox_gate.py
"""

import shutil
import subprocess
import sys
import time
from pathlib import Path
from xml.sax.saxutils import escape

APP_NAME = "RealtimeSubtitles"
GATE_EXE = f"{APP_NAME}-cli.exe"  # the console program: the gate reads its output and its exit code
SANDBOX_APP = r"C:\App"
SANDBOX_MODEL = r"C:\Model"
SANDBOX_RESULTS = r"C:\Results"
RUN_SCRIPT = "run_gate.cmd"
TEST_WAV = r"_internal\test_audio\zh_en_librivox.wav"
TIMEOUT_SECONDS = 600


def wsb_config(app_dir: Path, model_dir: Path, results_dir: Path) -> str:
    """The Windows Sandbox configuration for one gate run."""

    def mapped(host: Path, inside: str, read_only: bool) -> str:
        return (
            "    <MappedFolder>\n"
            f"      <HostFolder>{escape(str(host))}</HostFolder>\n"
            f"      <SandboxFolder>{inside}</SandboxFolder>\n"
            f"      <ReadOnly>{'true' if read_only else 'false'}</ReadOnly>\n"
            "    </MappedFolder>\n"
        )

    return (
        "<Configuration>\n"
        "  <Networking>Disable</Networking>\n"
        "  <AudioInput>Disable</AudioInput>\n"
        "  <MappedFolders>\n"
        + mapped(app_dir, SANDBOX_APP, True)
        + mapped(model_dir, SANDBOX_MODEL, True)
        + mapped(results_dir, SANDBOX_RESULTS, False)
        + "  </MappedFolders>\n"
        "  <LogonCommand>\n"
        f"    <Command>cmd.exe /c {escape(SANDBOX_RESULTS)}\\{RUN_SCRIPT}</Command>\n"
        "  </LogonCommand>\n"
        "</Configuration>\n"
    )


def record_exit_code(path: str) -> str:
    """A cmd.exe line that writes the last exit code to path.

    The redirection comes first: in "echo 0> file", cmd reads "0>" as a
    redirection of handle 0, and the file stays empty.
    """
    return f"> {path} echo %ERRORLEVEL%"


def run_script(exe_name: str) -> str:
    """The script the sandbox runs at logon: decode, then record the exit code."""
    return (
        "@echo off\n"
        "rem Written by packaging/sandbox_gate.py; runs inside Windows Sandbox.\n"
        f'"{SANDBOX_APP}\\{exe_name}" --decode-wav "{SANDBOX_APP}\\{TEST_WAV}" --model-dir {SANDBOX_MODEL}'
        f" --out {SANDBOX_RESULTS}\\decoded.txt > {SANDBOX_RESULTS}\\stdout.txt 2> {SANDBOX_RESULTS}\\stderr.txt\n"
        + record_exit_code(rf"{SANDBOX_RESULTS}\exit_code.txt")
        + "\n"
        # Shutting the guest down closes Windows Sandbox and discards it.
        + "shutdown /s /t 0\n"
    )


def wait_for_sandbox_to_close(wait_seconds: int = 120) -> str:
    """Wait for the Sandbox's virtual machine to exit after its shutdown.

    The VM process, not the window, is the honest signal: the VM can run on
    for about a minute after the window has gone.
    """
    vm = "vmmemWindowsSandbox"
    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        running = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {vm}"], capture_output=True, text=True)
        if vm.lower() not in running.stdout.lower():
            return "sandbox: shut itself down"
        time.sleep(2)
    return f"sandbox: still running after {wait_seconds} s; close its window yourself"


def main() -> int:
    from realtime_subtitles.app.selfcheck import write_report
    from realtime_subtitles.recognition import models

    root = Path(__file__).resolve().parents[1]
    app_dir = root / "build" / "dist" / APP_NAME
    exe_name = GATE_EXE
    if not (app_dir / exe_name).is_file():
        print(f"No build found in {app_dir}; build it first (see packaging/realtime_subtitles.spec)")
        return 1
    model_dir = models.model_dir(models.load_model_spec())
    results = root / ".tmp" / "sandbox-gate"
    shutil.rmtree(results, ignore_errors=True)
    results.mkdir(parents=True)
    (results / RUN_SCRIPT).write_text(run_script(exe_name), encoding="ascii", newline="\r\n")
    config = results / "gate.wsb"
    config.write_text(wsb_config(app_dir, model_dir, results), encoding="utf-8")
    subprocess.Popen(["WindowsSandbox.exe", str(config)])
    print("Windows Sandbox started; waiting for the exe's exit code ...", flush=True)
    code_file = results / "exit_code.txt"
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while not (code_file.is_file() and code_file.read_text(encoding="ascii").strip()):
        if time.monotonic() > deadline:
            print(f"Timed out after {TIMEOUT_SECONDS} s; see {results}")
            return 1
        time.sleep(2)
    code = code_file.read_text(encoding="ascii").strip()
    decoded = results / "decoded.txt"
    report = [f"exit code: {code}", wait_for_sandbox_to_close()]
    report.append("decoded: " + (decoded.read_text(encoding="utf-8").strip() if decoded.is_file() else "(none)"))
    errors = (results / "stderr.txt").read_text(encoding="utf-8", errors="replace").strip()
    if errors:
        report.append("stderr: " + errors)
    write_report("\n".join(report), sys.stdout)
    return 0 if code == "0" else 1


if __name__ == "__main__":
    raise SystemExit(main())
