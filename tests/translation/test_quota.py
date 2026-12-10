"""Usage, the free monthly limit and the pause (TR7), and no automatic switch to a paid provider (B2; M4 gate)."""

import json
import queue
import re
import threading
import time
from datetime import date
from pathlib import Path

import pytest

from realtime_subtitles.infra import log
from realtime_subtitles.pipeline.coordinator import NOT_TRANSLATED, Coordinator, Line
from realtime_subtitles.recognition.engine import FINAL, MICROPHONE, RecognitionEvent
from realtime_subtitles.translation.provider import KeyRejected, ProviderReply, QuotaExceeded
from realtime_subtitles.translation.quota import Usage
from realtime_subtitles.translation.translator import KEY_REJECTED, PAUSED, RESUMED, WARNED, Translator

PAIR = ("en", "zh")
FAST = dict(line_seconds=2.0, attempt_seconds=0.4, backoff=(0.05, 0.1), min_attempt_seconds=0.1)
TODAY = date(2026, 12, 10)
SRC = Path(__file__).resolve().parents[2] / "src" / "realtime_subtitles"


class StubProvider:
    """Records every request; answers with behave(request) -- a ProviderReply, or an exception to raise."""

    label = "Microsoft Translator"

    def __init__(self, behave=None, name="microsoft"):
        self.name = name
        self.texts = []
        self._lock = threading.Lock()
        self._behave = behave or (lambda request: ProviderReply(f"<{request.target}>", characters=len(request.text)))

    def translate(self, request, timeout):
        with self._lock:
            self.texts.append(request.text)
        answer = self._behave(request)
        if isinstance(answer, Exception):
            raise answer
        return answer


def line(number: int, text: str) -> Line:
    return Line(number, RecognitionEvent(FINAL, text, MICROPHONE, 0.0, 1.0, ""))


@pytest.fixture
def usage_path(tmp_path):
    return tmp_path / "usage.json"


@pytest.fixture
def make_translator():
    made = []

    def make(provider, usage, notices=None):
        translator = Translator(provider, PAIR, usage=usage, notify=(notices or queue.Queue()).put, **FAST)
        translator.start()
        made.append(translator)
        return translator

    yield make
    for translator in made:
        translator.stop()


@pytest.fixture
def log_lines(tmp_path):
    path = log.start_log_file(tmp_path / "logs")

    def read():
        for handler in log._logger.handlers:
            handler.flush()
        return path.read_text(encoding="utf-8").splitlines()

    yield read
    log.stop_log_file()


def answers(inbox: queue.Queue, count: int) -> dict[int, str | None]:
    return dict((reply.number, reply.text) for reply in (inbox.get(timeout=3.0) for _ in range(count)))


def kinds(notices: queue.Queue) -> list[str]:
    return [notice.kind for notice in list(notices.queue)]


# counting what is sent


def test_usage_is_counted_per_provider_per_month_and_kept(usage_path):
    usage = Usage(usage_path, today=lambda: TODAY)
    usage.add("microsoft", ProviderReply("x", characters=120))
    usage.add("microsoft", ProviderReply("x", characters=30))
    usage.add("claude", ProviderReply("x", input_tokens=400, output_tokens=25))
    again = Usage(usage_path, today=lambda: TODAY)
    assert again.counts("microsoft")["characters"] == 150
    assert (again.counts("claude")["input_tokens"], again.counts("claude")["output_tokens"]) == (400, 25)
    assert Usage(usage_path, today=lambda: date(2027, 1, 2)).counts("microsoft")["characters"] == 0


def test_the_usage_file_holds_counts_never_text(usage_path):
    usage = Usage(usage_path, today=lambda: TODAY)
    usage.add("microsoft", ProviderReply("一句私人的话 a private sentence", characters=24))
    usage.pause("microsoft")
    stored = usage_path.read_text(encoding="utf-8")
    assert "private" not in stored and "私人" not in stored
    json.loads(stored)


