"""Mixed error rate (audio-and-recognition.md RE4).

Chinese is scored per character and English per word, in one alignment: the
text becomes a list of tokens -- each Chinese character, each English word or
number -- and the errors are the edit distance (substitutions, deletions and
insertions) between the reference's tokens and the recognizer's. Punctuation,
letter case and full-width forms do not count.
"""

import re
import unicodedata
from dataclasses import dataclass

# A CJK ideograph, or a run of letters and digits with inner apostrophes (I'm).
TOKEN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]|[a-z0-9]+(?:'[a-z0-9]+)*")


@dataclass(frozen=True)
class Score:
    errors: int
    reference_tokens: int

    @property
    def rate(self) -> float:
        return self.errors / self.reference_tokens

    def __add__(self, other: "Score") -> "Score":
        """Files add up by tokens, so a long file weighs more than a short one."""
        return Score(self.errors + other.errors, self.reference_tokens + other.reference_tokens)


def tokens(text: str) -> list[str]:
    """Chinese characters and lower-case English words, punctuation dropped."""
    text = unicodedata.normalize("NFKC", text).replace("\u2019", "'").lower()
    return TOKEN.findall(text)


def _edit_distance(reference: list[str], hypothesis: list[str]) -> int:
    previous = list(range(len(hypothesis) + 1))
    for row, wanted in enumerate(reference, 1):
        current = [row]
        for column, heard in enumerate(hypothesis, 1):
            current.append(min(previous[column] + 1, current[column - 1] + 1, previous[column - 1] + (wanted != heard)))
        previous = current
    return previous[-1]


def score(reference: str, hypothesis: str) -> Score:
    """The recognizer's errors against the reference text."""
    wanted = tokens(reference)
    if not wanted:
        raise ValueError("the reference text has nothing to score")
    return Score(_edit_distance(wanted, tokens(hypothesis)), len(wanted))
