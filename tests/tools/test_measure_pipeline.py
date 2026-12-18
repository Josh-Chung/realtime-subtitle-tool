"""The pipeline timing tool (phase-2-execution.md Step 3): what it plays, what it times, how it judges."""

import os
from dataclasses import fields, replace

import numpy as np
import pytest

import measure_pipeline as mp
from realtime_subtitles.audio.devices import INPUT, LOOPBACK
from realtime_subtitles.infra.settings import load_defaults
from realtime_subtitles.pctest.speed import cpu_percent
from realtime_subtitles.pipeline.coordinator import NOT_TRANSLATED, PENDING, TRANSLATED, Line
from realtime_subtitles.pipeline.stream_worker import CAUGHT_UP, FALLING_BEHIND, LISTENING, StreamNotice
from realtime_subtitles.recognition.engine import FINAL, MICROPHONE, PARTIAL, PC_AUDIO, RecognitionEvent
from realtime_subtitles.translation.provider import ProviderReply
from realtime_subtitles.translation.translator import TranslationNotice
from translation_record import OK
from spoken_times import (COMMA_PAST_30, FALLBACK_40, LENGTH_LIMIT, SENTENCE_END, SILENCE, UNMATCHED,
                          SpokenTimes)

SLICE = np.arange(10, dtype=np.float32)  # ten 16 kHz samples, each valued by its place


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def event(kind, end, source=PC_AUDIO):
    return RecognitionEvent(kind, "words", source, 0.0, end, "en")


def delay(arrived, seconds, source=PC_AUDIO, closed_by=""):
    return mp.Delay(source, arrived, seconds, closed_by)


# --- what it plays ---------------------------------------------------------------------

def test_a_recording_plays_at_48_khz_each_sample_three_times_looping_from_its_start_point():
    recording = mp.LoopedRecording(SLICE, start_seconds=8 / 16000)  # starts at sample 8
    assert recording.frames(0, 9).tolist() == [8, 8, 8, 9, 9, 9, 0, 0, 0]
    assert recording.frames(9, 3).tolist() == [1, 1, 1]


def test_each_source_plays_from_a_device_of_its_own_kind_at_a_common_device_format():
    assert mp.recording_device(PC_AUDIO).kind == LOOPBACK and mp.recording_device(MICROPHONE).kind == INPUT
    for source in (PC_AUDIO, MICROPHONE):
        device = mp.recording_device(source)
        assert (device.sample_rate, device.channels) == (mp.PLAYED_RATE, mp.CHANNELS)


def test_a_recording_stream_hands_out_whole_packets_only_once_a_device_would_have_captured_them():
    # A device delivers in packets; between them there is nothing to read, and the capture thread sleeps.
    # A stand-in that handed out a few samples on every call would keep that thread spinning instead.
    clock = Clock()
    stream = mp.RecordingStream(mp.recording_device(PC_AUDIO), mp.LoopedRecording(SLICE), clock)
    packet = round(mp.PACKET_SECONDS * mp.PLAYED_RATE)
    clock.now = mp.PACKET_SECONDS * 0.9
    assert stream.read_ready().size == 0  # the first packet is not complete yet
    clock.now = mp.PACKET_SECONDS * 1.1
    first = stream.read_ready()
    assert first.size == packet * mp.CHANNELS and (first[0::2] == first[1::2]).all()  # interleaved, alike on both
    clock.now = mp.PACKET_SECONDS * 1.9
    assert stream.read_ready().size == 0  # nothing new until the next packet is complete
    clock.now = mp.PACKET_SECONDS * 3.05
    assert stream.read_ready().size == 2 * packet * mp.CHANNELS


# --- what it times ---------------------------------------------------------------------

def shown_after(timer):
    return [round(d.seconds - mp.SCREEN_SECONDS, 3) for d in timer.partials]


def test_each_word_is_timed_once_from_when_it_was_spoken_when_it_first_shows():
    spoken = SpokenTimes()
    spoken.add_words(PC_AUDIO, [0.6, 0.9, 1.0, 1.6])
    timer = mp.Timer(spoken)
    timer.take(event(PARTIAL, 1.0), now=1.5)  # three words show at once: each from its own time
    timer.take(event(PARTIAL, 1.0), now=1.9)  # the same words again: nothing new to time
    timer.take(event(PARTIAL, 1.6), now=2.0)
    assert shown_after(timer) == [0.9, 0.6, 0.5, 0.4]


