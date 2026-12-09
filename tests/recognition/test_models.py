"""The model list is configuration, read from models.toml (RE1, RE5)."""

import re

import pytest

from realtime_subtitles.recognition import models


def test_the_default_model_is_x_asr_480_ms_with_its_four_files():
    spec = models.load_model_spec()
    assert spec.key == "x-asr-zh-en-480ms"
    assert spec.license == "Apache-2.0"
    assert sorted(file.role for file in spec.files) == ["decoder", "encoder", "joiner", "tokens"]


def test_every_model_file_is_pinned_with_its_size_and_sha256():
    for file in models.load_model_spec().files:
        assert file.size > 0
        assert re.fullmatch(r"[0-9a-f]{64}", file.sha256), file.local_name


def test_an_unknown_model_is_refused_by_name():
    with pytest.raises(KeyError, match="no-such-model"):
        models.load_model_spec("no-such-model")


def test_model_files_are_found_in_the_users_models_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert models.model_dir(models.load_model_spec()) == tmp_path / "RealtimeSubtitles" / "models" / "x-asr-zh-en-480ms"
