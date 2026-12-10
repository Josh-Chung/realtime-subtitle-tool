"""The translator: finals only, its own threads, retries and the per-line limit (TR1, TR5, TR8; M4 gate).

Every test runs against a stub provider. Times are shortened: a line's limit
is 2 s and an attempt's 0.4 s, where the app uses 10 s and 5 s.
"""

import queue
import threading
import time

import pytest

from realtime_subtitles.infra import log
from realtime_subtitles.pipeline.coordinator import NOT_TRANSLATED, TRANSLATED, Coordinator, Line, Translation
from realtime_subtitles.recognition.engine import FINAL, MICROPHONE, PARTIAL, PC_AUDIO, RecognitionEvent
from realtime_subtitles.translation.provider import KeyRejected, ProviderError, ProviderReply, RateLimited
from realtime_subtitles.translation.translator import Translator

PAIR = ("en", "zh")
FAST = dict(line_seconds=2.0, attempt_seconds=0.4, backoff=(0.05, 0.1), min_attempt_seconds=0.1)


class StubProvider:
    """Records every attempt; answers with behave(request, timeout, attempt number for that text)."""

    name = "stub"
    label = "Stub"

    def __init__(self, behave=None):
        self.attempts = []  # (time, request, timeout)
        self._lock = threading.Lock()
        self._behave = behave or (lambda request, timeout, attempt: ProviderReply(f"<{request.target}> {request.text}"))

    def translate(self, request, timeout):
        with self._lock:
            self.attempts.append((time.monotonic(), request, timeout))
            attempt = sum(1 for _, r, _ in self.attempts if r.text == request.text)
        return self._behave(request, timeout, attempt)

    def texts(self) -> list[str]:
        with self._lock:
            return [request.text for _, request, _ in self.attempts]


def hang(request, timeout, attempt):
    time.sleep(timeout)  # a request that never answers, cut by its timeout
    raise ProviderError("timed out")


def event(kind: str, text: str, source: str = MICROPHONE, language: str = "") -> RecognitionEvent:
    return RecognitionEvent(kind, text, source, 0.0, 1.0, language)


def line(number: int, text: str, source: str = MICROPHONE) -> Line:
    return Line(number, event(FINAL, text, source))


@pytest.fixture
def make_translator():
    made = []

    def make(provider, **settings):
        translator = Translator(provider, PAIR, **{**FAST, **settings})
        translator.start()
        made.append(translator)
        return translator

    yield make
    for translator in made:
        translator.stop()


@pytest.fixture
def log_lines(tmp_path):
    path = log.start_log_file(tmp_path)

    def read():
        for handler in log._logger.handlers:
            handler.flush()
        return path.read_text(encoding="utf-8").splitlines()

    yield read
    log.stop_log_file()


def replies_from(inbox: queue.Queue, count: int, timeout: float = 3.0) -> dict[int, str | None]:
    got = {}
    for _ in range(count):
        reply = inbox.get(timeout=timeout)
        got[reply.number] = reply.text
    return got


# TR1: finals only


def test_only_finals_reach_the_translator(make_translator):
    provider = StubProvider()
    translator = make_translator(provider)
    ui, inbox = queue.Queue(), queue.Queue()
    coordinator = Coordinator(ui, lambda l: translator.translate(l, inbox.put), echo_guard=None)
    for item in [event(PARTIAL, "so the"), event(PARTIAL, "so the next"), event(FINAL, "so the next step"),
                 event(PARTIAL, "好", PC_AUDIO), event(FINAL, "好的我们开始", PC_AUDIO)]:
        coordinator.handle(item)
    for reply in replies_from(inbox, 2).items():
        coordinator.handle(Translation(*reply))
    assert sorted(provider.texts()) == sorted(["so the next step", "好的我们开始"])
    shown = [item for item in list(ui.queue) if isinstance(item, Line) and item.status == TRANSLATED]
    assert {item.translation for item in shown} == {"<zh> so the next step", "<en> 好的我们开始"}