def test_a_word_no_partial_showed_is_timed_when_its_line_shows():
    spoken = SpokenTimes()
    spoken.add_words(PC_AUDIO, [0.6, 1.0])
    timer = mp.Timer(spoken)
    timer.take(event(PARTIAL, 0.6), now=1.0)
    timer.take(Line(1, event(FINAL, 1.0)), now=1.8)  # partials dropped while the stream fell behind, say
    assert shown_after(timer) == [0.4, 0.8]


def test_each_source_is_timed_on_its_own():
    spoken = SpokenTimes()
    spoken.add_words(PC_AUDIO, [2.0])
    spoken.add_words(MICROPHONE, [1.0])
    timer = mp.Timer(spoken)
    timer.take(event(PARTIAL, 2.0, PC_AUDIO), now=2.3)
    timer.take(event(PARTIAL, 1.0, MICROPHONE), now=2.4)  # earlier than PC audio's word, yet new for the microphone
    assert [d.source for d in timer.partials] == [PC_AUDIO, MICROPHONE]


def test_each_line_is_timed_once_from_its_last_word_even_when_its_translation_comes_later():
    spoken = SpokenTimes()
    spoken.add_line(MICROPHONE, 3.0, 2.6, SILENCE)  # its last word was spoken at 2.6 s; the line's end is 3.0 s
    timer = mp.Timer(spoken)
    line = Line(1, event(FINAL, 3.0, MICROPHONE))
    timer.take(line, now=3.8)
    timer.take(replace(line, translation="译文", status=TRANSLATED), now=5.0)
    assert [(d.source, round(d.seconds - mp.SCREEN_SECONDS, 3)) for d in timer.finals] == [(MICROPHONE, 1.2)]


def test_a_line_whose_last_word_is_not_known_counts_from_its_own_end():
    timer = mp.Timer()
    timer.take(Line(1, event(FINAL, 3.0)), now=3.8)
    assert round(timer.finals[0].seconds - mp.SCREEN_SECONDS, 3) == 0.8


def test_a_translation_is_timed_from_when_its_final_line_showed():
    timer = mp.Timer()
    line = Line(1, event(FINAL, 3.0))
    timer.take(line, now=3.8)
    timer.take(replace(line, translation="译文", status=TRANSLATED), now=4.9)
    timer.take(replace(Line(2, event(FINAL, 5.0)), status=PENDING), now=5.9)
    timer.take(replace(Line(2, event(FINAL, 5.0)), status=NOT_TRANSLATED), now=15.9)  # given up (TR8)
    assert [round(d.seconds, 3) for d in timer.translations] == [1.1]  # the same window timer shows both
    assert (timer.sent, timer.not_translated, timer.given_up) == (2, 1, [15.9])  # when, for the ten-minute view


def test_with_translation_off_no_line_counts_as_untranslated():
    timer = mp.Timer()
    timer.take(Line(1, event(FINAL, 3.0), status=NOT_TRANSLATED), now=3.8)  # the only time it comes
    assert (timer.sent, timer.not_translated, timer.translations) == (0, 0, [])


def test_translation_notices_are_kept_with_their_time():
    timer = mp.Timer()
    timer.take(TranslationNotice("paused", "Translation paused"), now=9.0)
    assert timer.translation_notices == [(9.0, "paused")]


def test_stream_notices_are_kept_with_their_time():
    timer = mp.Timer()
    timer.take(StreamNotice(PC_AUDIO, FALLING_BEHIND, "PC audio is falling behind"), now=7.0)
    assert timer.notices == [(7.0, PC_AUDIO, FALLING_BEHIND)]


def test_each_line_carries_what_closed_it_and_one_not_matched_says_so():
    spoken = SpokenTimes()
    spoken.add_line(PC_AUDIO, 1.0, 0.9, LENGTH_LIMIT)
    timer = mp.Timer(spoken)
    timer.take(Line(1, event(FINAL, 1.0)), now=1.5)
    timer.take(Line(2, event(FINAL, 3.0)), now=3.5)
    assert [d.closed_by for d in timer.finals] == [LENGTH_LIMIT, UNMATCHED]


def test_a_timing_never_holds_what_was_said():
    assert {field.name for field in fields(mp.Delay)} == {"source", "arrived", "seconds", "closed_by"}


def test_the_lines_are_summed_up_by_what_closed_them_each_against_its_own_limit():
    lines = [delay(1.0, 2.45, closed_by=SENTENCE_END)] * 3 + [delay(2.0, 2.45, closed_by=SILENCE)]
    found = mp.by_closing(lines, line_closing_silence=1.2)
    assert {kind: (s["count"], s["within"]) for kind, s in found.items()} == {SENTENCE_END: (3, 1.0), SILENCE: (1, 0.0)}


