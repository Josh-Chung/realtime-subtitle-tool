"""The settings window's Translation page: provider (TR4, TR5, B2), key (TR9), usage and cost (TR7), regions (TR6)."""

import copy
import time

import pytest

from realtime_subtitles.infra.settings import load_defaults
from realtime_subtitles.translation.presets import PRESETS, Preset, hourly_cost
from realtime_subtitles.translation.provider import ProviderReply
from realtime_subtitles.translation.quota import Usage
from realtime_subtitles.ui.settings_translation import TranslationPage

A_KEY = "test-key-0123456789-wxyz"  # a made-up value: no real key ever enters a test


class FakeKeys:
    def __init__(self, kept=None):
        self.kept = dict(kept or {})

    def load(self, provider):
        return self.kept.get(provider, "")

    def save(self, provider, key):
        if key.strip():
            self.kept[provider] = key.strip()
        else:
            self.kept.pop(provider, None)


@pytest.fixture
def make(qapp, tmp_path):
    made = []

    def make(provider="microsoft", kept=None, run_test=None):
        settings = copy.deepcopy(load_defaults())
        settings["translator"]["provider"] = provider
        usage_path = tmp_path / "usage.json"
        page = TranslationPage(settings, keys=FakeKeys(kept), usage=lambda: Usage(usage_path),
                               run_test=run_test or (lambda *choice: ("ran", 0)))
        changes = []
        page.changed.connect(lambda *change: changes.append(change))
        page.changes, page.usage_path = changes, usage_path
        made.append(page)
        return page

    yield make
    for page in made:
        page.close()


def wait_for(qapp, condition, seconds=3.0):
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    return condition()


def test_microsoft_free_is_chosen_by_default_and_paid_is_said_to_be_opt_in(make):
    page = make()
    assert page.provider_box.currentData() == "microsoft"
    assert "never switches" in page.opt_in_note.text()  # B2


def test_choosing_a_provider_says_so(make):
    page = make()
    page.provider_box.setCurrentIndex(page.provider_box.findData("deepseek"))
    assert page.changes == [("translator", "provider", "deepseek")]


def test_each_field_shows_only_for_the_provider_that_uses_it(make):
    page = make()
    assert not page.region_edit.isHidden() and page.model_edit.isHidden() and page.base_url_edit.isHidden()
    page.provider_box.setCurrentIndex(page.provider_box.findData("claude"))
    assert page.region_edit.isHidden() and not page.model_edit.isHidden() and page.base_url_edit.isHidden()
    assert page.model_edit.placeholderText() == PRESETS["claude"].model  # empty means the preset's model
    page.provider_box.setCurrentIndex(page.provider_box.findData("custom"))
    assert not page.model_edit.isHidden() and not page.base_url_edit.isHidden()


def test_a_typed_model_region_or_base_url_is_said_once_typing_ends(make):
    page = make(provider="custom")
    page.model_edit.setText("local-model")
    page.model_edit.editingFinished.emit()
    page.base_url_edit.setText("http://localhost:11434/v1")
    page.base_url_edit.editingFinished.emit()
    assert page.changes == [("translator", "models", {"custom": "local-model"}),
                            ("translator", "base_url", "http://localhost:11434/v1")]


def test_each_provider_keeps_its_own_model_so_one_typed_for_another_never_follows(make):
    page = make(provider="openai")
    page.model_edit.setText("a-bigger-model")
    page.model_edit.editingFinished.emit()
    page.provider_box.setCurrentIndex(page.provider_box.findData("deepseek"))
    assert page.model_edit.text() == "" and page.model_edit.placeholderText() == PRESETS["deepseek"].model
    page.provider_box.setCurrentIndex(page.provider_box.findData("openai"))
    assert page.model_edit.text() == "a-bigger-model"
    page.model_edit.setText("")
    page.model_edit.editingFinished.emit()  # emptied: the preset's again
    assert page.changes[-1] == ("translator", "models", {})


