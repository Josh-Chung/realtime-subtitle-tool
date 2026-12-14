"""The switch window (B2): offered when the free limit pauses translation; only a click switches."""

import copy

import pytest

from realtime_subtitles.infra.settings import load_defaults
from realtime_subtitles.translation.presets import PRESETS, PRICES, Preset, hourly_cost
from realtime_subtitles.ui.switch_translator import SwitchTranslatorWindow

A_KEY = "test-key-0123456789-wxyz"  # made up: no real key ever enters a test


class FakeKeys:
    def __init__(self, kept=()):
        self.kept = set(kept)

    def load(self, provider):
        return A_KEY if provider in self.kept else ""


@pytest.fixture
def make(qapp):
    made = []

    def make(kept=(), **translator):
        settings = copy.deepcopy(load_defaults())
        settings["translator"].update(translator)
        window = SwitchTranslatorWindow(settings, keys=FakeKeys(kept))
        window.settings, window.picked = settings, []
        window.chosen.connect(window.picked.append)
        window.open()
        made.append(window)
        return window

    yield make
    for window in made:
        window.close()


def test_each_paid_provider_is_offered_with_its_estimated_cost_and_the_assumption(make):
    window = make(kept=("deepseek",))
    deepseek = PRESETS["deepseek"].model
    assert "microsoft" not in window.costs  # the free one is what ran out
    assert window.costs["deepseek"].text() == f"{deepseek}: about ${hourly_cost(deepseek, 2):.3f} an hour with both sources on"
    assert "600 finished lines an hour from each source that is on" in window.cost_note.text()


def test_the_cost_counts_the_sources_that_are_on_when_it_opens(make):
    window = make(kept=("deepseek",))
    deepseek = PRESETS["deepseek"].model
    window.settings["sources"]["microphone"] = False  # the app's own settings: each open reads them afresh
    window.open()
    assert window.costs["deepseek"].text() == f"{deepseek}: about ${hourly_cost(deepseek, 1):.3f} an hour with one source on"


def test_only_a_provider_with_a_key_kept_can_be_switched_to_and_one_without_says_where_to_add_it(make):
    window = make(kept=("deepseek",))
    assert window.switches["deepseek"].isEnabled() and window.key_notes["deepseek"].isHidden()
    assert not window.switches["openai"].isEnabled() and "Settings, Translation" in window.key_notes["openai"].text()


def test_claude_without_a_key_names_both_ways_it_can_be_used(make):
    note = make().key_notes["claude"].text()
    assert "Settings, Translation" in note and "sign-in" in note  # a key kept in the app, or the Claude SDK's own


def test_switch_says_which_provider_and_closes_and_nothing_is_chosen_before_the_click(make):
    window = make(kept=("deepseek",))
    assert window.picked == []
    window.switches["deepseek"].click()
    assert window.picked == ["deepseek"] and not window.isVisible()


def test_not_now_chooses_nothing(make):
    window = make(kept=("deepseek",))
    window.not_now.click()
    assert window.picked == [] and not window.isVisible()


def test_an_unverified_preset_is_never_offered(make, monkeypatch):
    from realtime_subtitles.ui import switch_translator

    monkeypatch.setitem(switch_translator.PRESETS, "xai", Preset("grok-x", "https://example.invalid", ""))
    assert "xai" not in make(kept=("xai",)).costs


def test_custom_is_offered_once_its_base_url_and_model_are_set(make):
    hidden = make(kept=("custom",))
    assert hidden.costs["custom"].isHidden() and hidden.switches["custom"].isHidden()
    shown = make(kept=("custom",), models={"custom": "local-model"}, base_url="http://localhost:11434/v1",
                 prices={"local-model": [0.5, 1.5]})
    assert not shown.costs["custom"].isHidden() and "local-model: about $" in shown.costs["custom"].text()


def test_the_user_s_own_model_and_price_set_the_cost(make):
    window = make(kept=("openai",), models={"openai": "a-bigger-model"}, prices={"a-bigger-model": [1.0, 2.0]})
    assert window.costs["openai"].text() == "a-bigger-model: about $0.312 an hour with both sources on"  # 1,200 x (200 x 1 + 30 x 2) / 1M


def test_opening_again_shows_a_key_kept_since(make):
    window = make()
    assert not window.switches["deepseek"].isEnabled()
    window.keys.kept.add("deepseek")
    window.open()
    assert window.switches["deepseek"].isEnabled()