def test_falling_behind_runs_from_its_notice_to_catching_up_or_the_end_of_the_run():
    notices = [(0.0, PC_AUDIO, LISTENING), (318.0, MICROPHONE, FALLING_BEHIND), (321.5, MICROPHONE, CAUGHT_UP),
               (367.0, PC_AUDIO, FALLING_BEHIND)]
    assert mp.behind_stretches(notices, run_end=600.0) == [(MICROPHONE, 318.0, 321.5), (PC_AUDIO, 367.0, 600.0)]


# --- how it judges ---------------------------------------------------------------------

def test_a_summary_gives_the_median_the_90th_percentile_the_worst_and_the_share_within_the_target():
    summary = mp.summary([delay(i, s) for i, s in enumerate([0.2] * 8 + [0.9, 1.4])], target=1.0)
    assert (summary["count"], summary["median"], summary["worst"], summary["within"]) == (10, 0.2, 1.4, 0.9)
    assert summary["p90"] == pytest.approx(0.95)


def test_delays_are_grouped_in_ten_minute_windows_by_when_they_arrived():
    found = mp.windows([delay(10, 0.3), delay(599, 0.5), delay(600, 0.4), delay(1300, 0.9)])
    assert [(w["from_minute"], w["count"]) for w in found] == [(0, 2), (10, 1), (20, 1)]


def judged(partials=None, finals=None, notices=(), cpu=20.0, memory_mb=900.0, minutes=60.0, translations=None,
           not_translated=0):
    hour = [delay(minute * 60.0, 0.5) for minute in range(60)]
    timer = mp.Timer()
    timer.partials, timer.finals = list(partials or hour), list(finals or hour)
    timer.translations = list(hour if translations is None else translations)
    timer.not_translated = not_translated
    timer.sent = len(timer.translations) + not_translated
    timer.notices = list(notices)
    return {v.name: v for v in mp.verdicts(timer, cpu, memory_mb, minutes, line_closing_silence=1.2)}


def test_every_target_passes_on_good_numbers():
    assert all(v.passed for v in judged().values())
    assert set(judged()) == {"partial", "final", "translation", "endurance", "cpu", "memory"}


@pytest.mark.parametrize("change, failing", [
    ({"partials": [delay(i, 0.5) for i in range(8)] + [delay(8, 1.3), delay(9, 1.4)]}, "partial"),  # 80% within
    ({"finals": [delay(i, 2.45, closed_by=SILENCE) for i in range(10)]}, "final"),  # past the 1.2 s silence plus 1.2 s
    ({"notices": [(1800.0, PC_AUDIO, FALLING_BEHIND)]}, "endurance"),
    ({"partials": [delay(m * 60.0, 0.3 if m < 50 else 0.7) for m in range(60)]}, "endurance"),  # its delay grew
    ({"translations": [delay(i, 1.0) for i in range(8)] + [delay(8, 1.6), delay(9, 3.1)]}, "translation"),
    ({"translations": [delay(i, 1.0) for i in range(8)], "not_translated": 2}, "translation"),  # all fast, 2 of 10 lost
    ({"cpu": 55.0}, "cpu"),
    ({"memory_mb": 1600.0}, "memory"),
])
def test_each_target_fails_on_its_own_numbers(change, failing):
    verdicts = judged(**change)
    assert verdicts[failing].passed is False
    assert all(v.passed for name, v in verdicts.items() if name != failing)


def test_the_partial_target_is_1_2_seconds():
    assert judged(partials=[delay(i, 1.15) for i in range(10)])["partial"].passed
    assert "within 1.2 s" in judged()["partial"].detail


def test_each_final_line_is_judged_against_the_limit_of_what_closed_it():
    assert [mp.final_limit(kind, 1.2) for kind in (SENTENCE_END, COMMA_PAST_30, FALLBACK_40, LENGTH_LIMIT)] == [2.5] * 4
    assert mp.final_limit(SILENCE, 1.2) == pytest.approx(2.4)
    assert mp.final_limit(SILENCE, 1.0) == pytest.approx(2.2)  # the silence is added to its own lines' limit only
    assert mp.final_limit(UNMATCHED, 1.2) == pytest.approx(2.4)  # not matched: the stricter of the two
    assert judged(finals=[delay(i, 2.45, closed_by=SENTENCE_END) for i in range(10)])["final"].passed
    assert not judged(finals=[delay(i, 2.45, closed_by=SILENCE) for i in range(10)])["final"].passed
    mixed = [delay(i, 2.3, closed_by=SILENCE) for i in range(9)] + [delay(9, 2.45, closed_by=LENGTH_LIMIT)]
    assert judged(finals=mixed)["final"].passed  # one share across every kind
    assert "2.5 s" in judged()["final"].detail and "2.4 s" in judged()["final"].detail


