"""Partial and final events from a streaming recognizer (RE1).

SentenceTracker holds the rule every streaming engine shares, so it is tested
here without a model: new text is a partial, a pause (endpoint) makes it a
final, and finishing the stream closes the open sentence (SE3). The
transducer engine's care of its decoding state is tested over a scripted
recognizer, also without a model.
"""

from pathlib import Path
from types import SimpleNamespace

import numpy as np

from realtime_subtitles.recognition.engine import FINAL, PARTIAL, PC_AUDIO, RecognitionEvent, SentenceTracker
from realtime_subtitles.recognition.models import load_model_spec
from realtime_subtitles.recognition.sherpa_engine import SherpaTransducerEngine


class FakeStream:
    def __init__(self):
        self.fed = []  # the samples given, chunk by chunk

    def accept_waveform(self, rate, samples):
        self.fed.append(samples)

    def input_finished(self):
        pass


class ScriptedRecognizer:
    """Stands in for sherpa-onnx: per decode, (text, start, end) in its stream's own seconds and whether it is an endpoint."""

    def __init__(self, script):
        self.script, self.streams, self.resets, self._now = list(script), [], 0, ("", 0.0, 0.0, False)

    def create_stream(self):
        self.streams.append(FakeStream())
        return self.streams[-1]

    def is_ready(self, stream):
        return False

    def decode_stream(self, stream):
        pass

    def get_result_all(self, stream):
        self._now = self.script.pop(0) if self.script else ("", 0.0, 0.0, False)
        text, start, end, _ = self._now
        return SimpleNamespace(text=text, start_time=start, timestamps=[0.0, end - start] if text else [])

    def is_endpoint(self, stream):
        return self._now[3]

    def reset(self, stream):
        self.resets += 1


def test_an_endpoint_that_heard_nothing_starts_a_fresh_decoding_state_on_the_same_clock():
    """A minute without speech left the old state losing the next 2.5 s of speech (fixed 2026-12-12)."""
    recognizer = ScriptedRecognizer([
        ("你好", 0.0, 0.8, False), ("你好", 0.0, 0.9, True),  # a spoken endpoint: the state only resets
        ("", 0.0, 0.0, True),  # nothing heard: a fresh state, given the third second again, so its clock starts 2 s in
        ("再见", 0.2, 0.7, False), ("再见", 0.2, 0.9, True),
    ])
    engine = SherpaTransducerEngine(load_model_spec("x-asr-zh-en-480ms"), Path("unused"), PC_AUDIO, recognizer=recognizer)
    seconds = [np.full(16000, n, np.float32) for n in range(5)]  # each second marked by its number
    events = [event for chunk in seconds for event in engine.accept(chunk)]
    assert [(e.kind, e.text, round(e.start, 2), round(e.end, 2)) for e in events] == [
        (PARTIAL, "你好", 0.0, 0.8), (FINAL, "你好", 0.0, 0.9), (PARTIAL, "再见", 2.2, 2.7), (FINAL, "再见", 2.2, 2.9)]
    assert recognizer.resets == 2 and len(recognizer.streams) == 2  # each spoken endpoint resets; the silent one starts afresh
    fresh = recognizer.streams[1]  # it holds the second it was made in, where speech may begin unheard, and then the rest
    assert [int(chunk[0]) for chunk in fresh.fed] == [2, 3, 4]


def test_new_text_is_a_partial_and_unchanged_text_is_not_repeated():
    tracker = SentenceTracker(PC_AUDIO)
    first = tracker.update("Four score", 0.5, 1.2, at_endpoint=False)
    again = tracker.update("Four score", 0.5, 1.2, at_endpoint=False)
    assert first == [RecognitionEvent(PARTIAL, "Four score", PC_AUDIO, 0.5, 1.2, "")]
    assert again == []


def test_an_endpoint_makes_the_open_text_a_final():
    tracker = SentenceTracker(PC_AUDIO)
    tracker.update("Four score", 0.5, 1.2, at_endpoint=False)
    events = tracker.update("Four score and seven", 0.5, 2.0, at_endpoint=True)
    assert [event.kind for event in events] == [PARTIAL, FINAL]
    assert events[-1] == RecognitionEvent(FINAL, "Four score and seven", PC_AUDIO, 0.5, 2.0, "")


def test_a_silent_endpoint_makes_no_final():
    assert SentenceTracker(PC_AUDIO).update("", 0.0, 0.0, at_endpoint=True) == []


def test_after_a_final_the_same_words_start_a_new_sentence():
    tracker = SentenceTracker(PC_AUDIO)
    tracker.update("yes", 0.5, 0.9, at_endpoint=True)
    assert tracker.update("yes", 3.0, 3.4, at_endpoint=False) == [
        RecognitionEvent(PARTIAL, "yes", PC_AUDIO, 3.0, 3.4, "")
    ]


def test_finishing_closes_the_open_sentence_as_a_final():
    tracker = SentenceTracker(PC_AUDIO)
    tracker.update("a new nation", 4.0, 5.5, at_endpoint=False)
    assert tracker.close() == [RecognitionEvent(FINAL, "a new nation", PC_AUDIO, 4.0, 5.5, "")]
    assert tracker.close() == []
