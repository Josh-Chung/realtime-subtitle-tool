"""The clean-sandbox harness (packaging-and-release.md PK5, milestone M1 gate)."""

import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import sandbox_gate

APP = Path(r"D:\build\dist\RealtimeSubtitles")
MODEL = Path(r"D:\models\x-asr & co")  # "&" must survive as XML
RESULTS = Path(r"D:\results")


def mapped(config):
    root = ET.fromstring(config)
    return {
        folder.findtext("SandboxFolder"): (folder.findtext("HostFolder"), folder.findtext("ReadOnly"))
        for folder in root.iter("MappedFolder")
    }, root


def test_the_build_and_the_model_are_mapped_read_only_and_results_writable():
    folders, _ = mapped(sandbox_gate.wsb_config(APP, MODEL, RESULTS))
    assert folders[sandbox_gate.SANDBOX_APP] == (str(APP), "true")
    assert folders[sandbox_gate.SANDBOX_MODEL] == (str(MODEL), "true")
    assert folders[sandbox_gate.SANDBOX_RESULTS] == (str(RESULTS), "false")


def test_the_sandbox_has_no_network_and_runs_the_gate_script_at_logon():
    _, root = mapped(sandbox_gate.wsb_config(APP, MODEL, RESULTS))
    assert root.findtext("Networking") == "Disable"
    assert sandbox_gate.SANDBOX_RESULTS + "\\" + sandbox_gate.RUN_SCRIPT in root.findtext("LogonCommand/Command")


@pytest.mark.parametrize("code", [0, 3])
def test_the_exit_code_line_really_writes_the_code_in_cmd(tmp_path, code):
    # In cmd.exe, "echo 0> file" redirects handle 0 and writes nothing.
    record = tmp_path / "exit_code.txt"
    script = tmp_path / "probe.cmd"
    script.write_text(f"@echo off\ncmd /c exit {code}\n{sandbox_gate.record_exit_code(str(record))}\n", newline="\r\n")
    subprocess.run(["cmd.exe", "/c", str(script)], check=True)
    assert record.read_text().strip() == str(code)


def test_the_run_script_decodes_the_bundled_wav_and_records_the_exit_code():
    script = sandbox_gate.run_script("RealtimeSubtitles.exe")
    decode_line = next(line for line in script.splitlines() if "--decode-wav" in line)
    assert "_internal\\test_audio\\zh_en_librivox.wav" in decode_line
    assert f"--model-dir {sandbox_gate.SANDBOX_MODEL}" in decode_line
    assert script.index("--decode-wav") < script.index("%ERRORLEVEL%")


def test_the_sandbox_shuts_itself_down_after_recording_the_exit_code():
    lines = sandbox_gate.run_script("RealtimeSubtitles.exe").splitlines()
    assert lines[-1] == "shutdown /s /t 0"
    assert "%ERRORLEVEL%" in lines[-2]


# --- the release gate (M6): install, first-run download, decode, uninstall ---

INSTALLERS = Path(r"D:\build\installer")
SETUP = "RealtimeSubtitles-Setup-0.1.0.exe"


def test_the_release_sandbox_has_the_network_for_the_download_but_no_microphone():
    folders, root = mapped(sandbox_gate.release_config(INSTALLERS, RESULTS))
    assert root.find("Networking") is None  # the Sandbox's default: on
    assert root.findtext("AudioInput") == "Disable"
    assert folders == {sandbox_gate.SANDBOX_INSTALLER: (str(INSTALLERS), "true"),
                       sandbox_gate.SANDBOX_RESULTS: (str(RESULTS), "false")}
    assert sandbox_gate.SANDBOX_RESULTS + "\\" + sandbox_gate.RUN_SCRIPT in root.findtext("LogonCommand/Command")


def test_the_release_script_installs_downloads_decodes_then_uninstalls_in_that_order():
    script = sandbox_gate.release_script(SETUP)
    steps = [f"{sandbox_gate.SANDBOX_INSTALLER}\\{SETUP}\" /VERYSILENT", "--download-model", "--decode-wav", "--test-my-pc",
             "unins000.exe\" /VERYSILENT"]
    places = [script.index(step) for step in steps]
    assert places == sorted(places)
    for step in ("install", "download", "decode", "test_my_pc", "uninstall"):
        assert sandbox_gate.record_exit_code(rf"%R%\{step}_code.txt") in script