def test_an_unverified_preset_shows_but_cannot_be_chosen(make, monkeypatch):
    from realtime_subtitles.ui import settings_translation

    monkeypatch.setitem(settings_translation.PRESETS, "xai", Preset("grok-x", "https://example.invalid", ""))
    page = make()
    index = page.provider_box.findData("xai")
    assert "unverified" in page.provider_box.itemText(index)
    assert not page.provider_box.model().item(index).isEnabled()


def test_a_kept_key_shows_masked_and_a_new_one_is_kept_then_the_field_empties(make):
    page = make(kept={"microsoft": A_KEY})
    assert page.kept_key.text().endswith("wxyz") and A_KEY not in page.kept_key.text()
    page.key_edit.setText("another-made-up-key-9876")
    page.keep_button.click()
    assert page.keys.kept["microsoft"] == "another-made-up-key-9876" and page.key_edit.text() == ""
    assert page.kept_key.text().endswith("9876")
    assert page.changes == []  # a key never travels as a setting


def test_the_key_field_hides_what_is_typed(make):
    from PySide6.QtWidgets import QLineEdit

    assert make().key_edit.echoMode() == QLineEdit.EchoMode.Password


def test_forgetting_a_key_removes_it(make):
    page = make(kept={"microsoft": A_KEY})
    page.forget_button.click()
    assert "microsoft" not in page.keys.kept and "None" in page.kept_key.text()


def test_claude_without_a_key_says_the_sdk_sign_in_is_used(make):
    page = make(provider="claude")
    assert "sign-in" in page.key_note.text()


def test_test_runs_off_the_gui_thread_and_quotes_the_result(make, qapp):
    import threading

    threads = []

    def run_test(provider, model, region, base_url):
        threads.append(threading.current_thread() is threading.main_thread())
        return f"Translation test: {provider}\n   reply: I'll review this PR in a moment.", 0

    page = make(run_test=run_test)
    page.test_button.click()
    assert not page.test_button.isEnabled()  # one test at a time
    assert wait_for(qapp, lambda: "review this PR" in page.test_result.text())
    assert threads == [False] and page.test_button.isEnabled()


def test_microsoft_usage_counts_free_characters_and_warns_at_ninety_percent(make):
    page = make()
    assert "0 of 2,000,000" in page.usage_line.text() and page.usage_warning.isHidden()
    Usage(page.usage_path).add("microsoft", ProviderReply("x", characters=1_850_000))
    page.refresh_usage()
    assert "1,850,000 of 2,000,000" in page.usage_line.text() and not page.usage_warning.isHidden()


def test_ai_usage_counts_tokens_and_their_estimated_cost(make):
    page = make(provider="deepseek")
    Usage(page.usage_path).add("deepseek", ProviderReply("x", input_tokens=1_000_000, output_tokens=1_000_000))
    page.refresh_usage()
    assert "1,000,000 input" in page.usage_line.text() and "$1.50" in page.usage_line.text()


def test_every_provider_s_hourly_cost_is_shown_with_its_assumption(make):
    page = make()
    text = page.cost_table.text()
    assert "Microsoft Translator: free" in text and "DeepSeek" in text and "an hour" in text
    assert "600 finished lines an hour from each source that is on" in page.cost_note.text()


def test_the_hourly_cost_counts_the_sources_that_are_on_and_follows_their_switches(make):
    page = make()
    deepseek = PRESETS["deepseek"].model
    assert f"({deepseek}): about ${hourly_cost(deepseek, 2):.3f} an hour with both sources on" in page.cost_table.text()
    page.reflect("sources", "microphone", False)  # switched off on the Sources page or from the tray
    assert f"({deepseek}): about ${hourly_cost(deepseek, 1):.3f} an hour with one source on" in page.cost_table.text()
    page.reflect("sources", "pc_audio", False)
    assert f"({deepseek}): about $0.000 an hour with no source on" in page.cost_table.text()


