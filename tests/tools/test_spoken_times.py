"""When each word and line was spoken, for the timing tool (phase-2-execution.md Step 3)."""

import threading
import wave
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import numpy as np
import pytest

from realtime_subtitles.recognition import models
from realtime_subtitles.recognition.engine import CHUNK_SECONDS, FINAL, PARTIAL, PC_AUDIO, RecognitionEvent
from spoken_times import (COMMA_PAST_30, FALLBACK_40, LENGTH_LIMIT, SENTENCE_END, SILENCE, UNMATCHED, SpokenTimes,
                          TimedEngine, TokenTap, count_words, streamed_kind, word_times)


# --- what counts as one word (TR3) ---------------------------------------------------

@pytest.mark.parametrize("tokens, times, expected", [
    ([" 你", " 好"], [0.5, 1.0], [0.5, 1.0]),  # each Chinese character is a word
    ([" hel", "lo", " world"], [0.2, 0.4, 0.9], [0.4, 0.9]),  # a word's latest token times it
    ([" it", "'", "s"], [0.1, 0.2, 0.3], [0.3]),  # it's: one word
    ([" 3", ".", "5"], [0.1, 0.2, 0.3], [0.3]),  # 3.5: one word
    ([" hello", " ,", " world"], [0.1, 0.2, 0.3], [0.1, 0.3]),  # a mark between words joins nothing
    ([" 我", " 们", " go", " 。"], [0.1, 0.2, 0.3, 0.4], [0.1, 0.2, 0.3]),  # marks are not words
    ([" 第", "1", " 句"], [0.1, 0.2, 0.3], [0.1, 0.2, 0.3]),  # a number after a character is its own word
    (["▁hello", "▁world"], [0.1, 0.2], [0.1, 0.2]),  # the model's own mark works too
])
def test_each_chinese_character_and_each_english_word_or_number_is_one_word(tokens, times, expected):
    assert word_times(tokens, times) == expected


@pytest.mark.parametrize("text, count", [("你好", 2), ("hello world", 2), ("it's 3.5", 2), ("我们 go。", 3), ("第1句", 3)])
def test_a_line_s_words_are_counted_as_its_tokens_are(text, count):
    assert count_words(text) == count


# --- what the tap and the record keep --------------------------------------------------

class Recognizer:
    def __init__(self):
        self.config = "the model's settings"

    def get_result_all(self, stream):
        return f"result for {stream}"


def test_the_tap_passes_the_model_through_and_keeps_each_thread_s_latest_result_once():
    tap = TokenTap(Recognizer())
    assert tap.config == "the model's settings"
    assert tap.get_result_all("stream A") == "result for stream A"
    other = threading.Thread(target=lambda: tap.get_result_all("stream B"))
    other.start()
    other.join()
    assert tap.take() == "result for stream A" and tap.take() is None


def test_each_word_is_shown_once_on_its_own_source():
    spoken = SpokenTimes()
    spoken.add_words(PC_AUDIO, [0.5, 1.0, 1.5])
    spoken.add_words("microphone", [0.2])
    assert spoken.shown(PC_AUDIO, 1.0) == [0.5, 1.0]
    assert spoken.shown(PC_AUDIO, 1.0) == []  # already shown
    assert spoken.shown(PC_AUDIO, 2.0) == [1.5]
    assert spoken.shown("microphone", 9.0) == [0.2]


def test_a_shown_line_finds_its_last_word_and_what_closed_it_passing_over_lines_never_shown():
    spoken = SpokenTimes()
    for end, at, closed_by in [(1.0, 0.8, SENTENCE_END), (2.0, 1.9, SILENCE), (3.0, 2.7, LENGTH_LIMIT)]:
        spoken.add_line(PC_AUDIO, end, at, closed_by)
    assert spoken.line(PC_AUDIO, 2.0) == (1.9, SILENCE)  # the line ending at 1.0 was dropped (an echo)
    assert spoken.line(PC_AUDIO, 9.0) == (9.0, UNMATCHED)  # not found: its own end, and nothing is lost
    assert spoken.line(PC_AUDIO, 3.0) == (2.7, LENGTH_LIMIT)


