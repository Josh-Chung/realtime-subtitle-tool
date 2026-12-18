"""Test my PC's window (RE6, DI4): started by the user, followed line by line, its advice applied in one click."""

import copy
import json
import sys
from pathlib import Path

import pytest

from realtime_subtitles.infra.settings import load_defaults
from realtime_subtitles.infra.wording import ENGLISH
from realtime_subtitles.pctest import test_my_pc as check
from realtime_subtitles.ui import test_my_pc_window as module

BOTH = check.BOTH


def record(threads=2, one_source=False, passed=True, advice="This PC keeps up with the default settings: 2 threads, both sources."):
    return {"recommendation": {"passed": passed, "threads": threads, "one_source": one_source}, "advice": advice,
            "details": ["Model: X-ASR", "", "Run 1, 2 threads, both sources: real-time factor 0.21 PC audio -- keeps up",
                        "Accuracy on the public test slice: 10.2% mixed error rate"]}


def progress(*events):
    return [check.progress_line(event) for event in events]


class FakeCheck:
    """Stands in for the hidden --test-my-pc process: prints its lines, writes its report, ends with its code."""

    def __init__(self, lines=(), code=0, report=None):
        self.lines, self.code, self.report = list(lines), code, report
        self.terminated, self.started = False, []

    def __call__(self, report_path: Path):
        self.started.append(report_path)
        if self.report is not None and self.code == 0:
            report_path.write_text(json.dumps(self.report), encoding="utf-8")
        return self

    @property
    def stdout(self):
        return iter(line + "\n" for line in self.lines)

    def wait(self):
        return self.code

    def terminate(self):
        self.terminated, self.code = True, 1


class Later:
    """A runner that holds the watching work until the test lets it run: the test is 'still running' meanwhile."""

    def __init__(self):
        self.work = []

    def __call__(self, work):
        self.work.append(work)

    def finish(self):
        self.work.pop()()


@pytest.fixture
def make(qapp, monkeypatch, tmp_path):
    monkeypatch.setattr(module.tempfile, "tempdir", str(tmp_path))  # a test left running never litters the real temp
    made = []

    def make(fake=None, runner=lambda work: work(), threads=2):
        settings = copy.deepcopy(load_defaults())
        settings["recognition"]["threads"] = threads
        fake = fake or FakeCheck(report=record())
        window = module.TestMyPcWindow(settings, spawn=fake, runner=runner)
        window.fake, window.changes = fake, []
        window.changed.connect(lambda *change: window.changes.append(change))
        window.open()
        made.append(window)
        return window

    yield make
    for window in made:
        window.close()


def test_it_says_what_it_does_and_starts_nothing_until_asked(make):
    window = make()
    assert "10 minutes" in window.intro.text() and "30" in window.intro.text()
    assert window.action.text() == "Start" and window.action.isEnabled() and window.bar.isHidden()
    assert window.fake.started == []


def test_the_bar_follows_the_runs_and_the_clock_the_test_prints(make):
    runner = Later()
    lines = progress(check.run_event(1, check.Setup(2, BOTH)), check.tick_event(150, 600))
    window = make(fake=FakeCheck(lines, report=record()), runner=runner)
    window.action.click()
    assert window.cancel.isVisible() and not window.bar.isHidden() and window.action.isHidden()
    for line in lines:
        window._line.emit(line)
    assert window.bar.value() == window.bar.maximum() // 4
    assert "Run 1 of up to 3: 2 threads, both sources" in window.status.text() and "2:30 of 10:00" in window.status.text()


def test_when_it_ends_the_advice_comes_first_with_the_numbers_below(make):
    window = make()
    window.action.click()
    assert window.advice.text().startswith("This PC keeps up") and not window.advice.isHidden()
    assert window.intro.isHidden() and window.offers.isHidden()  # nothing above the advice, nothing to click
    assert "real-time factor 0.21" in window.details.text() and "10.2% mixed error rate" in window.details.text()
    assert window.advice.text() not in window.details.text()  # said once, at the top
    assert window.apply.isHidden() and window.action.text() == "Start again" and window.cancel.isHidden()


def test_advice_for_other_threads_is_applied_in_one_click_through_the_settings(make):
    window = make(fake=FakeCheck(report=record(threads=1, advice="Use 1 thread (Settings, Sources, Recognition).")))
    window.action.click()
    assert window.apply.text() == "Use 1 thread" and not window.apply.isHidden()
    window.apply.click()
    assert window.changes == [("recognition", "threads", 1)] and window.apply.isHidden()


