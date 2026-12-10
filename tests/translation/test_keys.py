"""Keys (TR9; M4 gate): Windows Credential Manager, one entry per provider, never in a file."""

import queue
import uuid
from datetime import date
from pathlib import Path

import keyring.errors
import pytest

from realtime_subtitles.app.main import main
from realtime_subtitles.infra import log
from realtime_subtitles.pipeline.coordinator import Line
from realtime_subtitles.recognition.engine import FINAL, MICROPHONE, RecognitionEvent
from realtime_subtitles.translation import keys
from realtime_subtitles.translation.keys import load_key, masked, save_key, set_key_command
from realtime_subtitles.translation.microsoft import MicrosoftTranslator
from realtime_subtitles.translation.quota import Usage
from realtime_subtitles.translation.translator import Translator

REPO = Path(__file__).resolve().parents[2]
SCAN_KEY = "scan-me-7c1f4e9a2b5d"


class FakeStore:
    """keyring's three calls, in memory."""

    def __init__(self):
        self.entries = {}

    def set_password(self, service, username, password):
        self.entries[(service, username)] = password

    def get_password(self, service, username):
        return self.entries.get((service, username))

    def delete_password(self, service, username):
        if self.entries.pop((service, username), None) is None:
            raise keyring.errors.PasswordDeleteError("not found")


def test_one_entry_per_provider():
    store = FakeStore()
    save_key("microsoft", "key-for-microsoft", store)
    save_key("claude", "key-for-claude", store)
    assert (load_key("microsoft", store), load_key("claude", store)) == ("key-for-microsoft", "key-for-claude")
    assert len(store.entries) == 2
    assert load_key("deepseek", store) == ""


def test_a_key_is_trimmed_and_an_empty_one_removes_the_entry():
    store = FakeStore()
    save_key("microsoft", "  pasted-with-spaces \n", store)
    assert load_key("microsoft", store) == "pasted-with-spaces"
    save_key("microsoft", "", store)
    assert store.entries == {}
    save_key("microsoft", "", store)  # removing a missing key is not an error


def test_a_key_is_shown_masked():
    assert masked("0123456789abcdef") == "********cdef"
    assert masked("short") == "*****"
    assert masked("") == ""


def test_an_unknown_provider_has_no_key_entry():
    with pytest.raises(ValueError):
        save_key("mystery", "a key", FakeStore())


def test_the_set_key_command_asks_hidden_and_reports_only_the_mask():
    store, asked = FakeStore(), []
    report = set_key_command("microsoft", ask=lambda prompt: asked.append(prompt) or "0123456789abcdef", store=store)
    assert load_key("microsoft", store) == "0123456789abcdef"
    assert "Microsoft Translator" in asked[0]
    assert "********cdef" in report and "0123456789abcdef" not in report


def test_main_offers_set_key(monkeypatch, capsys):
    store = FakeStore()
    monkeypatch.setattr(keys, "getpass", lambda prompt: "typed-in-key-9876")
    monkeypatch.setattr(keys, "keyring", store)
    assert main(["--set-key", "claude"]) == 0
    assert load_key("claude", store) == "typed-in-key-9876"
    assert "typed-in-key-9876" not in capsys.readouterr().out


def test_a_real_credential_manager_round_trip(monkeypatch):
    """This PC's Windows Credential Manager: a throwaway entry, removed again."""
    provider = f"test-{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(keys, "PROVIDERS", {**keys.PROVIDERS, provider: "Test"})
    try:
        save_key(provider, "round-trip-key")
        assert load_key(provider) == "round-trip-key"
    finally:
        save_key(provider, "")
    assert load_key(provider) == ""


def test_no_key_text_in_config_files_logs_or_usage(tmp_path, stub_server):
    """The gate's key scan: a known key through a refused and an accepted request, then every file is searched."""
    store = FakeStore()
    save_key("microsoft", SCAN_KEY, store)
    answers = iter([(401, {}, {"error": {"code": 401000, "message": "stub"}})])  # the first line is refused
    server = stub_server(lambda record: next(answers, (200, {}, {"value": [{"translations": [{"text": "好"}]}]})))
    log_path = log.start_log_file(tmp_path / "logs")
    try:
        usage = Usage(tmp_path / "settings" / "usage.json", today=lambda: date(2026, 12, 10))
        translator = Translator(MicrosoftTranslator(load_key("microsoft", store), endpoint=server.url), ("en", "zh"),
                                usage=usage, notify=queue.Queue().put)
        translator.start()
        inbox = queue.Queue()
        for number, text in enumerate(["refused line", "accepted line"], 1):
            translator.translate(Line(number, RecognitionEvent(FINAL, text, MICROPHONE, 0.0, 1.0, "")), inbox.put)
            inbox.get(timeout=5.0)
        translator.stop()
    finally:
        log.stop_log_file()
    assert server.records[0]["headers"]["Ocp-Apim-Subscription-Key"] == SCAN_KEY  # the key really was used
    written = [path for path in tmp_path.rglob("*") if path.is_file()]
    assert log_path in written and (tmp_path / "settings" / "usage.json") in written
    config = list((REPO / "config").rglob("*"))
    holding = [path for path in written + config if path.is_file() and SCAN_KEY.encode() in path.read_bytes()]
    assert holding == []