def test_a_run_with_translation_off_says_step_3_measures_with_it_on():
    assert "translation on" in mp.method_note(translation_on=False)
    assert mp.method_note(translation_on=True) == ""


def test_a_run_shorter_than_an_hour_never_passes_the_endurance_target():
    verdicts = judged(minutes=2)
    assert verdicts["endurance"].passed is None  # not run, never PASS (Step 5)
    assert "NOT RUN" in mp.report_text(list(verdicts.values()))


def test_with_translation_off_the_translation_target_is_not_run():
    verdicts = judged(translations=[])
    assert verdicts["translation"].passed is None


def test_a_translation_target_with_every_line_lost_fails():
    assert judged(translations=[], not_translated=3)["translation"].passed is False


def test_the_report_names_each_verdict():
    text = mp.report_text(list(judged(cpu=55.0).values()))
    assert "PASS" in text and "FAIL" in text


# --- through the real session ----------------------------------------------------------

class WordEngine:
    """One new word per 480 ms chunk it hears, ending where the chunk ends; every third chunk closes a line."""

    def __init__(self, source):
        self.source, self.heard, self.chunks = source, 0, 0
        self.text = "hello world" if source == PC_AUDIO else "你好世界"  # unlike, so the echo guard keeps both

    def accept(self, samples):
        self.heard += samples.size
        self.chunks += 1
        end = self.heard / 16000
        kind = FINAL if self.chunks % 3 == 0 else PARTIAL
        return [RecognitionEvent(kind, self.text, self.source, max(0.0, end - 1.44), end, "en")]

    def finish(self):
        return []


class Noted:
    """Notes each new word at its event's end, and each line's last word at the line's end, as TimedEngine would."""

    def __init__(self, engine, spoken):
        self.engine, self.spoken = engine, spoken

    def accept(self, samples):
        events = self.engine.accept(samples)
        for e in events:
            self.spoken.add_words(e.source, [e.end])
            if e.kind == FINAL:
                self.spoken.add_line(e.source, e.end, e.end, SILENCE)
        return events

    def finish(self):
        return self.engine.finish()


def noted_run(seconds, provider=None):
    spoken = SpokenTimes()
    return mp.measure(seconds, load_defaults(), lambda source: Noted(WordEngine(source), spoken),
                      np.zeros(16000, np.float32), out=lambda line: None, provider=provider, spoken=spoken)


class SayOnce:
    """Writes one line of text as soon as it hears anything, then nothing more."""

    def __init__(self, source, text="hello world"):
        self.source, self.text, self.said = source, text, False

    def accept(self, samples):
        if self.said:
            return []
        self.said = True
        return [RecognitionEvent(FINAL, self.text, self.source, 0.0, 0.5, "en")]

    def finish(self):
        return []


def test_accuracy_is_one_pass_of_the_slice_scored_against_its_reference():
    rate = mp.slice_error_rate(SayOnce, np.zeros(16000, np.float32), "hello world again")
    assert rate == pytest.approx(1 / 3)  # one of three words missed


class InstantProvider:
    """Answers every line at once; bills its characters as Microsoft does."""
    name, label = "stub", "Stub"

    def translate(self, request, timeout):
        return ProviderReply("译文" if request.target == "zh" else "words", characters=len(request.text))


def test_a_short_run_with_a_translator_times_each_source_s_translations():
    result = noted_run(2.5, provider=InstantProvider())
    assert {d.source for d in result.timer.translations} == {PC_AUDIO, MICROPHONE}
    assert result.timer.not_translated == 0 and max(d.seconds for d in result.timer.translations) < 0.5
    assert len(result.attempts) == result.timer.sent and {ended for _, _, ended in result.attempts} == {OK}


def test_a_short_run_through_the_real_session_times_both_sources(monkeypatch):
    # The process's CPU time at the start and at the end: half a second used. A real reading moves in 15.6 ms
    # steps on Windows, and this near-idle run can use less than one step, so it read 0.0 now and then.
    readings = iter([10.0, 10.5])
    monkeypatch.setattr(mp.time, "process_time", lambda: next(readings))
    result = noted_run(2.5)
    for source in (PC_AUDIO, MICROPHONE):
        assert any(d.source == source for d in result.timer.partials)
        assert any(d.source == source for d in result.timer.finals)
    assert max(d.seconds for d in result.timer.partials + result.timer.finals) < 0.5  # an instant engine: little delay
    assert result.cpu_percent == pytest.approx(cpu_percent(0.5, result.seconds, os.cpu_count() or 1))
    assert result.memory_mb > 0
