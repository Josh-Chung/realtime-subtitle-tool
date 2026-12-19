"""Microsoft Translator against a local stub server (TR4, TR7, TR8; M4 gate).

The stub plays the Text Translation API version 2026-06-06 on 127.0.0.1: it
records each request and answers as a test tells it to.
"""

import queue
import socket
import time
from datetime import date

import pytest

from realtime_subtitles.pipeline.coordinator import Line
from realtime_subtitles.recognition.engine import FINAL, MICROPHONE, RecognitionEvent
from realtime_subtitles.translation.microsoft import MicrosoftTranslator
from realtime_subtitles.translation.provider import (KeyRejected, ProviderError, QuotaExceeded, RateLimited, Refused,
                                                     TranslationRequest)
from realtime_subtitles.translation.quota import Usage
from realtime_subtitles.translation.translator import Translator

KEY = "stub-key-0123456789abcdef"


def translated(record):
    """The real service's answer: the text marked with its target, billed by its length."""
    text = record["body"]["inputs"][0]["text"]
    target = record["body"]["inputs"][0]["targets"][0]["language"]
    body = {"value": [{"translations": [{"text": f"<{target}> {text}", "language": target}]}]}
    return 200, {"X-metered-usage": str(len(text))}, body


@pytest.fixture
def stub(stub_server):
    return lambda respond=translated: stub_server(respond)


def error(status, code, headers=None):
    return lambda record: (status, headers or {}, {"error": {"code": code, "message": "stub error"}})


def request(text="hello there", source="en", target="zh"):
    return TranslationRequest(text, source, target, context=("an earlier line",))


def test_a_final_is_sent_as_the_2026_06_06_api_asks(stub):
    server = stub()
    reply = MicrosoftTranslator(KEY, endpoint=server.url).translate(request(), timeout=2.0)
    record = server.records[0]
    assert record["path"] == "/translate" and record["query"] == {"api-version": ["2026-06-06"]}
    assert record["headers"]["Ocp-Apim-Subscription-Key"] == KEY
    assert "Ocp-Apim-Subscription-Region" not in record["headers"]  # a Global resource needs none
    assert record["body"] == {"inputs": [{"text": "hello there", "language": "en", "targets": [{"language": "zh-Hans"}]}]}
    assert (reply.text, reply.characters) == ("<zh-Hans> hello there", 11)


def test_a_connection_stays_open_through_a_pause_in_speech(stub_server, monkeypatch):
    """httpx2 closes an idle connection after 5 s by default, and a new one cost 1.5-2 s from this PC against 0.27 s
    on an open one (docs/test_report.md, 2026-12-14): a pause between finals must not close it."""
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")  # a proxy set in Windows would stand between, and close it itself
    server = stub_server(translated, keep_alive=True)
    translator = MicrosoftTranslator(KEY, endpoint=server.url)
    try:
        translator.translate(request(), timeout=2.0)
        time.sleep(6.0)  # longer than httpx2's default
        translator.translate(request(), timeout=2.0)
    finally:
        translator.close()
    assert (len(server.records), server.connections) == (2, 1)


def test_chinese_goes_out_as_zh_hans_and_a_region_is_sent_when_set(stub):
    server = stub()
    MicrosoftTranslator(KEY, region="eastasia", endpoint=server.url).translate(request("你好", "zh", "en"), timeout=2.0)
    record = server.records[0]
    assert record["headers"]["Ocp-Apim-Subscription-Region"] == "eastasia"
    assert record["body"]["inputs"][0]["language"] == "zh-Hans"
    assert record["body"]["inputs"][0]["targets"] == [{"language": "en"}]


def test_without_a_metered_header_the_characters_are_counted_locally(stub):
    server = stub(lambda record: (200, {}, {"value": [{"translations": [{"text": "你好", "language": "zh-Hans"}]}]}))
    assert MicrosoftTranslator(KEY, endpoint=server.url).translate(request("hello"), timeout=2.0).characters == 5


@pytest.mark.parametrize("respond, raised", [
    (error(403, 403001), QuotaExceeded),
    (error(401, 401000), KeyRejected),
    (error(403, 403000), KeyRejected),
    (error(400, 400019), Refused),
    (error(503, 503000), ProviderError),
    (lambda record: (200, {}, {"value": [{"translations": [{"text": "", "language": "zh-Hans"}]}]}), Refused),
    (lambda record: (200, {}, b"<html>a proxy page</html>"), ProviderError),
], ids=["free limit", "bad key", "not allowed", "bad request", "unavailable", "empty", "not json"])
def test_each_answer_becomes_the_right_kind_of_failure(stub, respond, raised):
    server = stub(respond)
    with pytest.raises(raised) as caught:
        MicrosoftTranslator(KEY, endpoint=server.url).translate(request(), timeout=2.0)
    assert type(caught.value) is raised
    assert KEY not in str(caught.value) and "hello" not in str(caught.value)


