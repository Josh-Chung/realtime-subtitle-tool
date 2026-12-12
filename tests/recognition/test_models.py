"""The model list is configuration, read from models.toml (RE1, RE5)."""

import hashlib
import re
from dataclasses import replace

import pytest

from realtime_subtitles.recognition import models


def test_the_default_model_is_x_asr_480_ms_with_its_four_files():
    spec = models.load_model_spec()
    assert spec.key == "x-asr-zh-en-480ms"
    assert spec.license == "Apache-2.0"
    assert sorted(file.role for file in spec.files) == ["decoder", "encoder", "joiner", "tokens"]


def test_every_file_of_every_model_is_pinned_with_its_size_and_sha256():
    for key in models.model_keys():
        for file in models.load_model_spec(key).files:
            assert file.size > 0, (key, file.local_name)
            assert re.fullmatch(r"[0-9a-f]{64}", file.sha256), (key, file.local_name)


def test_the_pc_test_shortlist_is_the_three_re3_candidates_default_first():
    assert models.shortlist() == ["x-asr-zh-en-480ms", "zipformer-bilingual-zh-en-2023-02-20", "sense-voice-small-2024-07-17"]


def test_candidates_name_the_helper_models_they_need():
    zipformer = models.load_model_spec("zipformer-bilingual-zh-en-2023-02-20")
    sense_voice = models.load_model_spec("sense-voice-small-2024-07-17")
    assert (zipformer.kind, zipformer.punctuation) == ("transducer", "ct-transformer-punct-zh-en-int8")
    assert (sense_voice.kind, sense_voice.vad) == ("sense_voice", "silero-vad")
    assert models.load_model_spec("silero-vad").kind == "vad"
    assert models.load_model_spec("ct-transformer-punct-zh-en-int8").kind == "punctuation"


def test_an_unknown_model_is_refused_by_name():
    with pytest.raises(KeyError, match="no-such-model"):
        models.load_model_spec("no-such-model")


def test_model_files_are_found_in_the_users_models_folder(monkeypatch, tmp_path):
    monkeypatch.delenv("RTS_DATA_DIR", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert models.model_dir(models.load_model_spec()) == tmp_path / "RealtimeSubtitles" / "models" / "x-asr-zh-en-480ms"


def test_model_files_follow_the_data_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("RTS_DATA_DIR", str(tmp_path))
    assert models.model_dir(models.load_model_spec()) == tmp_path / "models" / "x-asr-zh-en-480ms"


def tiny_model(folder):
    """The default model's entry with four 3-byte files, pinned like the real ones."""
    files = []
    for role in ("encoder", "decoder", "joiner", "tokens"):
        data = role[:3].encode()
        (folder / f"{role}.bin").write_bytes(data)
        files.append(models.ModelFile(role, f"remote/{role}", f"{role}.bin", len(data), hashlib.sha256(data).hexdigest()))
    return replace(models.load_model_spec(), files=tuple(files))


def test_intact_model_files_pass_their_check(tmp_path):
    assert models.check_files(tiny_model(tmp_path), tmp_path) == []


def test_a_model_file_with_one_byte_changed_is_refused(tmp_path):
    spec = tiny_model(tmp_path)
    (tmp_path / "encoder.bin").write_bytes(b"enX")
    assert models.check_files(spec, tmp_path) == ["encoder.bin: SHA-256 does not match its pin"]


def test_a_missing_or_cut_short_file_is_named(tmp_path):
    spec = tiny_model(tmp_path)
    (tmp_path / "decoder.bin").unlink()
    (tmp_path / "joiner.bin").write_bytes(b"jo")
    assert models.check_files(spec, tmp_path) == ["decoder.bin: missing", "joiner.bin: 2 bytes, expected 3"]


def test_the_default_model_downloads_from_hugging_face_at_its_pinned_revision():
    spec = models.load_model_spec()
    files = models.download_files(spec)
    assert [file.name for file in files] == [file.local_name for file in spec.files]
    assert files[0].url == ("https://huggingface.co/GilgameshWind/X-ASR-zh-en/resolve/"
                            "689ff18c584d29910da37b6fe904db0c1489c9d1/deployment/models/chunk-480ms-model/encoder-480ms.onnx")
    assert [(file.size, file.sha256) for file in files] == [(file.size, file.sha256) for file in spec.files]


def test_a_model_published_as_a_single_release_file_downloads_from_that_file():
    (file,) = models.download_files(models.load_model_spec("silero-vad"))
    assert file.url == "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx"


def test_a_model_inside_an_archive_is_refused_by_name_rather_than_fetched_wrongly():
    with pytest.raises(ValueError, match="archive"):
        models.download_files(models.load_model_spec("ct-transformer-punct-zh-en-int8"))
