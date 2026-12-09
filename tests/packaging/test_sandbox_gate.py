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
