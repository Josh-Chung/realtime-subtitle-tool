"""One sentence per line (docs/one-sentence-per-line.md).

The recognizer closes a final only at a pause or after 20 s of speech, so a
line from a video can hold five sentences. SentenceLines wraps any engine and
closes a line at each sentence end the moment it shows in the running text,
and at each comma whose part before it is wider than EARLY_COMMA; a sentence
still wider than LIMIT is cut at its last comma that fits. Each piece is a
final: translated, echo-checked and saved on its own.

The recognizer and its pause rules are untouched, so the PC test still
holds. Pieces close early only while the engine's text keeps what was
already closed (X-ASR only ever adds to its text, measured 2026-12-11), so
no text that may still change is translated (TR1). If the engine rewords
closed text, the pieces sent stay as they are, and the rest starts after as
many words as they hold (RE8), so no reworded stretch is sent twice.

The user can switch it off, for music, whose lyrics it cuts mid-phrase
(Settings Contract row 17); off, the engine's own lines pass unchanged. A
switch applies once the engine has no line in progress: inside one, the
engine's text still holds the sentences already sent, so switching there
would double or drop words.
"""

import re
from dataclasses import replace
from itertools import accumulate

import numpy as np

from realtime_subtitles.recognition.engine import FINAL, Engine, RecognitionEvent

LIMIT = 40  # about two lines in the window: 40 Chinese characters or 20 English words
EARLY_COMMA = 30  # a comma cuts at once when the part before it is wider than this (Josh, 2026-12-14)
ENDS = "。？！?!"  # each ends a sentence at once; an English "." only before a space
COMMAS = "，、；："  # each is a place to cut a long sentence; English , ; : only before a space
CJK = re.compile(r"[㐀-鿿豈-﫿]")
WORD = re.compile(r"[A-Za-z0-9]+(?:['’.,\-][A-Za-z0-9]+)*")  # 3.5, 1,000 and it's are one word each


def _widths(text: str) -> list[int]:
    """widths[k] is the width of text[:k]: a Chinese character 1, an English word or number 2."""
    marks = [0] * (len(text) + 1)
    for match in CJK.finditer(text):
        marks[match.start() + 1] += 1
    for match in WORD.finditer(text):
        marks[match.start() + 1] += 2
    return list(accumulate(marks))


def width(text: str) -> int:
    return _widths(text)[-1]


def _word_starts(text: str) -> list[int]:
    """Where each word starts: a Chinese character, or an English word or number, each one word (RE8)."""
    return sorted([match.start() for match in CJK.finditer(text)] + [match.start() for match in WORD.finditer(text)])


def after_words(text: str, count: int) -> str:
    """text after its first count words, from the next word on: the marks and spaces after them are left out."""
    starts = _word_starts(text)
    return text[starts[count]:] if count < len(starts) else ""


def _before_space(text: str, i: int) -> bool:
    return i + 1 < len(text) and text[i + 1].isspace()


def cut_points(text: str) -> list[int]:
    """Where text's lines end, as indices just after each cut; the text after the last cut is still open.

    A cut, once found, stays where it is however the text grows."""
    w = _widths(text)
    cuts, start, stuck, i = [], 0, False, 0
    while i < len(text):
        if text[i] in ENDS or (text[i] == "." and _before_space(text, i)):
            end = i + 1
            while end < len(text) and text[end] in ENDS:  # "?!" ends one sentence
                end += 1
            if w[end] > w[start]:  # a mark with no words before it joins the next sentence
                cuts.append(end)
                start = end
            i, stuck = end, False
            continue
        at_comma = text[i] in COMMAS or (text[i] in ",;:" and _before_space(text, i))
        if at_comma and w[i + 1] - w[start] > EARLY_COMMA:  # long enough already: cut here at once
            cuts.append(i + 1)
            start, stuck = i + 1, False
            i += 1
            continue
        if not stuck and w[i + 1] - w[start] > LIMIT:
            comma = next((k for k in range(i - 1, start - 1, -1)
                          if (text[k] in COMMAS or (text[k] in ",;:" and _before_space(text, k)))
                          and 0 < w[k + 1] - w[start] <= LIMIT), None)
            if comma is None:
                stuck = True  # no comma fits now, and none can later: whole until its end or its next comma
            else:
                cuts.append(comma + 1)
                start = comma + 1
                continue
        i += 1
    return cuts


