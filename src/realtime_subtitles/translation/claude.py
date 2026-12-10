"""Claude, through Anthropic's official SDK (TR5).

The `anthropic` package, never a compatible layer. Each attempt is one
Messages request with the SDK's own retries off (TR8: the translator retries)
and the attempt's timeout. The prompt is the shared one (prompt.py). An empty
key leaves the SDK to find its own credentials -- ANTHROPIC_API_KEY, or an
`ant auth login` browser sign-in (TR9).

Model IDs, from Anthropic's models overview
(platform.claude.com/docs/en/about-claude/models/overview.md, read
2026-12-10): claude-haiku-5-5, the preset, with comparative latency
"Fastest"; claude-opus-5-5, one setting away, "Moderate". Their prices are
in presets.py.

Request options per model, from Anthropic's API reference as packaged with
Claude Code's claude-api skill (2026-12-10): Haiku 5.5 accepts thinking
"disabled" at effort "high" or below; Opus 5.5 cannot turn thinking off, so
it runs at effort "low", with the server-side fallback Anthropic recommends
for it (a refused line is retried on another model by Anthropic). A model
without a preset gets a plain request, so no option it rejects is sent.
"""

import anthropic

from realtime_subtitles.translation.prompt import system_prompt, user_message
from realtime_subtitles.translation.provider import (KeyRejected, ProviderError, ProviderReply, RateLimited, Refused,
                                                     TranslationRequest)

HAIKU = "claude-haiku-5-5"
OPUS = "claude-opus-5-5"
MAX_TOKENS = 2048  # one subtitle line, with room for Opus's brief thinking
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MODEL_OPTIONS = {
    HAIKU: {"thinking": {"type": "disabled"}, "output_config": {"effort": "low"}},
    OPUS: {"output_config": {"effort": "low"}, "betas": [FALLBACK_BETA], "fallbacks": "default"},
}


class ClaudeTranslator:
    name = "claude"
    label = "Claude"

    def __init__(self, key: str = "", model: str = HAIKU, base_url: str | None = None):
        options = {"max_retries": 0}
        if key:
            options["api_key"] = key
        if base_url:
            options["base_url"] = base_url
        try:
            client = anthropic.Anthropic(**options)
        except anthropic.AnthropicError:  # a named config folder without a sign-in fails here
            client = None
        if client is not None and not (client.api_key or client.auth_token or client.credentials):
            client = None  # nothing found: the SDK would only fail at the first request, with a TypeError
        self._client = client  # None: each line reports a rejected key, never a crash
        self._model = model

    def translate(self, request: TranslationRequest, timeout: float) -> ProviderReply:
        if self._client is None:
            raise KeyRejected("no credentials")
        options = dict(MODEL_OPTIONS.get(self._model, {}))
        create = self._client.beta.messages.create if "betas" in options else self._client.messages.create
        try:
            response = create(model=self._model, max_tokens=MAX_TOKENS, system=system_prompt(request),
                              messages=[{"role": "user", "content": user_message(request)}], timeout=timeout, **options)
        except anthropic.APIConnectionError as failed:  # a timeout, a refused or lost connection
            raise ProviderError(type(failed).__name__) from None
        except anthropic.RateLimitError as limited:
            wait = limited.response.headers.get("retry-after", "")
            raise RateLimited(float(wait) if wait.replace(".", "", 1).isdigit() else None) from None
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as refused:
            raise KeyRejected(str(refused.status_code)) from None
        except anthropic.APIStatusError as failed:
            status = failed.status_code
            raise (Refused if 400 <= status < 500 and status != 408 else ProviderError)(str(status)) from None
        if response.stop_reason == "refusal":
            raise Refused("refusal")
        text = "".join(block.text for block in response.content if block.type == "text").strip()
        if not text:
            raise Refused("empty translation")
        return ProviderReply(text, input_tokens=response.usage.input_tokens, output_tokens=response.usage.output_tokens)
