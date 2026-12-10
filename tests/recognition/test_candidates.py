"""The PC-test candidates behind the one engine interface (RE1, RE3)."""

import threading
import wave
from pathlib import Path

import numpy as np
import pytest

from realtime_subtitles.audio.convert import Resampler
from realtime_subtitles.recognition import models
from realtime_subtitles.recognition.engine import FINAL, MICROPHONE, PARTIAL, PC_AUDIO
from realtime_subtitles.recognition.sherpa_engine import SherpaTransducerEngine, create_engine, create_engines, language_of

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


@downloaded("x-asr-zh-en-480ms")
def test_engines_can_share_one_model_with_a_stream_state_each():
    engines = create_engines("x-asr-zh-en-480ms", [PC_AUDIO, MICROPHONE], shared=True)
    pc, mic = engines[PC_AUDIO], engines[MICROPHONE]
    assert pc.recognizer is mic.recognizer and pc is not mic


@downloaded("x-asr-zh-en-480ms")
def test_two_threads_decoding_on_one_shared_model_match_a_single_stream_every_time():
    spec = models.load_model_spec("x-asr-zh-en-480ms")
    recognizer = create_engines(spec.key, [PC_AUDIO], shared=True)[PC_AUDIO].recognizer

    def fresh(source):
        return SherpaTransducerEngine(spec, models.model_dir(spec), source, recognizer=recognizer)

    alone = [e.text for e in decode_fixture(fresh(PC_AUDIO)) if e.kind == FINAL]
    for _ in range(3):
        engines = {source: fresh(source) for source in (PC_AUDIO, MICROPHONE)}
        texts = {}

        def run(source):
            texts[source] = [e.text for e in decode_fixture(engines[source]) if e.kind == FINAL]

        threads = [threading.Thread(target=run, args=(source,)) for source in engines]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert texts == {PC_AUDIO: alone, MICROPHONE: alone}
