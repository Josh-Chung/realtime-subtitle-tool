"""Presets, prices and building a provider by name (TR5, TR7, B4; M4 gate: switching without a restart)."""

import queue
import re

import pytest

from realtime_subtitles.pipeline.coordinator import Line
from realtime_subtitles.recognition.engine import FINAL, MICROPHONE, RecognitionEvent
from realtime_subtitles.translation import presets
from realtime_subtitles.translation.claude import ClaudeTranslator
from realtime_subtitles.translation.keys import PROVIDERS
from realtime_subtitles.translation.microsoft import MicrosoftTranslator
from realtime_subtitles.translation.openai_compat import OpenAICompatibleTranslator
from realtime_subtitles.translation.presets import PRESETS, PRICES, Preset, Price, build_provider, hourly_cost
from realtime_subtitles.translation.translator import Translator

DATED = re.compile(r"read 20\d\d-\d\d-\d\d")


def test_every_provider_with_a_key_entry_can_be_built():
    assert set(PROVIDERS) == set(PRESETS) | {"custom"}


def test_every_shipped_preset_is_verified_with_its_source_and_date():
    for provider, preset in PRESETS.items():
        assert DATED.search(preset.source), provider
        assert preset.base_url is None or preset.base_url.startswith("https://"), provider


def test_every_preset_model_has_a_dated_price():
    for provider, preset in PRESETS.items():
        if preset.model:
            price = PRICES[preset.model]
            assert price.input > 0 and price.output > 0 and DATED.search(price.source), provider


@pytest.mark.parametrize("provider, kind, model", [
    ("microsoft", MicrosoftTranslator, ""),
    ("claude", ClaudeTranslator, "claude-haiku-5-5"),
    ("openai", OpenAICompatibleTranslator, "gpt-6-luna"),
    ("xai", OpenAICompatibleTranslator, "grok-4.3"),
    ("deepseek", OpenAICompatibleTranslator, "deepseek-flash"),
])
def test_each_provider_is_built_from_its_preset(provider, kind, model):
    made = build_provider(provider, "a-key")
    assert isinstance(made, kind) and made.name == provider
    assert getattr(made, "_model", "") == model


def test_the_model_is_a_setting():
    assert build_provider("claude", "a-key", model="claude-opus-5-5")._model == "claude-opus-5-5"
    assert build_provider("xai", "a-key", model="grok-4.7")._model == "grok-4.7"


def test_custom_needs_a_base_url_and_a_model():
    made = build_provider("custom", "a-key", model="llama-local", base_url="http://127.0.0.1:11434/v1")
    assert isinstance(made, OpenAICompatibleTranslator) and made._model == "llama-local"
    for missing in ({"model": "llama-local"}, {"base_url": "http://127.0.0.1:11434/v1"}):
        with pytest.raises(ValueError):
            build_provider("custom", "a-key", **missing)


def test_an_unverified_preset_ships_disabled(monkeypatch):
    monkeypatch.setitem(PRESETS, "xai", Preset("grok-4.3", "https://api.x.ai/v1", source=""))
    with pytest.raises(ValueError, match="unverified"):
        build_provider("xai", "a-key")


def test_the_hourly_cost_assumes_600_finals_an_hour_from_each_source_that_is_on():
    prices = {"model-a": Price(1.0, 2.0, "test")}
    one = 600 * (presets.INPUT_TOKENS_PER_FINAL * 1.0 + presets.OUTPUT_TOKENS_PER_FINAL * 2.0) / 1_000_000
    assert hourly_cost("model-a", 1, prices) == pytest.approx(one)
    assert hourly_cost("model-a", 2, prices) == pytest.approx(2 * one)  # 1,200 finals an hour with both (TR7)
    assert hourly_cost("model-a", 0, prices) == 0.0  # no source on: nothing is translated
    assert hourly_cost("no-price", 2, prices) is None
    assert hourly_cost("claude-haiku-5-5", 1) == pytest.approx(
        600 * (presets.INPUT_TOKENS_PER_FINAL * 0.10 + presets.OUTPUT_TOKENS_PER_FINAL * 0.50) / 1_000_000)


def test_switching_provider_takes_effect_without_a_restart(stub_server, monkeypatch):
    microsoft = stub_server(lambda record: (200, {}, {"value": [{"translations": [{"text": "一", "language": "zh-Hans"}]}]}))
    claude = stub_server(lambda record: (200, {}, {
        "id": "msg_stub", "type": "message", "role": "assistant", "model": "claude-haiku-5-5",
        "content": [{"type": "text", "text": "二"}], "stop_reason": "end_turn", "stop_sequence": None,
        "usage": {"input_tokens": 50, "output_tokens": 3}}))
    monkeypatch.setitem(PRESETS, "microsoft", PRESETS["microsoft"]._replace(base_url=microsoft.url))
    monkeypatch.setitem(PRESETS, "claude", PRESETS["claude"]._replace(base_url=claude.url))
    translator = Translator(build_provider("microsoft", "key-one"), ("en", "zh"), notify=queue.Queue().put)
    translator.start()
    inbox = queue.Queue()
    try:
        translator.translate(Line(1, RecognitionEvent(FINAL, "line one", MICROPHONE, 0.0, 1.0, "")), inbox.put)
        first = inbox.get(timeout=5.0)
        translator.set_provider(build_provider("claude", "key-two"))
        translator.translate(Line(2, RecognitionEvent(FINAL, "line two", MICROPHONE, 1.0, 2.0, "")), inbox.put)
        second = inbox.get(timeout=5.0)
    finally:
        translator.stop()
    assert (first.text, second.text) == ("一", "二")
    assert (len(microsoft.records), len(claude.records)) == (1, 1)


def test_the_chosen_model_is_the_user_s_or_else_the_preset_s():
    from realtime_subtitles.translation.presets import chosen_model

    assert chosen_model({"models": {"claude": "claude-opus-5-5"}}, "claude") == "claude-opus-5-5"
    assert chosen_model({"models": {}}, "claude") == PRESETS["claude"].model
    assert chosen_model({"models": {}}, "custom") == ""


def test_a_lookup_s_cost_counts_its_tokens_both_ways_plus_the_instructions():
    from realtime_subtitles.translation.presets import LOOKUP_INSTRUCTION_TOKENS, lookup_cost, lookup_tokens

    assert lookup_tokens("这是八个汉字吧啊") == 8 and lookup_tokens("abcd" * 10) == 10
    prices = {"model-a": Price(2.0, 10.0, "test")}
    tokens = lookup_tokens("abcd" * 100)
    expected = ((LOOKUP_INSTRUCTION_TOKENS + tokens) * 2.0 + tokens * 10.0) / 1_000_000
    assert lookup_cost("model-a", "abcd" * 100, prices) == pytest.approx(expected)
    assert lookup_cost("unknown-model", "abcd", prices) is None
