"""The PC-test candidates behind the one engine interface (RE1, RE3)."""

import os
import wave
from pathlib import Path

import numpy as np
import pytest

from realtime_subtitles.audio.convert import Resampler
from realtime_subtitles.recognition import models
from realtime_subtitles.recognition.engine import FINAL, PARTIAL, PC_AUDIO
from realtime_subtitles.recognition.sherpa_engine import create_engine, language_of

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "zh_en_librivox.wav"


def downloaded(*keys):
    missing = [key for key in keys if models.check_files(models.load_model_spec(key), models.model_dir(models.load_model_spec(key)))]
    return pytest.mark.skipif(bool(missing), reason=f"not downloaded or not intact: {missing}")


def decode_fixture(engine):
    with wave.open(str(FIXTURE), "rb") as wav:
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(np.float32) / 32768
        resampler = Resampler(wav.getframerate())
    audio = np.concatenate([resampler.process(samples), resampler.flush()])
    events = []
    for offset in range(0, len(audio), 7680):
        events += engine.accept(audio[offset : offset + 7680])
    return events + engine.finish()


def test_sense_voice_language_tags_become_language_codes():
    assert [language_of(tag) for tag in ("<|zh|>", "<|en|>", "<|nospeech|>", "")] == ["zh", "en", "", ""]


@downloaded("zipformer-bilingual-zh-en-2023-02-20", "ct-transformer-punct-zh-en-int8")
def test_candidate_2_decodes_both_languages_and_punctuates_its_finals():
    # Accuracy is the PC test's job: on 2026-12-09 this model dropped "Four
    # score and seven years ago" right after the switch from Chinese.
    events = decode_fixture(create_engine("zipformer-bilingual-zh-en-2023-02-20", PC_AUDIO))
    text = " ".join(event.text for event in events if event.kind == FINAL)
    assert "梦" in text and "new nation" in text.lower()
    assert any(mark in text for mark in "，。,.?？")
    assert any(event.kind == PARTIAL for event in events)


@downloaded("sense-voice-small-2024-07-17", "silero-vad")
def test_candidate_3_decodes_phrase_by_phrase_with_a_language_per_phrase():
    events = decode_fixture(create_engine("sense-voice-small-2024-07-17", PC_AUDIO))
    finals = [event for event in events if event.kind == FINAL]
    assert "梦" in " ".join(e.text for e in finals) and "seven years" in " ".join(e.text for e in finals).lower()
    assert {"zh", "en"} <= {event.language for event in finals}
    assert all(0 <= event.start < event.end <= 12.5 for event in finals)