def test_a_damaged_usage_file_starts_again_at_zero(usage_path):
    usage_path.write_text("{not json", encoding="utf-8")
    assert Usage(usage_path, today=lambda: TODAY).counts("microsoft")["characters"] == 0


def test_the_counter_matches_the_characters_sent_from_three_threads(usage_path, make_translator):
    provider = StubProvider()
    usage, inbox = Usage(usage_path, today=lambda: TODAY), queue.Queue()
    translator = make_translator(provider, usage)
    texts = [f"line number {n} 第{n}句" for n in range(20)]
    for number, text in enumerate(texts, 1):
        translator.translate(line(number, text), inbox.put)
    answers(inbox, 20)
    assert usage.counts("microsoft")["characters"] == sum(len(text) for text in provider.texts) == sum(map(len, texts))


# the warning and the pause


def test_crossing_90_percent_warns_once(usage_path, make_translator):
    usage, notices, inbox = Usage(usage_path, limits={"microsoft": 100}, today=lambda: TODAY), queue.Queue(), queue.Queue()
    translator = make_translator(StubProvider(), usage, notices)
    for number in range(1, 5):
        translator.translate(line(number, "x" * 30), inbox.put)  # 30, 60, 90, 120 characters
        answers(inbox, 1)
    assert kinds(notices) == [WARNED]
    assert "90%" in notices.queue[0].message
    assert Usage(usage_path, limits={"microsoft": 100}, today=lambda: TODAY).add("microsoft", ProviderReply("x", characters=1)) is False


def test_the_free_limit_pauses_translation_and_subtitles_continue(usage_path, make_translator):
    provider = StubProvider(lambda request: QuotaExceeded())
    usage, notices, inbox, ui = Usage(usage_path, today=lambda: TODAY), queue.Queue(), queue.Queue(), queue.Queue()
    translator = make_translator(provider, usage, notices)
    coordinator = Coordinator(ui, lambda l: translator.translate(l, inbox.put), echo_guard=None)
    coordinator.handle(RecognitionEvent(FINAL, "the first line", MICROPHONE, 0.0, 1.0, ""))
    coordinator.handle(inbox.get(timeout=3.0))
    assert kinds(notices) == [PAUSED]
    assert notices.queue[0].message == ("Free translation limit reached for this month. Translation is paused "
                                        "until about 2027-01-01; original subtitles continue.")
    for text in ["the second line", "the third line"]:
        coordinator.handle(RecognitionEvent(FINAL, text, MICROPHONE, 0.0, 1.0, ""))
        coordinator.handle(inbox.get(timeout=0.1))  # answered at once, without a request
    assert provider.texts == ["the first line"]
    finished = [item for item in list(ui.queue) if isinstance(item, Line) and item.status == NOT_TRANSLATED]
    assert [item.final.text for item in finished] == ["the first line", "the second line", "the third line"]


def test_three_403s_in_flight_give_one_pause_and_one_notice(usage_path, make_translator):
    gate = threading.Barrier(3)

    def together(request):
        gate.wait(timeout=2.0)  # all three requests are in flight before any answer arrives
        return QuotaExceeded()

    usage, notices, inbox = Usage(usage_path, today=lambda: TODAY), queue.Queue(), queue.Queue()
    translator = make_translator(StubProvider(together), usage, notices)
    for number in range(1, 4):
        translator.translate(line(number, f"line {number}"), inbox.put)
    assert answers(inbox, 3) == {1: None, 2: None, 3: None}
    assert kinds(notices) == [PAUSED]


def test_the_pause_is_kept_for_the_next_session(usage_path, make_translator):
    Usage(usage_path, today=lambda: TODAY).pause("microsoft")
    provider = StubProvider(lambda request: QuotaExceeded())
    notices, inbox = queue.Queue(), queue.Queue()
    translator = make_translator(provider, Usage(usage_path, today=lambda: TODAY), notices)
    time.sleep(0.2)  # the session-start check has run
    translator.translate(line(1, "a new line"), inbox.put)
    assert answers(inbox, 1) == {1: None}
    assert provider.texts == ["Hello"]  # only the check; the line sent nothing
    assert kinds(notices) == [PAUSED]


