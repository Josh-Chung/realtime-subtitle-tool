"""The privacy check (F2): what looks private in a lookup, found on the PC before anything is sent.

Four kinds: keys and tokens, card numbers, China's 18-digit resident ID,
and password-like words. Links, email addresses, file paths and phone
numbers are left alone, as is code: a false alarm costs the user a
question, a miss sends what they meant to keep. Nothing here keeps or logs
the text (B1).

Hiding replaces each private part with a numbered marker; the translation's
markers are then put back, on the PC, so a hidden part never leaves it.
"""

import re
from dataclasses import dataclass
from datetime import date

KEY, CARD, ID, PASSWORD = "key", "card", "id", "password"
_PRIORITY = (KEY, ID, CARD, PASSWORD)  # for two finds over the same span

# A key or token: a long random run of letters, digits, "-" and "_", holding both letters and digits. Real
# keys are long, so this one rule covers every provider's key form without a list of prefixes to keep current.
_KEY = re.compile(r"(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{32,}(?![A-Za-z0-9_-])")
# 13 to 19 digits, single spaces or dashes allowed between them; never after "+", which starts a phone number.
_CARD = re.compile(r"(?<![0-9A-Za-z+])[0-9](?:[ -]?[0-9]){12,18}(?![0-9A-Za-z])")
_ID = re.compile(r"(?<![0-9A-Za-z])[0-9]{17}[0-9Xx](?![0-9A-Za-z])")
_WORD = re.compile(r"[!-~]+")  # a run of printable ASCII: Chinese characters and spaces end a word
_WORD_EDGES = ",.;:'\"()[]{}<>"  # prose punctuation around a word, never part of a password
_PASSWORD_SYMBOLS = set("!@#$%^&*+=?~")  # "_", ".", "-" and brackets are code's and prose's too
PASSWORD_MIN = 8

# Spans never looked into: links, email addresses, Windows paths
_LEFT_ALONE = re.compile(r"(?:https?://|www\.)[!-~]+|[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+"
                         r"|[A-Za-z]:\\[!-~]*|\\\\[!-~]+", re.IGNORECASE)

_MARKER = "⟦{}⟧"
_MARKER_FOUND = re.compile(r"⟦\s*([0-9]+)\s*⟧")


@dataclass(frozen=True)
class PrivatePart:
    """One part that looks private: its kind, and where it starts and ends in the text."""

    kind: str
    start: int
    end: int


def _luhn(digits: str) -> bool:
    """The card-number checksum: from the right, every second digit doubled (less 9 past 9); the sum ends in 0."""
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def _resident_id(text: str) -> bool:
    """GB 11643's checks: a real birth date in digits 7-14, and the ISO 7064 MOD 11-2 check character."""
    try:
        born = date(int(text[6:10]), int(text[10:12]), int(text[12:14]))
    except ValueError:
        return False
    if not date(1900, 1, 1) <= born <= date.today():
        return False
    total = sum(int(d) * pow(2, 17 - i, 11) for i, d in enumerate(text[:17]))
    check = (12 - total % 11) % 11
    return text[17].upper() == ("X" if check == 10 else str(check))


def _candidates(text: str):
    for found in _KEY.finditer(text):
        word = found.group()
        if any(c.isalpha() for c in word) and any(c.isdigit() for c in word):
            yield PrivatePart(KEY, found.start(), found.end())
    for found in _ID.finditer(text):
        if _resident_id(found.group()):
            yield PrivatePart(ID, found.start(), found.end())
    for found in _CARD.finditer(text):
        if _luhn(re.sub(r"[ -]", "", found.group())):
            yield PrivatePart(CARD, found.start(), found.end())
    for found in _WORD.finditer(text):
        word = found.group().strip(_WORD_EDGES)
        if (len(word) >= PASSWORD_MIN and any(c.islower() for c in word) and any(c.isupper() for c in word)
                and any(c.isdigit() for c in word) and _PASSWORD_SYMBOLS & set(word)):
            start = found.start() + found.group().index(word)
            yield PrivatePart(PASSWORD, start, start + len(word))


def find_private(text: str) -> list[PrivatePart]:
    """Every part of text that looks private, in reading order, none overlapping another."""
    looked_into = _LEFT_ALONE.sub(lambda left: " " * len(left.group()), text)  # same length: positions hold
    kept: list[PrivatePart] = []
    for part in sorted(_candidates(looked_into),
                       key=lambda p: (p.start, p.start - p.end, _PRIORITY.index(p.kind))):
        if not kept or part.start >= kept[-1].end:
            kept.append(part)
    return kept


def marker(number: int) -> str:
    """What stands in the text sent for the private part with this number, counted from 1."""
    return _MARKER.format(number)


def hide(text: str, parts: list[PrivatePart]) -> tuple[str, list[str]]:
    """The text with each part replaced by its marker, and the parts it hid, in order."""
    hidden, originals, at = [], [], 0
    for number, part in enumerate(parts, start=1):
        hidden += [text[at:part.start], marker(number)]
        originals.append(text[part.start:part.end])
        at = part.end
    return "".join(hidden) + text[at:], originals


def put_back(translation: str, originals: list[str]) -> tuple[str, list[str]]:
    """The translation with each marker replaced by its hidden part, and the parts whose marker it lost."""
    seen: set[int] = set()

    def restore(found: re.Match) -> str:
        number = int(found.group(1))
        if not 1 <= number <= len(originals):
            return found.group()
        seen.add(number)
        return originals[number - 1]

    restored = _MARKER_FOUND.sub(restore, translation)
    return restored, [part for number, part in enumerate(originals, start=1) if number not in seen]
