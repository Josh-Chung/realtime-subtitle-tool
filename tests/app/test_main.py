"""The command line: --decode-wav (the clean-sandbox test, PK5)."""

import os
from pathlib import Path

import pytest

from realtime_subtitles.app import main
from realtime_subtitles.recognition import models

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


@needs_model
def test_the_test_wav_decodes_both_languages(tmp_path):
    out = tmp_path / "decoded.txt"
    assert main.main(["--decode-wav", str(FIXTURE), "--model-dir", str(MODEL_DIR), "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "许多梦" in text
    assert "seven years ago" in text.lower()
