"""Test my PC: which setup keeps up on this PC, and what to change (RE6, RE7; Settings Contract row 18)."""

import numpy as np
import pytest

from realtime_subtitles.pctest import test_my_pc as check
from realtime_subtitles.pctest import runner
from realtime_subtitles.pctest.runner import SPEED_BAR
from realtime_subtitles.recognition.engine import FINAL, MICROPHONE, PC_AUDIO, RecognitionEvent

BOTH = (PC_AUDIO, MICROPHONE)


def measured(threads, sources, factor, rate=0.102):
    return check.Measurement(check.Setup(threads, sources), {source: factor for source in sources}, 0.4, 31.0, 950, rate)


def test_the_first_run_is_the_app_s_default_2_threads_with_both_sources():
    assert check.next_setup([]) == check.Setup(2, BOTH)


def test_a_pc_fast_enough_at_2_threads_stops_after_one_run_and_keeps_the_settings():
    done = [measured(2, BOTH, 0.2)]
    assert check.next_setup(done) is None
    advice = check.recommend(done)
    assert advice.passed and advice.threads == 2 and not advice.one_source
    assert advice.text == "This PC keeps up with the default settings: 2 threads, both sources."  # right even if it now uses 1


def test_too_slow_at_2_threads_tries_1_thread_with_both_sources():
    assert check.next_setup([measured(2, BOTH, 0.7)]) == check.Setup(1, BOTH)


def test_keeping_up_at_1_thread_recommends_1_thread():
    done = [measured(2, BOTH, 0.7), measured(1, BOTH, 0.45)]
    assert check.next_setup(done) is None
    advice = check.recommend(done)
    assert advice.passed and advice.threads == 1 and not advice.one_source and "1 thread" in advice.text


@pytest.mark.parametrize("at_two, at_one, faster", [(0.7, 0.9, 2), (0.9, 0.7, 1)])
def test_still_too_slow_tries_one_source_with_the_faster_thread_count(at_two, at_one, faster):
    setup = check.next_setup([measured(2, BOTH, at_two), measured(1, BOTH, at_one)])
    assert setup.threads == faster and len(setup.sources) == 1


def test_keeping_up_with_one_source_recommends_one_source_at_a_time():
    done = [measured(2, BOTH, 0.7), measured(1, BOTH, 0.9), measured(2, (PC_AUDIO,), 0.4)]
    assert check.next_setup(done) is None
    advice = check.recommend(done)
    assert advice.passed and advice.one_source and advice.threads == 2 and "tray" in advice.text


def test_a_pc_too_slow_for_every_setup_is_told_so_plainly():
    done = [measured(2, BOTH, 0.7), measured(1, BOTH, 0.9), measured(2, (PC_AUDIO,), 0.6)]
    assert check.next_setup(done) is None
    advice = check.recommend(done)
    assert not advice.passed and "too slow" in advice.text


def test_the_speed_bar_is_the_pc_test_s_own_and_the_slower_stream_decides():
    assert measured(2, BOTH, SPEED_BAR).passes and not measured(2, BOTH, SPEED_BAR + 0.01).passes
    uneven = check.Measurement(check.Setup(2, BOTH), {PC_AUDIO: 0.2, MICROPHONE: 0.6}, 0.4, 31.0, 950, 0.1)
    assert not uneven.passes and uneven.worst == 0.6


class FakeEngine:
    """Hears the slice's one line, right, at the end."""

    def __init__(self, source):
        self.source = source

    def accept(self, samples):
        return []

    def finish(self):
        return [RecognitionEvent(FINAL, "good 早上", self.source, 0.1, 0.6, "")]


def test_one_run_feeds_each_source_the_slice_with_the_threads_asked_and_scores_it():
    asked = []

    def engines_for(threads, sources):
        asked.append((threads, sources))
        return {source: FakeEngine(source) for source in sources}

    item = runner.TestItem("ascend", np.zeros(16000, dtype=np.float32), "good 早上")
    result = check.measure(check.Setup(1, BOTH), engines_for, item, seconds=2, paced=False)
    assert asked == [(1, BOTH)]
    assert set(result.real_time_factors) == set(BOTH) and result.error_rate == 0.0
    assert result.peak_memory_mb > 0 and result.cpu_percent >= 0


def test_the_runs_follow_the_order_and_say_when_each_starts_and_ends():
    told = []
    speeds = iter([0.7, 0.4])
    done = check.run(lambda setup: measured(setup.threads, setup.sources, next(speeds)), told.append)
    assert [m.setup for m in done] == [check.Setup(2, BOTH), check.Setup(1, BOTH)]
    assert [(event[0], event[1]) for event in told] == [("started", 1), ("measured", 1), ("started", 2), ("measured", 2)]


def test_a_run_s_length_reads_as_people_say_it():
    assert [check.duration(s) for s in (600, 60, 369.64, 59.6)] == ["10 minutes", "1 minute", "6 min 10 s", "1 minute"]
    assert check.run_line(1, check.Setup(2, BOTH), 369.64) == "Run 1 of up to 3: 2 threads, both sources, 6 min 10 s ..."


def test_the_progress_the_window_reads_is_fields_in_any_language():
    assert check.progress_of(check.progress_line(check.run_event(2, check.Setup(1, BOTH)))) == {
        "run": 2, "threads": 1, "sources": list(BOTH)}
    assert check.progress_of(check.progress_line(check.tick_event(150.4, 600))) == {"elapsed": 150, "total": 600}
    assert check.progress_of(check.progress_line(check.tick_event(612, 600)))["elapsed"] == 600  # never past the end
    for line in ("Accuracy on the public test slice: 10.2% mixed error rate", "12", "[1, 2]", "{}", "  2:30 of 10:00"):
        assert check.progress_of(line) is None
    assert check.tick_line(150, 600) == "  2:30 of 10:00"  # what a console shows instead


def test_the_report_gives_each_run_s_speed_the_accuracy_and_the_advice_with_numbers_only():
    done = [measured(2, BOTH, 0.7), measured(1, BOTH, 0.45)]
    text = check.report_text(done, check.recommend(done), "X-ASR-zh-en, streaming, 480 ms chunks", "Test CPU", 8, 600)
    assert "X-ASR-zh-en" in text and "Test CPU, 8 logical processors" in text and "for 10 minutes." in text
    assert "real-time factor 0.70" in text and "0.45" in text and "10.2% mixed error rate" in text
    assert "480 ms, the only size this version ships" in text
    assert text.index("Run 1") < text.index("Run 2") < text.index("Recommendation")


def test_the_saved_result_holds_numbers_and_settings_never_text():
    done = [measured(2, BOTH, 0.2)]
    saved = check.result_record(done, check.recommend(done), "x-asr-zh-en-480ms", "Test CPU", 8, 600)
    assert saved["minutes_per_run"] == 10
    assert saved["recommendation"] == {"passed": True, "threads": 2, "one_source": False}
    assert saved["runs"][0]["threads"] == 2 and saved["runs"][0]["real_time_factors"] == {PC_AUDIO: 0.2, MICROPHONE: 0.2}
    assert "早上" not in str(saved) and "good" not in str(saved)
