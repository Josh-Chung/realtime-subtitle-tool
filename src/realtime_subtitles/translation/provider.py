"""What every translation provider receives and returns, and how it fails.

A provider gets final subtitle text and nothing else (B1, TR1): the text, its
language, the language to translate into, and the last three finals as
context (TR5; the AI connectors use it, Microsoft does not). Each provider
turns its own client's errors into the four kinds below, so the translator
decides retries the same way for every provider (TR8).
"""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class TranslationRequest:
    text: str
    source: str  # language code of the text, "en" or "zh"
    target: str
    context: tuple[str, ...] = ()  # earlier finals, oldest first: context only, never translated
    lookup: bool = False  # selected text (#7), not a subtitle line: its own AI prompt, never context


@dataclass(frozen=True)
class ProviderReply:
    text: str
    characters: int = 0  # what Microsoft bills (TR7)
    input_tokens: int = 0  # what an AI provider bills
    output_tokens: int = 0


class ProviderError(Exception):
    """A failed attempt that another attempt may fix: a timeout, a lost connection, a server error."""

    retry = True


class RateLimited(ProviderError):
    """429: too many requests; wait retry_after seconds (None: not given) before the next attempt."""

    def __init__(self, retry_after: float | None = None):
        super().__init__("rate limited")
        self.retry_after = retry_after


class QuotaExceeded(ProviderError):
    """The free monthly limit is used up (Microsoft 403001): translation pauses (TR7)."""

    retry = False


class KeyRejected(ProviderError):
    """The key is missing, wrong or not allowed (401, or a 403 that is not the free limit)."""

    retry = False


class Refused(ProviderError):
    """No translation, and another attempt would fail the same way: an AI model's refusal, an empty reply, a 400."""

    retry = False


class Provider(Protocol):
    name: str  # the settings name: "microsoft", "claude", "openai_compatible"
    label: str  # the name shown to the user: "Microsoft Translator", "Claude"

    def translate(self, request: TranslationRequest, timeout: float) -> ProviderReply:
        """One attempt, no retries of its own; raises a ProviderError (or any exception) on failure."""
