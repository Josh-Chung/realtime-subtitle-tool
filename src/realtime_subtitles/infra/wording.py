"""The interface's words in the run's language (issue #5): a Qt-free lookup into TOML catalogs.

English is the source. Each script has a folder under `realtime_subtitles/wording/` with one TOML file per area
(the tray, the window, each settings page, ...), each line the English and its text: "Start session" = "开始会话".
The language is chosen once, at start (a change applies at the next start), so a lookup never meets a second one.
With no catalog loaded -- the default, tests included -- every lookup gives the English back.

Text is looked up where it is shown, never when a module loads, and blanks are filled after the lookup by name,
so a translation may put them in its own order: t("{source} stopped: recognition failed", source=...).
One English word with two meanings is told apart by a context, which is never shown: t("Saving", context="mark")
is the status mark (saving now), its catalog line "mark|Saving"; t("Saving") is the settings page.
"""

import tomllib
from importlib import resources
from pathlib import Path

ENGLISH, SIMPLIFIED, TRADITIONAL = "en", "zh_Hans", "zh_Hant"
LANGUAGES = (ENGLISH, SIMPLIFIED, TRADITIONAL)

_words: dict[str, str] = {}
_language = ENGLISH


def catalog_folder() -> Path:
    """Where the catalogs are, from source or inside the packaged app."""
    return Path(str(resources.files("realtime_subtitles").joinpath("wording")))


def read_catalog(language: str, folder: Path | None = None) -> dict[str, str]:
    """Every line of one script's catalogs, from all its area files."""
    words = {}
    for path in sorted(((folder or catalog_folder()) / language).glob("*.toml")):
        words.update(tomllib.loads(path.read_text(encoding="utf-8")))
    return words


def use(language: str, folder: Path | None = None) -> None:
    """Show the interface in this language for the rest of the run; English loads no catalog."""
    global _words, _language
    if language not in LANGUAGES:
        raise ValueError(f"not an interface language: {language!r}")
    _words = {} if language == ENGLISH else read_catalog(language, folder)
    _language = language


def language() -> str:
    """The run's interface language."""
    return _language


def catalog_key(english: str, context: str = "") -> str:
    """The catalog line's key: the English, after its context if it has one."""
    return f"{context}|{english}" if context else english


def t(english: str, context: str = "", **blanks) -> str:
    """The text for this English in the run's language -- the English itself if it has no line yet -- blanks filled."""
    text = _words.get(catalog_key(english, context)) or english
    return text.format(**blanks) if blanks else text