def test_a_rate_limit_carries_its_wait(stub):
    with pytest.raises(RateLimited) as caught:
        MicrosoftTranslator(KEY, endpoint=stub(error(429, 429001, {"Retry-After": "2"})).url).translate(request(), timeout=2.0)
    assert caught.value.retry_after == 2.0
    with pytest.raises(RateLimited) as caught:
        MicrosoftTranslator(KEY, endpoint=stub(error(429, 429000)).url).translate(request(), timeout=2.0)
    assert caught.value.retry_after is None


def test_a_hanging_server_is_cut_by_the_timeout(stub):
    def hang(record):
        time.sleep(1.5)
        return translated(record)

    started = time.monotonic()
    with pytest.raises(ProviderError) as caught:
        MicrosoftTranslator(KEY, endpoint=stub(hang).url).translate(request(), timeout=0.3)
    assert caught.value.retry and time.monotonic() - started < 1.0


def test_no_server_is_a_failure_worth_retrying():
    with socket.socket() as closed:
        closed.bind(("127.0.0.1", 0))
        port = closed.getsockname()[1]
    with pytest.raises(ProviderError) as caught:
        MicrosoftTranslator(KEY, endpoint=f"http://127.0.0.1:{port}").translate(request(), timeout=1.0)
    assert caught.value.retry


def test_the_counter_matches_the_characters_sent(stub, tmp_path):
    server, inbox = stub(), queue.Queue()
    usage = Usage(tmp_path / "usage.json", today=lambda: date(2026, 12, 10))
    translator = Translator(MicrosoftTranslator(KEY, endpoint=server.url), ("en", "zh"), usage=usage)
    translator.start()
    texts = ["hello there", "这个 PR 我等下 review", "a third line", "好的"]
    for number, text in enumerate(texts, 1):
        translator.translate(Line(number, RecognitionEvent(FINAL, text, MICROPHONE, 0.0, 1.0, "")), inbox.put)
    replies = [inbox.get(timeout=5.0) for _ in texts]
    translator.stop()
    assert all(reply.text for reply in replies)
    sent = sum(len(record["body"]["inputs"][0]["text"]) for record in server.records)
    assert usage.counts("microsoft")["characters"] == sent == sum(map(len, texts))


def languages_or_translated(record):
    """The real service: the language list for a GET to /languages, with its ETag; a translation otherwise."""
    if record["path"] == "/languages":
        return 200, {"ETag": '"v1"'}, {"translation": {"en": {"name": "English"}}}
    return translated(record)


def test_a_warm_up_keeps_the_translation_s_connection_open_and_sends_no_key_and_no_text(stub_server, monkeypatch):
    """#7, Josh's choice B: a lookup's connection is kept open by asking for the language list, which "isn't required"
    to carry a key (Microsoft's languages page, updated 2026-12-16, read 2026-12-19); its ETag makes the next one a
    304 with no body."""
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")  # a proxy set in Windows would stand between, and close it itself
    server = stub_server(languages_or_translated, keep_alive=True)
    translator = MicrosoftTranslator(KEY, region="eastasia", endpoint=server.url)
    try:
        assert translator.warm(timeout=2.0) is True
        assert translator.warm(timeout=2.0) is True
        translator.translate(request(), timeout=2.0)
    finally:
        translator.close()
    first, second, translation = server.records
    assert (first["method"], first["path"], first["query"], first["body"]) == \
        ("GET", "/languages", {"api-version": ["3.0"], "scope": ["translation"]}, None)
    for record in (first, second):
        assert "Ocp-Apim-Subscription-Key" not in record["headers"]
        assert "Ocp-Apim-Subscription-Region" not in record["headers"]
    assert "If-None-Match" not in first["headers"] and second["headers"]["If-None-Match"] == '"v1"'
    assert translation["headers"]["Ocp-Apim-Subscription-Key"] == KEY
    assert translation["headers"]["Ocp-Apim-Subscription-Region"] == "eastasia"
    assert server.connections == 1  # the warm-ups opened the very connection the translation then used


@pytest.mark.parametrize("keep_alive, opened", [(True, [1, 1, 1]), (False, [1, 2, 3])])
def test_the_connections_opened_are_counted_so_the_log_can_tell_a_held_one(stub_server, monkeypatch, keep_alive, opened):
    """#7: whether keep-warm held the connection was not to be seen in the log; the count staying the same shows it."""
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    server = stub_server(languages_or_translated, keep_alive=keep_alive)  # without it, the server closes after each answer
    translator = MicrosoftTranslator(KEY, endpoint=server.url)
    counts = []
    try:
        assert translator.connections == 0
        for send in (lambda: translator.translate(request(), timeout=2.0), lambda: translator.warm(timeout=2.0),
                     lambda: translator.translate(request(), timeout=2.0)):
            send()
            counts.append(translator.connections)
    finally:
        translator.close()
    assert counts == opened and server.connections == opened[-1]


def test_a_warm_up_that_finds_no_server_raises_nothing_and_says_so():
    """A failed warm-up costs only the next lookup's speed."""
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        port = unused.getsockname()[1]
    assert MicrosoftTranslator(KEY, endpoint=f"http://127.0.0.1:{port}").warm(timeout=1.0) is False