def test_advice_for_the_default_when_this_pc_uses_1_thread_offers_2_threads(make):
    window = make(threads=1)
    window.action.click()
    assert window.apply.text() == "Use 2 threads" and not window.apply.isHidden()


@pytest.mark.parametrize("source", [check.PC_AUDIO, check.MICROPHONE])
def test_when_one_source_keeps_up_the_user_picks_which_to_turn_off_in_one_click(make, source):
    window = make(fake=FakeCheck(report=record(threads=1, one_source=True, advice="Run one source at a time, with 1 thread.")))
    window.action.click()
    assert window.apply.isHidden() and all(not button.isHidden() for button in window.turn_off.values())
    assert not window.offers.isHidden()
    window.turn_off[source].click()
    assert window.changes == [("recognition", "threads", 1), ("sources", source, False)]
    assert all(button.isHidden() for button in window.turn_off.values()) and "switched off" in window.status.text()


def test_one_source_with_the_threads_already_in_use_changes_only_the_source(make):
    window = make(fake=FakeCheck(report=record(threads=2, one_source=True, advice="Run one source at a time, with 2 threads.")))
    window.action.click()
    window.turn_off[check.MICROPHONE].click()
    assert window.changes == [("sources", check.MICROPHONE, False)]


def test_a_pc_too_slow_even_for_one_source_gets_the_advice_and_nothing_to_click(make):
    window = make(fake=FakeCheck(report=record(threads=1, one_source=True, passed=False, advice="This PC is too slow.")))
    window.action.click()
    assert window.advice.text() == "This PC is too slow." and window.apply.isHidden()
    assert all(button.isHidden() for button in window.turn_off.values())


def test_threads_changed_elsewhere_are_known_here_without_being_sent_back(make):
    window = make(fake=FakeCheck(report=record(threads=1)))
    window.reflect("recognition", "threads", 1)
    window.action.click()
    assert window.apply.isHidden() and window.changes == []


def test_cancel_ends_the_test_process_and_says_nothing_changed(make):
    runner = Later()
    window = make(fake=FakeCheck(progress(check.run_event(1, check.Setup(2, BOTH)))), runner=runner)
    window.action.click()
    window.cancel.click()
    runner.finish()
    assert window.fake.terminated and "Test stopped. Nothing was changed." in window.status.text()
    assert window.action.text() == "Start again" and window.advice.isHidden() and window.changes == []


def test_closing_the_window_ends_a_running_test(make):
    runner = Later()
    window = make(runner=runner)
    window.action.click()
    window.close()
    assert window.fake.terminated


def test_it_will_not_start_while_a_session_runs_and_warns_if_one_starts_during_the_test(make):
    window = make()
    window.set_running(True)
    assert not window.action.isEnabled() and "Stop the session first" in window.warning.text()
    window.set_running(False)
    assert window.action.isEnabled() and window.warning.isHidden()
    runner = Later()
    window._runner = runner
    window.action.click()
    window.set_running(True)
    assert "A session started during the test" in window.warning.text()


def test_a_test_that_fails_shows_what_it_printed_last(make):
    window = make(fake=FakeCheck(["The speech model is not downloaded yet: run --download-model."], code=1))
    window.action.click()
    assert "speech model is not downloaded yet" in window.warning.text() and window.advice.isHidden()
    assert window.action.text() == "Try again"


def test_the_hidden_program_is_the_console_program_in_the_build_and_the_module_from_source(monkeypatch, tmp_path):
    report = tmp_path / "report.json"
    monkeypatch.delattr(sys, "frozen", raising=False)
    asked = ["--test-my-pc", "--report", str(report), "--language", ENGLISH]  # it reports in the window's language
    assert module.check_command(report)[1:] == ["-m", "realtime_subtitles.app.main", *asked]
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "RealtimeSubtitles.exe"))
    assert module.check_command(report) == [str(tmp_path / "RealtimeSubtitles-cli.exe"), *asked]
    spec = (Path(__file__).resolve().parents[2] / "packaging" / "realtime_subtitles.spec").read_text(encoding="utf-8")
    assert f'name="{module.CLI_PROGRAM.removesuffix(".exe")}",\n    console=True' in spec
