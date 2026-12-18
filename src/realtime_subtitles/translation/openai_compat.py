"""OpenAI-compatible services, through OpenAI's official SDK (TR5).

One connector for GPT (OpenAI), Grok (xAI), DeepSeek and any "Custom"
service: the `openai` package pointed at the service's base URL, with the
SDK's own retries off (TR8: the translator retries) and the attempt's
timeout. It uses Chat Completions, the endpoint all three presets document;
xAI now steers new code to its Responses API, but still documents
POST /v1/chat/completions as OpenAI-compatible (docs.grok.com, 2026-12-10).
The prompt is the shared one (prompt.py).

The key is always the one kept for this provider: an empty key is a rejected
key, never the SDK's OPENAI_API_KEY fallback, so an OpenAI key can't be sent
to another service.

The preset models run without thinking, which only adds delay to a subtitle
line: each documents reasoning_effort "none" (read 2026-12-10) --
gpt-6-luna on developers.openai.com/api/docs/models/gpt-6-luna, grok-4.3 on
docs.grok.com/developers/models/grok-4.3, deepseek-flash on
api-docs.deepseek.com/api/create-chat-completion ("`none` disables thinking
mode"). A model without a preset gets a plain request, so no option it
rejects is sent.
"""

import openai

from realtime_subtitles.translation.keys import provider_label
from realtime_subtitles.translation.prompt import system_prompt, user_message
from realtime_subtitles.translation.provider import (KeyRejected, ProviderError, ProviderReply, RateLimited, Refused,
                                                     TranslationRequest)

GPT = "gpt-6-luna"
GROK = "grok-4.3"
DEEPSEEK = "deepseek-flash"
MODEL_OPTIONS = {model: {"reasoning_effort": "none"} for model in (GPT, GROK, DEEPSEEK)}


class OpenAICompatibleTranslator:
    def __init__(self, name: str, key: str, model: str, base_url: str | None = None):
        """name: the provider's key entry ("openai", "xai", "deepseek", "custom"); base_url None is OpenAI's own."""
        self.name = name
        self.label = provider_label(name)  # made at a session's start, in the interface's language
        self._model = model
        self._client = openai.OpenAI(api_key=key, base_url=base_url, max_retries=0) if key.strip() else None

    def translate(self, request: TranslationRequest, timeout: float) -> ProviderReply:
        if self._client is None:
            raise KeyRejected("no key")
        try:
            response = self._client.chat.completions.create(
                model=self._model, timeout=timeout, **MODEL_OPTIONS.get(self._model, {}),
                messages=[{"role": "system", "content": system_prompt(request)},
                          {"role": "user", "content": user_message(request)}])
        except openai.APIConnectionError as failed:  # a timeout, a refused or lost connection
            raise ProviderError(type(failed).__name__) from None
        except openai.RateLimitError as limited:
            wait = limited.response.headers.get("retry-after", "")
            raise RateLimited(float(wait) if wait.replace(".", "", 1).isdigit() else None) from None
        except (openai.AuthenticationError, openai.PermissionDeniedError) as refused:
            raise KeyRejected(str(refused.status_code)) from None
        except openai.APIStatusError as failed:
            status = failed.status_code
            raise (Refused if 400 <= status < 500 and status != 408 else ProviderError)(str(status)) from None
        if not response.choices:
            raise Refused("no choices")
        choice = response.choices[0]
        if choice.finish_reason == "content_filter":
            raise Refused("content filter")
        text = (choice.message.content or "").strip()
        if not text:
            raise Refused("empty translation")
        usage = response.usage
        return ProviderReply(text, input_tokens=usage.prompt_tokens if usage else 0,
                             output_tokens=usage.completion_tokens if usage else 0)