def test_the_release_script_plants_the_user_s_files_before_uninstalling_and_checks_them_after():
    script = sandbox_gate.release_script(SETUP)
    for marker in (r"%USERPROFILE%\Documents\Realtime Subtitles\kept-by-uninstall.txt",
                   r"%APPDATA%\RealtimeSubtitles\kept-by-uninstall.txt"):
        assert script.index(f'> "{marker}"') < script.index("unins000.exe") < script.index(f'if exist "{marker}"')
    assert script.index(":checks") > script.index("unins000.exe")  # it waits for the program folder to go first
    assert script.splitlines()[-1] == "shutdown /s /t 0"


def write_results(folder, **files):
    folder.mkdir(exist_ok=True)
    defaults = {"install_code.txt": "0", "download_code.txt": "0", "decode_code.txt": "0", "test_my_pc_code.txt": "0",
                "uninstall_code.txt": "0", "elevated.txt": "0", "models_before.txt": "present", "notices.txt": "present",
                "test_my_pc.txt": "Run 1 of up to 3: 2 threads, both sources, 1 minutes ...\n  0:10 of 1:00\n\n"
                                  "Model: X-ASR\nRun 1, 2 threads, both sources: real-time factor 0.31 PC audio, "
                                  "0.32 microphone -- keeps up\nAccuracy on the public test slice: 10.2% mixed error rate\n\n"
                                  "Recommendation: This PC keeps up with the default settings: 2 threads, both sources.",
                "uninstall_key.txt": r"InstallLocation    REG_SZ    C:\Users\WDAGUtilityAccount\AppData\Local\Programs\Realtime Subtitles\\",
                "checks.txt": "program: removed\nmodels: removed\ntest slice: removed\ntest results: kept\n"
                              "save folder: kept\nsettings: kept",
                "decoded.txt": "Four score and seven years ago", "download.txt": "Done: every file matches its SHA-256 pin."}
    for name, text in {**defaults, **files}.items():
        (folder / name).write_text(text, encoding="utf-8")


def test_a_release_run_that_did_every_step_passes(tmp_path):
    write_results(tmp_path)
    report, passed = sandbox_gate.release_verdict(tmp_path)
    assert passed
    assert "Run 1, 2 threads, both sources: real-time factor 0.31" in report  # the O-check quotes the real-time factor
    assert "Recommendation: This PC keeps up" in report and "notices: present" in report
    assert "decoded: Four score and seven years ago" in report and "save folder: kept" in report


@pytest.mark.parametrize("files", [
    {"download_code.txt": "1"},
    {"test_my_pc_code.txt": "1"},
    {"notices.txt": "missing"},
    {"checks.txt": "program: removed\nmodels: removed\ntest slice: still there\ntest results: kept\nsave folder: kept\nsettings: kept"},
    {"uninstall_code.txt": "1"},
    {"models_before.txt": "missing"},
    {"checks.txt": "program: removed\nmodels: still there\nsave folder: kept\nsettings: kept"},
    {"checks.txt": "program: removed\nmodels: removed\nsave folder: gone\nsettings: kept"},
    {"uninstall_key.txt": "ERROR: The system was unable to find the specified registry key or value."},
])
def test_a_release_run_missing_any_step_fails(tmp_path, files):
    write_results(tmp_path, **files)
    assert not sandbox_gate.release_verdict(tmp_path)[1]


def test_a_release_run_says_whether_the_sandbox_account_was_elevated(tmp_path):
    write_results(tmp_path, **{"elevated.txt": "2"})
    assert "sandbox account elevated: no" in sandbox_gate.release_verdict(tmp_path)[0]


def test_a_release_run_whose_download_printed_nothing_is_reported_not_crashed(tmp_path):
    write_results(tmp_path, **{"download.txt": "", "download_code.txt": "1"})
    report, passed = sandbox_gate.release_verdict(tmp_path)
    assert not passed and "download: exit code 1" in report


def test_the_gate_looks_up_the_uninstall_entry_the_installer_registers():
    # Inno Setup names the entry after AppId with "_is1" added (its help, topic_setup_appid).
    iss = (Path(__file__).resolve().parents[2] / "packaging" / "realtime_subtitles.iss").read_text(encoding="utf-8")
    app_id = next(line.split("=", 1)[1] for line in iss.splitlines() if line.startswith("AppId="))
    assert sandbox_gate.UNINSTALL_KEY.endswith("\\" + app_id + "_is1")