def test_the_regions_advice_is_on_the_page(make):
    assert "supported" in make().regions_note.text()  # TR6


def test_a_provider_changed_mid_session_waits_for_the_next_session(make):
    page = make()
    page.set_running(True)
    page.provider_box.setCurrentIndex(page.provider_box.findData("deepseek"))
    assert not page.provider_note.isHidden() and NEXT_SESSION in page.provider_note.text()


# --- Each AI preset's price, editable by the user (TR7) ------------------------------------------

from realtime_subtitles.translation.presets import PRICES, prices_with  # noqa: E402

NEXT_SESSION = "applies from the next session"


def test_an_ai_provider_shows_its_preset_price_and_where_it_was_read_and_microsoft_shows_none(make):
    page = make(provider="deepseek")
    price = PRICES[PRESETS["deepseek"].model]
    assert (page.input_price_edit.text(), page.output_price_edit.text()) == (f"{price.input:g}", f"{price.output:g}")
    assert "read 2026-12-10" in page.price_note.text() and not page.price_reset.isEnabled()
    page.provider_box.setCurrentIndex(page.provider_box.findData("microsoft"))
    assert page.input_price_edit.isHidden() and page.price_note.text() == ""


def test_a_typed_price_is_kept_for_that_model_and_every_cost_uses_it(make):
    page = make(provider="deepseek")
    model = PRESETS["deepseek"].model
    page.input_price_edit.setText("2")
    page.input_price_edit.editingFinished.emit()
    assert page.changes == [("translator", "prices", {model: [2.0, PRICES[model].output]})]
    assert "Your own price" in page.price_note.text() and page.price_reset.isEnabled()
    Usage(page.usage_path).add("deepseek", ProviderReply("x", input_tokens=1_000_000, output_tokens=0))
    page.refresh_usage()
    assert "$2.00" in page.usage_line.text()
    hourly = 1_200 * (200 * 2.0 + 30 * PRICES[model].output) / 1_000_000  # both sources on: 600 from each
    assert f"about ${hourly:.3f} an hour with both sources on" in page.cost_table.text()


def test_reset_returns_to_the_preset_s_price(make):
    page = make(provider="deepseek")
    page.output_price_edit.setText("9.5")
    page.output_price_edit.editingFinished.emit()
    page.price_reset.click()
    assert page.changes[-1] == ("translator", "prices", {})
    assert page.output_price_edit.text() == f"{PRICES[PRESETS['deepseek'].model].output:g}"


def test_a_model_with_no_known_price_asks_for_one_and_then_has_an_estimate(make):
    page = make(provider="custom")
    page.model_edit.setText("local-model")
    page.model_edit.editingFinished.emit()
    assert page.input_price_edit.text() == "" and "pricing page" in page.price_note.text()
    assert "no price known for local-model" in page.cost_table.text()
    page.input_price_edit.setText("0.5")
    page.output_price_edit.setText("1.5")
    page.output_price_edit.editingFinished.emit()
    assert page.changes[-1] == ("translator", "prices", {"local-model": [0.5, 1.5]})
    assert "Custom (OpenAI-compatible) (local-model): about $" in page.cost_table.text()


def test_the_user_s_prices_stand_over_the_presets_and_name_their_source():
    model = PRESETS["deepseek"].model
    prices = prices_with({model: [2.0, 3.0], "local-model": [0.5, 1.5]})
    assert prices[model][:2] == (2.0, 3.0) and "own price" in prices[model].source
    assert prices["local-model"][:2] == (0.5, 1.5) and prices[PRESETS["claude"].model] == PRICES[PRESETS["claude"].model]


def test_typing_the_preset_s_own_price_keeps_nothing(make):
    page = make(provider="deepseek")
    page.input_price_edit.setText(f"{PRICES[PRESETS['deepseek'].model].input:g}")
    page.input_price_edit.editingFinished.emit()
    assert page.changes == [] and not page.price_reset.isEnabled()  # a later preset update still reaches the user