def test_a_request_carries_the_direction_rule(make_translator):
    provider = StubProvider()
    inbox = queue.Queue()
    make_translator(provider).translate(line(1, "这个 PR 我等下 review"), inbox.put)
    assert replies_from(inbox, 1) == {1: "<en> 这个 PR 我等下 review"}
    request = provider.attempts[0][1]
    assert (request.source, request.target) == ("zh", "en")


def test_a_tie_follows_the_same_sources_previous_line(make_translator):
    provider = StubProvider()
    translator, inbox = make_translator(provider), queue.Queue()
    translator.translate(line(1, "I'll be there"), inbox.put)
    translator.translate(line(2, "好的", PC_AUDIO), inbox.put)
    translator.translate(line(3, "OK 好"), inbox.put)  # a tie: the microphone's last line was English
    replies_from(inbox, 3)
    sources = {request.text: request.source for _, request, _ in provider.attempts}
    assert sources["OK 好"] == "en"


def test_a_request_carries_the_last_three_finals_as_context(make_translator):
    provider = StubProvider()
    translator, inbox = make_translator(provider), queue.Queue()
    texts = ["one", "two", "three", "four", "five"]
    for number, text in enumerate(texts, 1):
        translator.translate(line(number, text, MICROPHONE if number % 2 else PC_AUDIO), inbox.put)
    replies_from(inbox, 5)
    context = {request.text: request.context for _, request, _ in provider.attempts}
    assert context["one"] == ()
    assert context["five"] == ("two", "three", "four")


# TR8: failures, retries and the per-line limit


def test_a_timing_out_provider_marks_the_line_not_translated(make_translator):
    provider = StubProvider(hang)
    inbox = queue.Queue()
    make_translator(provider).translate(line(1, "hello there"), inbox.put)
    assert replies_from(inbox, 1) == {1: None}
    assert 1 <= len(provider.attempts) <= 3
    assert all(timeout <= FAST["attempt_seconds"] for _, _, timeout in provider.attempts)


def test_the_line_shows_not_translated_through_the_coordinator(make_translator):
    translator, ui, inbox = make_translator(StubProvider(hang)), queue.Queue(), queue.Queue()
    coordinator = Coordinator(ui, lambda l: translator.translate(l, inbox.put), echo_guard=None)
    coordinator.handle(event(FINAL, "hello there"))
    coordinator.handle(inbox.get(timeout=3.0))
    assert [item.status for item in list(ui.queue)] == ["pending", NOT_TRANSLATED]


def test_a_failure_is_retried_up_to_three_attempts_in_all(make_translator):
    def fail_twice(request, timeout, attempt):
        if attempt < 3:
            raise ProviderError("connection reset")
        return ProviderReply("你好")

    provider, inbox = StubProvider(fail_twice), queue.Queue()
    make_translator(provider).translate(line(1, "hello"), inbox.put)
    assert replies_from(inbox, 1) == {1: "你好"}
    assert len(provider.attempts) == 3

    always, inbox = StubProvider(lambda r, t, a: (_ for _ in ()).throw(ProviderError("down"))), queue.Queue()
    make_translator(always).translate(line(2, "hello"), inbox.put)
    assert replies_from(inbox, 1) == {2: None}
    assert len(always.attempts) == 3


def test_a_rejected_key_is_not_retried(make_translator):
    def rejected(request, timeout, attempt):
        raise KeyRejected("401")

    provider, inbox = StubProvider(rejected), queue.Queue()
    make_translator(provider).translate(line(1, "hello"), inbox.put)
    assert replies_from(inbox, 1) == {1: None}
    assert len(provider.attempts) == 1


def test_recognition_is_unaffected_while_the_provider_hangs(make_translator):
    translator, ui, inbox = make_translator(StubProvider(hang)), queue.Queue(), queue.Queue()
    coordinator = Coordinator(ui, lambda l: translator.translate(l, inbox.put), echo_guard=None)
    started = time.monotonic()
    for number in range(6):
        coordinator.handle(event(FINAL, f"line number {number}"))
    assert time.monotonic() - started < 0.1  # handing a line over never waits for the network
    assert [item.status for item in list(ui.queue)] == ["pending"] * 6
    assert replies_from(inbox, 6) == {number: None for number in range(1, 7)}  # the translator was stuck all along