@pytest.mark.parametrize("text, closed_by", [
    ("你好。", SENTENCE_END), ("Really?!", SENTENCE_END), ("We met today.", SENTENCE_END),
    ("一" * 31 + "，", COMMA_PAST_30), (" ".join(["word"] * 16) + ",", COMMA_PAST_30),  # 32 wide
    ("一" * 30 + "，", FALLBACK_40), ("一" * 20 + "，", FALLBACK_40),  # a comma within 30 cuts only past 40
])
def test_a_piece_cut_as_the_text_streams_in_is_known_by_its_cut(text, closed_by):
    assert streamed_kind(text) == closed_by


# --- the engine wrapper -----------------------------------------------------------------

class Scripted:
    """An engine and its model's results, one step at a time."""

    def __init__(self, steps):
        self.steps = list(steps)
        self.result = None

    def accept(self, samples):
        events, self.result = self.steps.pop(0)
        return events

    def take(self):
        result, self.result = self.result, None
        return result


def step(kind, text, end, tokens, times):
    return [RecognitionEvent(kind, text, PC_AUDIO, 0.0, end, "zh")], SimpleNamespace(tokens=tokens, timestamps=times)


def test_a_piece_counts_from_its_own_last_word_and_one_cut_from_the_final_from_the_engine_line_s():
    script = Scripted([
        step(PARTIAL, "你好", 1.0, [" 你", " 好"], [0.5, 1.0]),
        step(PARTIAL, "你好。我们", 1.5, [" 你", " 好", " 。", " 我", " 们"], [0.5, 1.0, 1.1, 1.3, 1.5]),
        step(FINAL, "你好。我们走。", 2.5, [" 你", " 好", " 。", " 我", " 们", " 走", " 。"],
             [0.5, 1.0, 1.1, 1.3, 1.5, 2.2, 2.5]),
    ])
    spoken = SpokenTimes()
    engine = TimedEngine(script, PC_AUDIO, script, spoken, one_sentence=True, length_limit=20.0)
    for _ in range(3):
        engine.accept(None)
    assert spoken.shown(PC_AUDIO, 9.0) == [0.5, 1.0, 1.3, 1.5, 2.2]  # each word once, when spoken
    assert spoken.line(PC_AUDIO, 1.5) == (1.0, SENTENCE_END)  # "你好。" closed early: its last word, 好
    assert spoken.line(PC_AUDIO, 2.5) == (2.2, SILENCE)  # "我们走。" cut from the final: the engine line's last word


@pytest.mark.parametrize("heard, closed_by", [
    (20.0 + CHUNK_SECONDS, LENGTH_LIMIT),  # the limit, plus the chunk the model has not decoded yet
    (20.0 + CHUNK_SECONDS - 0.32, SILENCE),  # 20.16 s: the longest a line the silence closed measured
])
def test_an_engine_line_the_length_limit_closed_and_the_pieces_cut_from_its_final_are_known_by_it(heard, closed_by):
    script = Scripted([
        step(PARTIAL, "你好。我们", 10.0, [" 你", " 好", " 。", " 我", " 们"], [1.0, 2.0, 2.1, 9.0, 10.0]),
        step(FINAL, "你好。我们走", 19.5, [" 你", " 好", " 。", " 我", " 们", " 走"], [1.0, 2.0, 2.1, 9.0, 10.0, 19.5]),
    ])  # the line began at 0 s
    spoken = SpokenTimes()
    engine = TimedEngine(script, PC_AUDIO, script, spoken, one_sentence=True, length_limit=20.0)
    engine.accept(np.zeros(16000 * 10, np.float32))
    engine.accept(np.zeros(round(16000 * (heard - 10)), np.float32))
    assert spoken.line(PC_AUDIO, 10.0) == (2.0, SENTENCE_END)  # closed as it streamed in, whatever closes the rest
    assert spoken.line(PC_AUDIO, 19.5) == (19.5, closed_by)
    assert [kind for _, _, kind in engine.closed] == [closed_by]


def test_times_that_the_model_counts_from_the_line_s_start_move_onto_the_stream_s_clock():
    script = Scripted([step(PARTIAL, "你好", 31.0, [" 你", " 好"], [0.5, 1.0])])  # the line began at 30 s
    spoken = SpokenTimes()
    TimedEngine(script, PC_AUDIO, script, spoken, one_sentence=True, length_limit=20.0).accept(None)
    assert spoken.shown(PC_AUDIO, 31.0) == [30.5, 31.0]