def test_a_session_start_check_resumes_translation_once_the_limit_resets(usage_path, make_translator):
    Usage(usage_path, today=lambda: TODAY).pause("microsoft")
    provider, notices, inbox = StubProvider(), queue.Queue(), queue.Queue()
    usage = Usage(usage_path, today=lambda: TODAY)
    translator = make_translator(provider, usage, notices)
    time.sleep(0.2)
    assert kinds(notices) == [RESUMED]
    assert usage.paused_until("microsoft") is None
    translator.translate(line(1, "a new line"), inbox.put)
    assert answers(inbox, 1) == {1: "<zh>"}
    assert provider.texts == ["Hello", "a new line"]


def test_an_unpaused_session_start_sends_no_check(usage_path, make_translator):
    provider, inbox = StubProvider(), queue.Queue()
    translator = make_translator(provider, Usage(usage_path, today=lambda: TODAY))
    time.sleep(0.2)
    translator.translate(line(1, "a new line"), inbox.put)
    assert answers(inbox, 1) == {1: "<zh>"}
    assert provider.texts == ["a new line"]  # no "Hello" check went first


def test_a_rejected_key_is_reported_once(usage_path, make_translator):
    notices, inbox = queue.Queue(), queue.Queue()
    translator = make_translator(StubProvider(lambda request: KeyRejected()), Usage(usage_path, today=lambda: TODAY), notices)
    for number in range(1, 4):
        translator.translate(line(number, f"line {number}"), inbox.put)
    answers(inbox, 3)
    assert kinds(notices) == [KEY_REJECTED]
    assert "Microsoft Translator" in notices.queue[0].message


def test_the_pause_is_logged_without_text(usage_path, make_translator, log_lines):
    inbox = queue.Queue()
    translator = make_translator(StubProvider(lambda request: QuotaExceeded()), Usage(usage_path, today=lambda: TODAY))
    translator.translate(line(1, "a private sentence"), inbox.put)
    answers(inbox, 1)
    logged = "\n".join(log_lines())
    assert "translation_paused" in logged and "provider=\"microsoft\"" in logged
    assert "private" not in logged


# B2: no automatic switch to a paid provider


def test_nothing_in_the_app_switches_provider_by_itself():
    """Only the user's click in the switch window reaches set_provider: one path, checked link by link."""
    callers = {path.relative_to(SRC).as_posix() for path in SRC.rglob("*.py")
               if re.search(r"\.set_provider\(", path.read_text(encoding="utf-8"))}
    assert callers <= {"app/controller.py", "app/live.py"}
    live_code = (SRC / "app" / "live.py").read_text(encoding="utf-8")
    assert re.findall(r"def (\w+)\(.*?\n(?:(?!    def ).*\n)*?.*\.set_provider\(", live_code) == ["set_provider"]
    controller_code = (SRC / "app" / "controller.py").read_text(encoding="utf-8")
    assert re.findall(r"def (\w+)\(.*?\n(?:(?!    def ).*\n)*?.*\.set_provider\(", controller_code) == ["_switch_task"]
    assert re.findall(r"def (\w+)\(.*?\n(?:(?!    def ).*\n)*?.*_switch_task\b", controller_code) == ["switch_translator"]
    method = r"(?:def |\.)switch_translator\b(?!\s+import)"  # the controller's method, not the window's module
    users = {path.relative_to(SRC).as_posix(): re.findall(f".*{method}.*", path.read_text(encoding="utf-8"))
             for path in SRC.rglob("*.py")}
    assert {name: lines for name, lines in users.items() if lines} == {
        "app/controller.py": ["    def switch_translator(self, provider: str) -> None:"],
        "app/gui.py": ["    switch_window.chosen.connect(controller.switch_translator)  # B2: only the user's click switches"],
    }
    translator_code = (SRC / "translation" / "translator.py").read_text(encoding="utf-8")
    assert len(re.findall(r"self\._provider\s*=(?!=)", translator_code)) == 2  # __init__ and set_provider only
