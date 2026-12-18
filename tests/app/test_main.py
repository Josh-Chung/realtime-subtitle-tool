"""The command line: --decode-wav (the clean-sandbox test, PK5)."""

import os
import sys
from pathlib import Path

import pytest

from realtime_subtitles.app import main
from realtime_subtitles.infra.wording import ENGLISH, TRADITIONAL, language
from realtime_subtitles.recognition import models
from tests.recognition.test_models import tiny_model

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "zh_en_librivox.wav"
MODEL_DIR = Path(os.environ.get("RTS_MODEL_DIR") or models.model_dir(models.load_model_spec()))
needs_model = pytest.mark.skipif(not MODEL_DIR.is_dir(), reason=f"model not downloaded: {MODEL_DIR}")


def test_a_missing_wav_exits_non_zero_and_names_the_file(tmp_path, capsys):
    missing = tmp_path / "missing.wav"
    assert main.main(["--decode-wav", str(missing), "--model-dir", str(tmp_path)]) != 0
    assert "missing.wav" in capsys.readouterr().err


def test_a_missing_model_exits_non_zero_and_names_the_folder(tmp_path, capsys):
    absent = tmp_path / "no-model-here"
    assert main.main(["--decode-wav", str(FIXTURE), "--model-dir", str(absent)]) != 0
    assert "no-model-here" in capsys.readouterr().err


def test_a_changed_model_file_is_refused_before_decoding(tmp_path, monkeypatch, capsys):
    spec = tiny_model(tmp_path)
    (tmp_path / "joiner.bin").write_bytes(b"joX")
    monkeypatch.setattr(models, "load_model_spec", lambda key=None: spec)
    assert main.main(["--decode-wav", str(FIXTURE), "--model-dir", str(tmp_path)]) != 0
    assert "joiner.bin: SHA-256 does not match its pin" in capsys.readouterr().err


@needs_model
def test_the_test_wav_decodes_both_languages(tmp_path):
    out = tmp_path / "decoded.txt"
    assert main.main(["--decode-wav", str(FIXTURE), "--model-dir", str(MODEL_DIR), "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "许多梦" in text
    assert "seven years ago" in text.lower()


def test_session_runs_a_live_session_and_no_text_hides_the_lines(monkeypatch, capsys):
    from realtime_subtitles.app import main as app_main

    calls = []

    def fake_live_command(seconds, show_text, out, **choice):
        calls.append((seconds, show_text))
        return "Session of 2 s: 0 PC audio lines", 0

    monkeypatch.setattr(app_main, "live_command", fake_live_command)
    assert app_main.main(["--session", "2", "--no-text"]) == 0
    assert app_main.main(["--session", "5"]) == 0
    assert calls == [(2.0, False), (5.0, True)]
    assert "Session of 2 s" in capsys.readouterr().out


def test_with_no_console_output_goes_nowhere_instead_of_failing(monkeypatch):
    """The windowed app has no console: Python then sets sys.stdout and sys.stderr to None (M6)."""
    import sys

    from realtime_subtitles.app.main import give_output_a_place

    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    give_output_a_place()
    sys.stdout.write("a report\n")
    sys.stderr.write("a problem\n")
    sys.stdout.flush()
    sys.stderr.flush()


def test_with_a_console_output_stays_where_it_is(monkeypatch, capsys):
    import sys

    from realtime_subtitles.app.main import give_output_a_place

    before = (sys.stdout, sys.stderr)
    give_output_a_place()
    assert (sys.stdout, sys.stderr) == before


def test_download_model_runs_the_first_run_download_into_the_chosen_folder(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(main.model_download, "download_command", lambda folder=None: calls.append(folder) or 7)
    assert main.main(["--download-model"]) == 7 and calls == [None]
    assert main.main(["--download-model", "--model-dir", str(tmp_path)]) == 7 and calls[-1] == tmp_path


def test_test_my_pc_runs_the_check_with_its_minutes_and_its_report_file(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(main.test_my_pc_command, "command",
                        lambda out, minutes=10, report=None: calls.append((minutes, report)) or 0)
    assert main.main(["--test-my-pc"]) == 0 and calls == [(10, None)]
    assert main.main(["--test-my-pc", "--minutes", "1", "--report", str(tmp_path / "r.json")]) == 0
    assert calls[-1] == (1.0, tmp_path / "r.json")


def test_restart_now_opens_the_app_again_only_once_it_has_finished(monkeypatch, tmp_path):
    from realtime_subtitles.app import gui

    started = []
    monkeypatch.setattr(main.subprocess, "Popen", lambda command, **options: started.append(command))
    monkeypatch.setattr(gui, "run_app", lambda: 0)
    assert main.main([]) == 0 and started == []  # an ordinary Quit opens nothing
    monkeypatch.setattr(gui, "run_app", lambda: gui.RESTART)
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert main.main([]) == 0 and started == [[sys.executable, "-m", "realtime_subtitles.app.main"]]
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "RealtimeSubtitles.exe"))
    assert main.main([]) == 0 and started[-1] == [str(tmp_path / "RealtimeSubtitles.exe")]  # the installed exe


def test_test_my_pc_speaks_the_language_its_window_gives_it(monkeypatch):
    spoken = []
    monkeypatch.setattr(main.test_my_pc_command, "command", lambda out, minutes=10, report=None: spoken.append(language()) or 0)
    assert main.main(["--test-my-pc"]) == 0 and main.main(["--test-my-pc", "--language", TRADITIONAL]) == 0
    assert spoken == [ENGLISH, TRADITIONAL]  # a console run without it stays English
