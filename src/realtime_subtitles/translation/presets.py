"""Each provider's preset and each preset model's price (TR5, TR7, B4).

A preset is the model and base URL a provider starts with; the model is a
setting for every provider. Every model ID, base URL and price below was read
from the provider's own page on the date shown, never from memory. A preset
whose source is empty is unverified and ships disabled: build_provider
refuses it. "Custom" has no preset: the user gives its base URL and model.

The hourly cost estimate assumes about 600 finals an hour from each source
that is on (TR7), so 1,200 with both, each one request of about 200 input tokens (the instructions, three context lines and
the line) and 30 output tokens -- an estimate, checked against the tokens
the M4 live test reports. Opus 5.5 always thinks a little before it
answers, and those tokens bill as output, so its estimate runs low.
Prices are in US dollars per million tokens.
"""

from typing import NamedTuple

from realtime_subtitles.infra.wording import t
from realtime_subtitles.pipeline.stumbles import CHINESE
from realtime_subtitles.translation.claude import HAIKU, OPUS, ClaudeTranslator
from realtime_subtitles.translation.microsoft import ENDPOINT, MicrosoftTranslator
from realtime_subtitles.translation.openai_compat import DEEPSEEK, GPT, GROK, OpenAICompatibleTranslator
from realtime_subtitles.translation.provider import Provider

FINALS_PER_HOUR = 600  # from each source that is on, so 1,200 with both (TR7)
INPUT_TOKENS_PER_FINAL = 200
OUTPUT_TOKENS_PER_FINAL = 30


class Preset(NamedTuple):
    model: str  # "" for Microsoft, which has none
    base_url: str | None  # None: the official SDK's own
    source: str  # where and when the model ID and base URL were read; "" = unverified


class Price(NamedTuple):
    input: float  # $ per million input tokens
    output: float  # $ per million output tokens
    source: str


PRESETS = {
    "microsoft": Preset("", ENDPOINT, "Microsoft's Text Translation overview and translate pages, read 2026-12-10"),
    "claude": Preset(HAIKU, None, "platform.claude.com/docs/en/about-claude/models/overview.md, read 2026-12-10"),
    "openai": Preset(GPT, None, "developers.openai.com/api/docs/models and .../models/gpt-6-luna, read 2026-12-10; "
                                "the base URL is the openai SDK's default"),
    "xai": Preset(GROK, "https://api.x.ai/v1",
                  "docs.grok.com/docs/tutorial and docs.grok.com/developers/models/grok-4.3, read 2026-12-10"),
    "deepseek": Preset(DEEPSEEK, "https://api.deepseek.com", "api-docs.deepseek.com quick start, read 2026-12-10"),
}

PRICES = {
    HAIKU: Price(0.10, 0.50, "platform.claude.com/docs/en/about-claude/pricing.md, prompts up to 100,000 tokens, "
                             "read 2026-12-10"),
    OPUS: Price(4.00, 20.00, "platform.claude.com/docs/en/about-claude/pricing.md, read 2026-12-10"),
    GPT: Price(0.10, 0.50, "developers.openai.com/api/docs/models/gpt-6-luna, read 2026-12-10"),
    GROK: Price(1.25, 2.50, "docs.grok.com/developers/models/grok-4.3, prompts under 200k tokens, read 2026-12-10"),
    DEEPSEEK: Price(0.30, 1.20, "api-docs.deepseek.com/quick_start/pricing, peak hours and cache miss "
                                "(off-peak is half), read 2026-12-10"),
}


def build_provider(provider: str, key: str, model: str = "", base_url: str = "", region: str = "") -> Provider:
    """The provider named by its key entry, from its preset; base_url is for Custom only."""
    if provider == "custom":
        if not (model and base_url):
            raise ValueError(t("Custom needs a base URL and a model name"))
        return OpenAICompatibleTranslator(provider, key, model, base_url)
    preset = PRESETS[provider]
    if not preset.source:
        raise ValueError(t("the {provider} preset is unverified, so it is disabled", provider=provider))
    if provider == "microsoft":
        return MicrosoftTranslator(key, region, endpoint=preset.base_url)
    if provider == "claude":
        return ClaudeTranslator(key, model or preset.model, preset.base_url)
    return OpenAICompatibleTranslator(provider, key, model or preset.model, preset.base_url)


def hourly_cost(model: str, sources: int, prices: dict[str, Price] = PRICES) -> float | None:
    """Estimated dollars an hour with this many sources on, or None when the model has no known price."""
    price = prices.get(model)
    if price is None:
        return None
    tokens = FINALS_PER_HOUR * sources / 1_000_000
    return tokens * (INPUT_TOKENS_PER_FINAL * price.input + OUTPUT_TOKENS_PER_FINAL * price.output)


OWN_PRICE = "your own price, entered in Settings"


def prices_with(chosen: dict[str, list[float]]) -> dict[str, Price]:
    """The preset prices with the user's own on top (TR7); chosen: model -> [input, output] $ per million tokens."""
    return {**PRICES, **{model: Price(float(paid[0]), float(paid[1]), OWN_PRICE) for model, paid in chosen.items()}}


def chosen_model(translator: dict, provider: str) -> str:
    """The model the user chose for this provider, or else its preset's; "" when it has neither."""
    return translator["models"].get(provider, "") or (PRESETS[provider].model if provider in PRESETS else "")


# A lookup's estimate (#7): its text counted at about 1 token per Chinese character and 1 per 4 other
# characters, sent with about LOOKUP_INSTRUCTION_TOKENS of instructions and answered with about as many
# tokens as it holds -- an estimate, as the hourly one is.
LOOKUP_INSTRUCTION_TOKENS = 150


def lookup_tokens(text: str) -> int:
    """About how many tokens text is: one per Chinese character, one per four other characters."""
    chinese = len(CHINESE.findall(text))
    return chinese + (len(text) - chinese) // 4


def lookup_cost(model: str, text: str, prices: dict[str, Price] = PRICES) -> float | None:
    """Estimated dollars to translate this text once, or None when the model has no known price."""
    price = prices.get(model)
    if price is None:
        return None
    tokens = lookup_tokens(text)
    return ((LOOKUP_INSTRUCTION_TOKENS + tokens) * price.input + tokens * price.output) / 1_000_000
