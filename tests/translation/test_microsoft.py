"""Microsoft Translator against a local stub server (TR4, TR7, TR8; M4 gate).

The stub plays the Text Translation API version 2026-06-06 on 127.0.0.1: it
records each request and answers as a test tells it to.
"""

import json
import queue
import socket
import threading
import time
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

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


class StubServer:
    def __init__(self, respond=translated):
        self.records = []
        server_self = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                url = urlparse(self.path)
                raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                record = {"path": url.path, "query": parse_qs(url.query), "headers": dict(self.headers),
                          "body": json.loads(raw.decode("utf-8"))}
                server_self.records.append(record)
                status, headers, body = server_self.respond(record)
                data = json.dumps(body, ensure_ascii=False).encode("utf-8") if not isinstance(body, bytes) else body
                try:
                    self.send_response(status)
                    for name, value in {"Content-Type": "application/json; charset=utf-8", **headers}.items():
                        self.send_header(name, value)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except OSError:
                    pass  # the client gave up first

            def log_message(self, *args):
                pass

        self.respond = respond
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"

    def close(self):
        self._server.shutdown()
        self._server.server_close()


@pytest.fixture
def stub():
    servers = []

    def start(respond=translated):
        servers.append(StubServer(respond))
        return servers[-1]

    yield start
    for server in servers:
        server.close()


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
