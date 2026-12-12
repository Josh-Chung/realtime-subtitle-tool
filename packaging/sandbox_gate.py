"""Run the app in a clean Windows Sandbox (packaging-and-release.md PK5).

Writes a .wsb configuration and a run script into a results folder under the
gitignored .tmp/ (both name folders on this PC), starts Windows Sandbox,
waits for the result and for the Sandbox to shut itself down, and prints
what happened.

The build check (milestone M1): the built exe decodes the test WAV. The
sandbox has no network and no microphone; the build and the model are mapped
read-only, and the model is never copied into the build (RE5).

    .venv/Scripts/python packaging/sandbox_gate.py

The release gate (M6), with --release: the installer installs silently, the
first-run download fetches the model and checks every file (the sandbox has
the network for it), the installed app decodes the test WAV, Test my PC
fetches the test slice from the project's release and prints its report
(its shortest runs here: one pass of the slice, about 6 minutes, instead of
10 minutes -- the same steps, in a gate of practical length), the notices
are found beside the programs, and the uninstaller runs. Then it
checks that the program, the models and the test slice are gone, and that
Test my PC's results, a file in the save folder and one in the settings
folder are still there. The sandbox's own account is an administrator, so
the installer is started through runas /trustlevel:0x20000 -- Windows'
Basic User level, admin rights removed -- and checks from inside that it
has none; the report also names the uninstall entry it registered for the
current user only.

    .venv/Scripts/python packaging/sandbox_gate.py --release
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
SANDBOX_INSTALLER = r"C:\Installer"
RUN_SCRIPT = "run_gate.cmd"
INSTALL_SCRIPT = "install_as_user.cmd"  # the release gate's installer step, run without admin rights
# runas /trustlevel's Basic User: SAFER_LEVELID_NORMALUSER in winsafer.h (Windows SDK 10.0.26100.0, read
# 2026-12-12) -- the user's own token with the Administrators group for deny only
NON_ADMIN_LEVEL = "0x20000"
INSTALL_WAIT_PINGS = 600  # about 10 minutes for the silent install, one ping a second
TEST_WAV = r"_internal\test_audio\zh_en_librivox.wav"
TIMEOUT_SECONDS = 600
RELEASE_TIMEOUT_SECONDS = 3000  # the first-run download fetches 615 MB; Test my PC may take 3 runs of about 6 minutes
UNINSTALL_KEY = r"HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\RealtimeSubtitles-c22f767b-eb27-43df-ae92-05e4c2becd3b_is1"
STEPS = ("install", "download", "decode", "test_my_pc", "uninstall")
KEPT = ("program: removed", "models: removed", "test slice: removed", "test results: kept", "save folder: kept",
        "settings: kept")
GATE_MINUTES = 1  # Test my PC's run length asked in the gate; a run still plays the whole slice once (about 6 minutes)


def _mapped(host: Path, inside: str, read_only: bool) -> str:
    return (
        "    <MappedFolder>\n"
        f"      <HostFolder>{escape(str(host))}</HostFolder>\n"
        f"      <SandboxFolder>{inside}</SandboxFolder>\n"
        f"      <ReadOnly>{'true' if read_only else 'false'}</ReadOnly>\n"
        "    </MappedFolder>\n"
    )


def _logon() -> str:
    return (
        "  <LogonCommand>\n"
        f"    <Command>cmd.exe /c {escape(SANDBOX_RESULTS)}\\{RUN_SCRIPT}</Command>\n"
        "  </LogonCommand>\n"
    )


def wsb_config(app_dir: Path, model_dir: Path, results_dir: Path) -> str:
    """The Windows Sandbox configuration for one build check."""
    return (
        "<Configuration>\n"
        "  <Networking>Disable</Networking>\n"
        "  <AudioInput>Disable</AudioInput>\n"
        "  <MappedFolders>\n"
        + _mapped(app_dir, SANDBOX_APP, True)
        + _mapped(model_dir, SANDBOX_MODEL, True)
        + _mapped(results_dir, SANDBOX_RESULTS, False)
        + "  </MappedFolders>\n"
        + _logon()
        + "</Configuration>\n"
    )


def release_config(installer_dir: Path, results_dir: Path) -> str:
    """The Windows Sandbox configuration for the release gate: the network on, for the first-run download."""
    return (
        "<Configuration>\n"
        "  <AudioInput>Disable</AudioInput>\n"
        "  <MappedFolders>\n"
        + _mapped(installer_dir, SANDBOX_INSTALLER, True)
        + _mapped(results_dir, SANDBOX_RESULTS, False)
        + "  </MappedFolders>\n"
        + _logon()
        + "</Configuration>\n"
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


def install_script(installer_name: str) -> str:
    """The installer step, which runas starts as a Basic User; its first argument is the folder it runs in.

    net session works only with admin rights: its exit code, written first,
    shows from inside whether the installer had any.
    """
    return (
        "@echo off\n"
        "rem Written by packaging/sandbox_gate.py --release; runs inside Windows Sandbox, started by runas\n"
        "rem /trustlevel without admin rights, in the folder given as its first argument.\n"
        "net session > nul 2>&1\n"
        + record_exit_code('"%~1\\installer_elevated.txt"') + "\n"
        + f'"%~1\\{installer_name}" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG="%~1\\install.log"\n'
        + record_exit_code('"%~1\\install_code.txt"') + "\n"
    )


def release_script(installer_name: str) -> str:
    """The script the sandbox runs at logon for the release gate (M6)."""
    save_marker = r"%USERPROFILE%\Documents\Realtime Subtitles\kept-by-uninstall.txt"
    settings_marker = r"%APPDATA%\RealtimeSubtitles\kept-by-uninstall.txt"
    models = r"%LOCALAPPDATA%\RealtimeSubtitles\models"

    def check(path: str, label: str, there: str, gone: str) -> str:
        return f'if exist "{path}" (>> %R%\\checks.txt echo {label}: {there}) else (>> %R%\\checks.txt echo {label}: {gone})\n'

    return (
        "@echo off\n"
        "rem Written by packaging/sandbox_gate.py --release; runs inside Windows Sandbox.\n"
        f"set \"R={SANDBOX_RESULTS}\"\n"
        'set "APP=%LOCALAPPDATA%\\Programs\\Realtime Subtitles"\n'
        "rem Whether this account runs elevated: net session works only then.\n"
        "net session > nul 2>&1\n"
        + record_exit_code(r"%R%\elevated.txt") + "\n"
        "rem The installer runs as a Basic User (no admin rights), from a folder the user owns: such a user may\n"
        "rem not be let into the mapped folders. runas does not wait, so this script waits for the exit code.\n"
        'set "W=%TEMP%\\rts-gate"\n'
        'mkdir "%W%"\n'
        f'copy /y "{SANDBOX_INSTALLER}\\{installer_name}" "%W%\\" > nul\n'
        f'copy /y "%R%\\{INSTALL_SCRIPT}" "%W%\\" > nul\n'
        f'runas /trustlevel:{NON_ADMIN_LEVEL} "cmd.exe /c %W%\\{INSTALL_SCRIPT} %W%"\n'
        + record_exit_code(r"%R%\runas_code.txt") + "\n"
        "set /a WAITED=0\n"
        ":installing\n"
        'if exist "%W%\\install_code.txt" goto installed\n'
        f"if %WAITED% geq {INSTALL_WAIT_PINGS} goto installed\n"
        "ping -n 2 127.0.0.1 > nul\n"
        "set /a WAITED+=1\n"
        "goto installing\n"
        ":installed\n"
        + "".join(f'copy /y "%W%\\{name}" "%R%\\" > nul 2>&1\n'
                  for name in ("install_code.txt", "installer_elevated.txt", "install.log"))
        + f'reg query "{UNINSTALL_KEY}" /v InstallLocation > %R%\\uninstall_key.txt 2>&1\n'
        "rem The user's own files: a saved transcript and the settings folder; uninstalling keeps both.\n"
        'mkdir "%USERPROFILE%\\Documents\\Realtime Subtitles"\n'
        f'> "{save_marker}" echo the user\'s file\n'
        'mkdir "%APPDATA%\\RealtimeSubtitles"\n'
        f'> "{settings_marker}" echo the user\'s file\n'
        '"%APP%\\RealtimeSubtitles-cli.exe" --download-model > %R%\\download.txt 2>&1\n'
        + record_exit_code(r"%R%\download_code.txt") + "\n"
        '"%APP%\\RealtimeSubtitles-cli.exe" --decode-wav "%APP%\\' + TEST_WAV + '"'
        " --out %R%\\decoded.txt > %R%\\stdout.txt 2> %R%\\stderr.txt\n"
        + record_exit_code(r"%R%\decode_code.txt") + "\n"
        + f'"%APP%\\RealtimeSubtitles-cli.exe" --test-my-pc --minutes {GATE_MINUTES} > %R%\\test_my_pc.txt 2>&1\n'
        + record_exit_code(r"%R%\test_my_pc_code.txt") + "\n"
        + 'if exist "%APP%\\THIRD-PARTY-NOTICES.txt" (> %R%\\notices.txt echo present) else (> %R%\\notices.txt echo missing)\n'
        + f'if exist "{models}\\x-asr-zh-en-480ms\\encoder-480ms.onnx" (> %R%\\models_before.txt echo present)'
        " else (> %R%\\models_before.txt echo missing)\n"
        + '"%APP%\\unins000.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG="%R%\\uninstall.log"\n'
        + record_exit_code(r"%R%\uninstall_code.txt") + "\n"
        "rem The uninstaller's exit code can come while its copy still works: wait for the program folder to go.\n"
        "set /a WAITED=0\n"
        ":wait\n"
        'if not exist "%APP%" goto checks\n'
        "if %WAITED% geq 120 goto checks\n"
        "ping -n 2 127.0.0.1 > nul\n"
        "set /a WAITED+=1\n"
        "goto wait\n"
        ":checks\n"
        + check("%APP%", "program", "still there", "removed")
        + check(models, "models", "still there", "removed")
        + check(r"%LOCALAPPDATA%\RealtimeSubtitles\test-sets", "test slice", "still there", "removed")
        + check(r"%LOCALAPPDATA%\RealtimeSubtitles\pc-test", "test results", "kept", "gone")
        + check(save_marker, "save folder", "kept", "gone")
        + check(settings_marker, "settings", "kept", "gone")
        + "> %R%\\done.txt echo done\n"
        "shutdown /s /t 0\n"
    )


def release_verdict(results: Path) -> tuple[str, bool]:
    """The release gate's report from the files the sandbox wrote, and whether every step passed."""

    def read(name: str) -> str:
        path = results / name
        return path.read_text(encoding="utf-8", errors="replace").strip() if path.is_file() else "(none)"

    codes = {step: read(f"{step}_code.txt") for step in STEPS}
    checks = read("checks.txt").splitlines()
    key = read("uninstall_key.txt")
    per_user = "InstallLocation" in key and "\\AppData\\Local\\Programs\\" in key
    as_admin = read("installer_elevated.txt")  # net session's exit code inside the installer step: 0 only with admin rights
    no_admin = as_admin not in ("0", "(none)")
    passed = (all(code == "0" for code in codes.values()) and read("models_before.txt") == "present"
              and read("notices.txt") == "present" and sorted(checks) == sorted(KEPT) and per_user and no_admin)
    printed = read("test_my_pc.txt").splitlines()
    report = [line for line in printed if line.startswith(("Run 1,", "Run 2,", "Run 3,", "Accuracy", "Recommendation"))]
    report = report or printed[-1:]  # a test that failed: what it said last
    lines = [f"{step}: exit code {codes[step]}" for step in STEPS]
    lines += [f"sandbox account elevated: {'yes' if read('elevated.txt') == '0' else 'no'}",
              f"installer without admin rights: {'yes' if no_admin else 'no'} -- started by runas "
              f"/trustlevel:{NON_ADMIN_LEVEL} (Basic User), runas exit code {read('runas_code.txt')}; inside, net session "
              f"exit code {as_admin} (0 would mean admin rights)",
              f"registered for the current user only (HKCU): {'yes' if per_user else 'no'} -- {key}",
              f"models after the download: {read('models_before.txt')}",
              "download: " + (read("download.txt").splitlines() or [""])[-1],
              "decoded: " + read("decoded.txt"), *[f"test my pc: {line}" for line in report],
              f"notices: {read('notices.txt')}", *checks]
    errors = read("stderr.txt")
    if errors not in ("", "(none)"):
        lines.append("stderr: " + errors)
    return "\n".join(lines), passed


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


