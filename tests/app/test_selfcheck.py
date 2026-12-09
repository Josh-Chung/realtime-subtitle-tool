"""Start-up self-check (phase-2-execution.md Step 1).

The checks are pure functions over plain data, so they run without audio
hardware; the real device listing is exercised by running the self-check on
the PC (an O-check).
"""

import io

from realtime_subtitles.app import selfcheck
from realtime_subtitles.audio.devices import AudioDevice

SPEAKERS_LOOPBACK = AudioDevice("Speakers (Interface) [Loopback]", "loopback", 2, 48000, True, 1)
HDMI_LOOPBACK = AudioDevice("Monitor (HDMI) [Loopback]", "loopback", 2, 48000, False, 2)
INTERFACE_IN = AudioDevice("Analogue 1 + 2 (Interface)", "input", 2, 48000, True, 3)
LAPTOP_MIC = AudioDevice("Microphone Array (Laptop)", "input", 2, 48000, False, 4)


def test_python_312_passes():
    result = selfcheck.check_python((3, 12, 10))
    assert result.status == selfcheck.PASS
    assert "3.12.10" in result.detail


def test_python_311_fails_and_names_the_fix():
    result = selfcheck.check_python((3, 11, 5))
    assert result.status == selfcheck.FAIL
    assert "3.11.5" in result.detail
    assert "3.12" in result.fix


def test_pc_audio_passes_with_the_default_loopback_device():
    result = selfcheck.check_pc_audio([HDMI_LOOPBACK, SPEAKERS_LOOPBACK, INTERFACE_IN])
    assert result.status == selfcheck.PASS
    assert "Speakers (Interface)" in result.detail


def test_pc_audio_fails_without_a_loopback_device():
    result = selfcheck.check_pc_audio([INTERFACE_IN])
    assert result.status == selfcheck.FAIL
    assert result.fix


def test_microphone_names_the_default_device_and_its_inputs():
    result = selfcheck.check_microphone([LAPTOP_MIC, INTERFACE_IN, SPEAKERS_LOOPBACK])
    assert result.status == selfcheck.PASS
    assert "Analogue 1 + 2 (Interface)" in result.detail
    assert "2 channels (Input 1, Input 2)" in result.detail


def test_microphone_fails_without_a_recording_device():
    result = selfcheck.check_microphone([SPEAKERS_LOOPBACK])
    assert result.status == selfcheck.FAIL
    assert result.fix


def test_device_listing_error_is_reported_not_raised():
    result = selfcheck.device_listing_failed(OSError("host API unavailable"))
    assert result.status == selfcheck.FAIL
    assert "OSError" in result.detail


def test_disk_passes_above_the_floor():
    result = selfcheck.check_disk(15_000_000_000, "C:")
    assert result.status == selfcheck.PASS
    assert "15.0 GB free on C:" in result.detail


def test_disk_fails_below_the_floor():
    result = selfcheck.check_disk(selfcheck.MIN_FREE_BYTES - 1, "C:")
    assert result.status == selfcheck.FAIL
    assert "C:" in result.fix


def test_skipped_check_names_its_reason():
    result = selfcheck.skipped("Translator key", "arrives with translation (milestone M4)")
    assert result.status == selfcheck.SKIP
    assert "M4" in result.detail


def test_exit_code_fails_only_on_a_failed_check():
    passed = selfcheck.check_python((3, 12, 10))
    skipped = selfcheck.skipped("Network", "arrives with the model manifest (milestone M1)")
    failed = selfcheck.check_python((3, 11, 5))
    assert selfcheck.exit_code([passed, skipped]) == 0
    assert selfcheck.exit_code([passed, skipped, failed]) == 1


def test_report_prints_every_check_and_the_fix_for_a_failure():
    report = selfcheck.format_report([selfcheck.check_python((3, 11, 5)), selfcheck.check_disk(15_000_000_000, "C:")])
    assert "FAIL  Python: Python 3.11.5" in report
    assert "Fix: Install Python 3.12" in report
    assert "PASS  Disk space: 15.0 GB free on C:" in report


def test_report_survives_an_output_that_cannot_show_chinese():
    # English-language Windows sends piped output as cp1252, which has no
    # Chinese characters; a Chinese device name must not crash the report.
    stream = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    selfcheck.write_report("PASS  PC audio: 扬声器 (Interface)", stream)
    stream.flush()
    assert b"PASS  PC audio: ??? (Interface)" in stream.buffer.getvalue()


def test_missing_audio_library_names_the_install_fix():
    result = selfcheck.device_listing_failed(ModuleNotFoundError("No module named 'pyaudiowpatch'"))
    assert result.status == selfcheck.FAIL
    assert "requirements" in result.fix
