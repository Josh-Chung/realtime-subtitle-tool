"""The public test slice: mixed-language clips, the same every time (RE4)."""

import numpy as np

from realtime_subtitles.pctest.test_set import Clip, choose_clips, join_clips


def clip(clip_id, language, seconds):
    return Clip(clip_id, language, f"text of {clip_id}", np.ones(int(16000 * seconds), dtype=np.float32))


def test_only_mixed_clips_are_chosen_spread_evenly_over_the_whole_set():
    clips = [clip(name, "mixed", 1) for name in "jihgfedcba"] + [clip("x", "zh", 9)]
    assert [c.clip_id for c in choose_clips(clips, seconds=5)] == ["a", "c", "e", "g", "i"]


def test_a_slice_longer_than_the_set_takes_every_mixed_clip():
    assert [c.clip_id for c in choose_clips([clip("b", "mixed", 1), clip("a", "mixed", 1)], seconds=60)] == ["a", "b"]


def test_clips_are_joined_with_a_second_of_silence_and_their_times_kept():
    audio, spans = join_clips([clip("a", "mixed", 2), clip("b", "mixed", 3)], gap_seconds=1.0)
    assert len(audio) == 16000 * (2 + 1 + 3 + 1)
    assert spans == [("a", 0.0, 2.0), ("b", 3.0, 6.0)]
    assert not audio[32000:48000].any()


# --- the slice as Test my PC downloads it (RE6) ---

import re
import wave

from realtime_subtitles.pctest import test_set

REPOSITORY_RELEASES = "https://github.com/Josh-Chung/realtime-subtitle-tool/releases/download/"


def test_the_slice_is_pinned_with_its_credit_and_comes_from_the_project_s_own_release():
    manifest = test_set.load_slice()
    assert manifest["license"] == "CC BY-SA 4.0" and manifest["release"].startswith(REPOSITORY_RELEASES)
    files = test_set.slice_files()
    assert [file.name for file in files] == ["ascend-slice.wav", "references.tsv", "CREDIT.md"]  # the credit travels with it
    for file in files:
        assert file.url == manifest["release"] + file.name
        assert file.size > 0 and re.fullmatch(r"[0-9a-f]{64}", file.sha256)


def test_the_slice_lives_in_the_data_folder_s_test_sets(monkeypatch, tmp_path):
    monkeypatch.setenv("RTS_DATA_DIR", str(tmp_path))
    assert test_set.slice_dir() == tmp_path / "test-sets" / "ascend-slice"


def test_the_slice_s_reference_is_its_transcripts_in_order(tmp_path):
    (tmp_path / "references.tsv").write_text("a\t0.00\t1.00\t你好 hello\nb\t2.00\t3.00\tsecond line\n", encoding="utf-8")
    assert test_set.slice_reference(tmp_path) == "你好 hello\nsecond line"


def test_a_wav_at_any_rate_and_channel_count_is_read_as_16_khz_mono(tmp_path):
    path = tmp_path / "stereo-48k.wav"
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(48000)
        wav.writeframes(np.zeros(48000 * 2, dtype="<i2").tobytes())  # one second
    samples = test_set.read_wav_16k(path)
    assert samples.dtype == np.float32 and abs(len(samples) - 16000) < 50