def wait_for(path: Path, seconds: int) -> bool:
    """Whether the sandbox wrote something into path before the time ran out."""
    deadline = time.monotonic() + seconds
    while not (path.is_file() and path.read_text(encoding="ascii", errors="replace").strip()):
        if time.monotonic() > deadline:
            return False
        time.sleep(2)
    return True


def main_release() -> int:
    """--release: install, first-run download, decode, Test my PC, uninstall, in a clean sandbox (M6)."""
    import make_installer
    from realtime_subtitles.app.selfcheck import write_report

    root = Path(__file__).resolve().parents[1]
    installer = make_installer.installer_path(make_installer.version())
    if not installer.is_file():
        print(f"No installer found at {installer}; build it first (packaging/make_installer.py)")
        return 1
    results = root / ".tmp" / "sandbox-gate-release"
    shutil.rmtree(results, ignore_errors=True)
    results.mkdir(parents=True)
    (results / RUN_SCRIPT).write_text(release_script(installer.name), encoding="ascii", newline="\r\n")
    (results / INSTALL_SCRIPT).write_text(install_script(installer.name), encoding="ascii", newline="\r\n")
    config = results / "release.wsb"
    config.write_text(release_config(installer.parent, results), encoding="utf-8")
    subprocess.Popen(["WindowsSandbox.exe", str(config)])
    print("Windows Sandbox started: install, download (615 MB), decode, Test my PC, uninstall ...", flush=True)
    if not wait_for(results / "done.txt", RELEASE_TIMEOUT_SECONDS):
        print(f"Timed out after {RELEASE_TIMEOUT_SECONDS} s; see {results}")
        return 1
    report, passed = release_verdict(results)
    write_report(report + "\n" + wait_for_sandbox_to_close(), sys.stdout)
    return 0 if passed else 1


def main() -> int:
    if "--release" in sys.argv[1:]:
        return main_release()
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
