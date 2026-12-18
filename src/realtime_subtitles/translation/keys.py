"""Translation keys, kept in Windows Credential Manager (TR9).

One entry per provider, named "RealtimeSubtitles:<provider>", through keyring,
whose Windows backend is the Credential Manager. A key never goes into a
config file, a log, a transcript or a crash report; the key scan in
tests/translation/test_keys.py searches the files the app writes for one.
A key is only ever shown masked. Until the settings window arrives (M5),
`--set-key PROVIDER` asks for it with hidden typing. For Claude, no key at
all falls back to the SDK's own credentials (an `ant auth login` browser
sign-in, or ANTHROPIC_API_KEY), as TR9 asks.
"""

from getpass import getpass

import keyring
import keyring.errors

from realtime_subtitles.infra.wording import t

SERVICE = "RealtimeSubtitles"
PROVIDERS = {  # the key's name -> what the user sees
    "microsoft": "Microsoft Translator",
    "claude": "Claude",
    "openai": "OpenAI (GPT)",
    "xai": "xAI (Grok)",
    "deepseek": "DeepSeek",
    "custom": "Custom (OpenAI-compatible)",
}


def provider_label(provider: str) -> str:
    """What the user sees for a provider in the interface's language: a name, except a custom one (issue #5)."""
    return t("Custom (OpenAI-compatible)") if provider == "custom" else PROVIDERS[provider]


def _entry(provider: str) -> tuple[str, str]:
    if provider not in PROVIDERS:
        raise ValueError(f"no key entry for provider {provider!r}")
    return f"{SERVICE}:{provider}", provider


def save_key(provider: str, key: str, store=None) -> None:
    """Keep a provider's key; an empty one removes the entry."""
    store = store or keyring
    key = key.strip()
    if key:
        store.set_password(*_entry(provider), key)
        return
    try:
        store.delete_password(*_entry(provider))
    except keyring.errors.PasswordDeleteError:
        pass  # there was none


def load_key(provider: str, store=None) -> str:
    """The provider's key, or "" when none is kept."""
    return (store or keyring).get_password(*_entry(provider)) or ""


def masked(key: str) -> str:
    """A key as settings show it: only its last four characters."""
    return "*" * 8 + key[-4:] if len(key) > 8 else "*" * len(key)


def set_key_command(provider: str, ask=None, store=None) -> str:
    """Ask for a key with hidden typing and keep it; the report shows it masked."""
    label = PROVIDERS[_entry(provider)[1]]
    key = (ask or getpass)(f"Paste the {label} key (hidden as you type; Enter alone removes it): ")
    save_key(provider, key, store)
    kept = load_key(provider, store)
    if kept:
        return f"Saved the {label} key in Windows Credential Manager: {masked(kept)}"
    return f"No {label} key is kept in Windows Credential Manager now."