def test_a_slow_request_does_not_hold_up_the_next_line(make_translator):
    def slow_first(request, timeout, attempt):
        if request.text == "slow":
            return hang(request, timeout, attempt)
        return ProviderReply("快")

    translator, inbox = make_translator(StubProvider(slow_first)), queue.Queue()
    translator.translate(line(1, "slow"), inbox.put)
    started = time.monotonic()
    translator.translate(line(2, "fast"), inbox.put)
    reply = inbox.get(timeout=1.0)
    assert (reply.number, reply.text) == (2, "快")
    assert time.monotonic() - started < 0.2


def test_a_line_past_its_limit_is_given_up_without_a_request(make_translator):
    provider, inbox = StubProvider(hang), queue.Queue()
    translator = make_translator(provider, workers=1, line_seconds=0.5, attempt_seconds=0.4)
    started = time.monotonic()
    translator.translate(line(1, "first"), inbox.put)
    translator.translate(line(2, "second"), inbox.put)  # waits behind the only worker past its own limit
    assert replies_from(inbox, 2) == {1: None, 2: None}
    assert "second" not in provider.texts()
    assert time.monotonic() - started < 1.0


def test_a_rate_limit_delays_every_worker(make_translator):
    def limited_once(request, timeout, attempt):
        if request.text == "first" and attempt == 1:
            raise RateLimited(retry_after=0.3)
        return ProviderReply("ok")

    provider, inbox = StubProvider(limited_once), queue.Queue()
    translator = make_translator(provider)
    translator.translate(line(1, "first"), inbox.put)
    time.sleep(0.05)
    translator.translate(line(2, "second"), inbox.put)
    assert replies_from(inbox, 2) == {1: "ok", 2: "ok"}
    limited_at = provider.attempts[0][0]
    later = [at for at, _, _ in provider.attempts[1:]]
    assert len(later) == 2 and min(later) - limited_at >= 0.29


def test_queued_lines_send_nothing_after_stop(make_translator):
    provider, inbox = StubProvider(hang), queue.Queue()
    translator = make_translator(provider, workers=1)
    for number, text in enumerate(["first", "second", "third"], 1):
        translator.translate(line(number, text), inbox.put)
    time.sleep(0.1)  # the only worker is busy with the first line
    started = time.monotonic()
    translator.stop()
    assert time.monotonic() - started < 1.0
    time.sleep(0.5)
    assert set(provider.texts()) == {"first"}


def test_switching_provider_takes_effect_for_the_next_line(make_translator):
    old, new, inbox = StubProvider(), StubProvider(lambda r, t, a: ProviderReply("新")), queue.Queue()
    translator = make_translator(old)
    translator.translate(line(1, "before"), inbox.put)
    replies_from(inbox, 1)
    translator.set_provider(new)
    translator.translate(line(2, "after"), inbox.put)
    assert replies_from(inbox, 1) == {2: "新"}
    assert old.texts() == ["before"] and new.texts() == ["after"]


def test_a_failed_line_is_logged_without_its_text(make_translator, log_lines):
    inbox = queue.Queue()
    make_translator(StubProvider(hang)).translate(line(1, "a private sentence"), inbox.put)
    replies_from(inbox, 1)
    lines = [l for l in log_lines() if "not_translated" in l]
    assert len(lines) == 1 and "source=microphone" in lines[0] and "error=" in lines[0]
    assert "private" not in "\n".join(log_lines())


def test_a_worker_survives_an_unexpected_error(make_translator, log_lines):
    class Broken(StubProvider):
        label = property(lambda self: 1 / 0)  # reading the label fails: a bug, not a provider error

    provider = Broken(lambda request, timeout, attempt: (_ for _ in ()).throw(KeyRejected("401")))
    translator, inbox = make_translator(provider, workers=1), queue.Queue()
    translator.translate(line(1, "first"), inbox.put)
    assert replies_from(inbox, 1) == {1: None}
    translator.set_provider(StubProvider())
    translator.translate(line(2, "second"), inbox.put)
    assert replies_from(inbox, 1) == {2: "<zh> second"}  # the only worker is still alive
    assert any("not_translated" in l and "ZeroDivisionError" in l for l in log_lines())
