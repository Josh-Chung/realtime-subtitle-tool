"""Partial and final events from a streaming recognizer (RE1).

SentenceTracker holds the rule every streaming engine shares, so it is tested
here without a model: new text is a partial, a pause (endpoint) makes it a
final, and finishing the stream closes the open sentence (SE3).
"""

from realtime_subtitles.recognition.engine import FINAL, PARTIAL, PC_AUDIO, RecognitionEvent, SentenceTracker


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