def test_switched_off_each_engine_line_counts_from_its_last_word():
    script = Scripted([step(FINAL, "你好。我们。", 1.6, [" 你", " 好", " 。", " 我", " 们", " 。"],
                            [0.5, 1.0, 1.1, 1.3, 1.5, 1.6])])  # its last word, not its closing mark
    spoken = SpokenTimes()
    TimedEngine(script, PC_AUDIO, script, spoken, one_sentence=False, length_limit=20.0).accept(None)
    assert spoken.line(PC_AUDIO, 1.6) == (1.5, SILENCE)


def test_on_the_public_slice_the_model_s_tokens_give_as_many_words_as_its_lines_hold():
    from realtime_subtitles.pctest.test_set import read_wav_16k, slice_dir
    from realtime_subtitles.recognition.sherpa_engine import EngineMaker

    spec = models.load_model_spec()
    if models.check_files(spec, models.model_dir(spec)) or not (slice_dir() / "ascend-slice.wav").exists():
        pytest.skip("the chosen model or the public slice is not in the data folder")
    maker = EngineMaker(spec.key, 2, 1.2)
    tap = maker.recognizer = TokenTap(maker.recognizer)
    spoken = SpokenTimes()
    engine = TimedEngine(maker(PC_AUDIO), PC_AUDIO, tap, spoken, one_sentence=True, length_limit=20.0)
    audio, chunk = read_wav_16k(slice_dir() / "ascend-slice.wav")[: 16000 * 90], int(16000 * CHUNK_SECONDS)
    events = [e for offset in range(0, len(audio), chunk) for e in engine.accept(audio[offset:offset + chunk])]
    events += engine.finish()
    words = spoken.shown(PC_AUDIO, float("inf"))
    assert len(words) == sum(count_words(e.text) for e in events if e.kind == FINAL) > 100
    assert words == sorted(words)  # never back in time


def test_on_the_pc_test_recordings_lines_the_length_limit_closed_stand_apart_from_lines_the_silence_closed():
    """What TimedEngine's rule rests on, checked against what the model must have done (counts only, B1):
    every line it says the silence closed had at least the line-closing silence after its last word, and
    every line it says the length limit closed ran the same whole number of chunks."""
    from realtime_subtitles.app.record import default_folder
    from realtime_subtitles.pctest.test_set import read_wav_16k
    from realtime_subtitles.recognition.sherpa_engine import EngineMaker

    spec = models.load_model_spec()
    if models.check_files(spec, models.model_dir(spec)):
        pytest.skip("the chosen model is not in the data folder")
    recordings = []
    for path in sorted(default_folder().glob("*.wav")):
        with wave.open(str(path), "rb") as recorded:
            if recorded.getnframes() >= 60 * recorded.getframerate():
                recordings.append(path)
    if not recordings:
        pytest.skip("no PC-test recordings in the data folder")

    def closed(path):
        maker = EngineMaker(spec.key, 2, 1.2)
        tap = maker.recognizer = TokenTap(maker.recognizer)
        limit = maker.recognizer.config.endpoint_config.rule3.min_utterance_length
        engine = TimedEngine(maker(PC_AUDIO), PC_AUDIO, tap, SpokenTimes(), one_sentence=True, length_limit=limit)
        audio, chunk = read_wav_16k(path), round(16000 * CHUNK_SECONDS)
        for offset in range(0, len(audio), chunk):
            engine.accept(audio[offset:offset + chunk])
        return limit, engine.closed

    with ThreadPoolExecutor() as pool:  # the recognizer lets go of Python's lock while it decodes
        found = list(pool.map(closed, recordings))
    limit = found[0][0]
    lines = [line for _, each in found for line in each]
    at_limit = {round(length, 2) for length, _, kind in lines if kind == LENGTH_LIMIT}
    gaps = [gap for _, gap, kind in lines if kind == SILENCE]
    assert len(at_limit) == 1 and limit + CHUNK_SECONDS <= at_limit.pop() < limit + 2 * CHUNK_SECONDS
    assert gaps and min(gaps) >= 1.2
