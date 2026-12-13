"""The PC-test candidates behind the one engine interface (RE1, RE3)."""

import threading
import wave
from pathlib import Path

import numpy as np
import pytest

from realtime_subtitles.audio.convert import Resampler
from realtime_subtitles.recognition import models
from realtime_subtitles.recognition.engine import FINAL, MICROPHONE, PARTIAL, PC_AUDIO
from realtime_subtitles.recognition.sherpa_engine import (
    EngineMaker, SherpaTransducerEngine, create_engine, create_engines, language_of,
)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "zh_en_librivox.wav"


def downloaded(*keys):
    missing = [key for key in keys if models.check_files(models.load_model_spec(key), models.model_dir(models.load_model_spec(key)))]
    return pytest.mark.skipif(bool(missing), reason=f"not downloaded or not intact: {missing}")


def fixture_audio() -> np.ndarray:
    with wave.open(str(FIXTURE), "rb") as wav:
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(np.float32) / 32768
        resampler = Resampler(wav.getframerate())
    return np.concatenate([resampler.process(samples), resampler.flush()])


def decode_fixture(engine, audio=None):
    audio = fixture_audio() if audio is None else audio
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
def test_after_a_minute_without_speech_the_first_words_are_still_heard_on_both_streams_at_once():
    """Josh's music, paused a minute: the first 2.5 s of speech after it were lost (fixed 2026-12-12)."""
    speech = fixture_audio()
    pause = np.zeros(60 * 16000, np.float32)
    engines = create_engines("x-asr-zh-en-480ms", [PC_AUDIO, MICROPHONE], shared=True)
    finals = {}

    def decode(source):
        events = decode_fixture(engines[source], np.concatenate([speech, pause, speech]))
        finals[source] = [e for e in events if e.kind == FINAL]

    threads = [threading.Thread(target=decode, args=(source,)) for source in engines]  # a fresh state made on each at once
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    again = (speech.size + pause.size) / 16000  # where the speech starts again
    for lines in finals.values():
        first = [e for e in lines if e.start < speech.size / 16000]
        second = [e for e in lines if e.start >= again - 0.5]
        text = lambda events: "".join("".join(e.text.split()) for e in events)
        assert text(second) == text(first) != ""  # every word again
        assert second[0].start - again == pytest.approx(first[0].start, abs=0.3)  # on time, on the stream's clock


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


@downloaded("x-asr-zh-en-480ms")
def test_the_engine_maker_loads_the_model_once_and_every_stream_started_gets_a_fresh_decoder():
    maker = EngineMaker("x-asr-zh-en-480ms")
    first = " ".join(event.text for event in decode_fixture(maker(PC_AUDIO)) if event.kind == FINAL)
    again = maker(PC_AUDIO)  # the next session: a finished stream takes no more audio
    assert " ".join(event.text for event in decode_fixture(again) if event.kind == FINAL) == first != ""
    microphone = maker(MICROPHONE)
    assert microphone is not again and again.recognizer is microphone.recognizer is maker.recognizer


@downloaded("x-asr-zh-en-480ms")
def test_the_engine_maker_can_set_the_silence_that_closes_a_line_and_otherwise_keeps_sherpa_onnx_s_own():
    def rule(maker):
        return round(maker.recognizer.config.endpoint_config.rule2.min_trailing_silence, 3)

    assert rule(EngineMaker("x-asr-zh-en-480ms")) == 1.2  # sherpa-onnx 2.0.4's default: what the app runs
    assert rule(EngineMaker("x-asr-zh-en-480ms", line_closing_silence=0.8)) == 0.8


@downloaded("zipformer-bilingual-zh-en-2023-02-20", "ct-transformer-punct-zh-en-int8")
def test_the_engine_maker_keeps_one_punctuation_model_per_source_so_no_two_threads_share_one():
    maker = EngineMaker("zipformer-bilingual-zh-en-2023-02-20")
    pc, pc_again, microphone = maker(PC_AUDIO), maker(PC_AUDIO), maker(MICROPHONE)
    assert pc.punctuation is pc_again.punctuation and pc.punctuation is not microphone.punctuation
    text = " ".join(event.text for event in decode_fixture(pc_again) if event.kind == FINAL)
    assert any(mark in text for mark in "，。,.?？")