class SentenceLines:
    """Wraps an engine; its running text comes out one sentence per line. Used from one stream's thread."""

    def __init__(self, engine: Engine, one_sentence: bool = True):
        self._engine = engine
        self._one_sentence = self._chosen = one_sentence  # cutting now; what the user chose
        self._in_line = False  # the engine's line in progress: its text has shown, its final has not
        self._reset()

    def choose(self, one_sentence: bool) -> None:
        """The user's switch, from any thread; it applies at the end of the line in progress."""
        self._chosen = one_sentence

    def _reset(self) -> None:
        self._closed = ""  # the utterance's text that has gone out as finals
        self._start = None  # where the open piece starts, once it shows text
        self._last_end = None  # the end of the utterance's last partial
        self._early = True  # pieces may close before the engine's own final

    def accept(self, samples: np.ndarray) -> list[RecognitionEvent]:
        return self._lines(self._engine.accept(samples))

    def finish(self) -> list[RecognitionEvent]:
        return self._lines(self._engine.finish())

    def _lines(self, events: list[RecognitionEvent]) -> list[RecognitionEvent]:
        out = []
        for event in events:
            if not self._in_line:
                self._one_sentence = self._chosen
            if self._one_sentence:
                out += self._final(event) if event.kind == FINAL else self._partial(event)
            else:
                out.append(event)
            self._in_line = event.kind != FINAL and bool(event.text.strip())
        return out

    def _after_closed(self, text: str) -> str:
        """The engine's text past what has gone out as finals."""
        if text.startswith(self._closed):
            return text[len(self._closed):]
        return after_words(text, len(_word_starts(self._closed)))  # reworded: skip as many words (RE8)

    def _open_piece(self, event: RecognitionEvent, rest: str) -> None:
        if self._start is None and rest.strip():  # it starts where the last partial without it ended
            self._start = event.start if self._last_end is None else self._last_end

    def _partial(self, event: RecognitionEvent) -> list[RecognitionEvent]:
        if not event.text.startswith(self._closed):
            self._early = False  # text already closed changed: only the engine's final is fixed now
        rest = self._after_closed(event.text)
        self._open_piece(event, rest)
        out = []
        if self._early and (cuts := cut_points(rest)):
            out = self._finals(event, rest, cuts)
            self._closed += rest[:cuts[-1]]
            rest = rest[cuts[-1]:]
            # The next piece starts where the last partial without its first word ended (RE8), never
            # before the piece just closed: with no earlier partial, that is the only bound spoken order keeps.
            before = event.start if self._last_end is None else self._last_end
            self._start = max(before, out[-1].start) if rest.strip() else None
        self._last_end = event.end
        if rest.strip():
            out.append(replace(event, text=rest.strip(), start=self._start))
        return out

    def _final(self, event: RecognitionEvent) -> list[RecognitionEvent]:
        rest = self._after_closed(event.text)
        self._open_piece(event, rest)
        out = self._finals(event, rest, cut_points(rest) + [len(rest)]) if rest.strip() else []
        self._reset()
        return out

    def _finals(self, event: RecognitionEvent, rest: str, cuts: list[int]) -> list[RecognitionEvent]:
        """The pieces of rest up to its last cut, as finals sharing the open piece's time by width."""
        texts = [rest[a:b].strip() for a, b in zip([0] + cuts[:-1], cuts)]
        texts = [text for text in texts if text]
        start, end = self._start, max(event.end, self._start)
        shares = list(accumulate(max(width(text), 1) for text in texts))
        times = [start] + [start + (end - start) * share / shares[-1] for share in shares]
        return [RecognitionEvent(FINAL, text, event.source, times[k], times[k + 1], event.language)
                for k, text in enumerate(texts)]
