"""The direction rule for mixed lines (TR3).

A final is translated into the other language of the pair. Its own language
is decided by counting: Chinese characters against English words, the larger
count wins. "这个 PR 我等下 review" has 5 Chinese characters and 2 English
words, so it is Chinese and is translated into English.

A tie goes to the recognizer's language guess. The default model gives no
guess, so a tie then follows the previous line from the same source (a speaker
usually stays in one language), and with no previous line it counts as
Chinese (Josh's choice, 2026-12-10; MEMORY Decision Memory).

A lookup (#7) has neither guess nor previous line: a tie is translated into
the language the interface shows (Josh, 2026-12-19, URD open point 6).
"""

from realtime_subtitles.pipeline.stumbles import CHINESE, TOKEN

ENGLISH = "en"
CHINESE_LANGUAGE = "zh"


def direction(final: str, pair: tuple[str, str], guess: str = "", previous: str = "") -> tuple[str, str]:
    """(source language, target language) for one final."""
    chinese = len(CHINESE.findall(final))
    english = sum(1 for token in TOKEN.findall(final) if not CHINESE.fullmatch(token) and any(c.isalpha() for c in token))
    if chinese != english:
        source = CHINESE_LANGUAGE if chinese > english else ENGLISH
    elif guess in pair:
        source = guess
    elif previous in pair:
        source = previous
    else:
        source = CHINESE_LANGUAGE
    return source, pair[1] if source == pair[0] else pair[0]


def lookup_direction(text: str, pair: tuple[str, str], interface_is_chinese: bool) -> tuple[str, str]:
    """(source language, target language) for selected text: a tie goes into the interface's language."""
    return direction(text, pair, previous=ENGLISH if interface_is_chinese else CHINESE_LANGUAGE)
