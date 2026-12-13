"""When each word and each line was spoken, for the pipeline timing tool (phase-2-execution.md Step 3).

Step 3 times a word in a partial from that word's own latest timestamp, and a
final line from its last word's -- or, for a piece cut from an engine line's
final, from the engine line's last word -- against the limit of what closed
the line. The app's events carry only a line's first and newest times, so the
tool reads the model's per-token times instead, without changing the app:

- TokenTap stands in front of the loaded model and keeps, per decoding
  thread, the latest result it gave: its tokens and their timestamps.
- TimedEngine wraps one source's engine. After each step it notes when each
  new word was spoken, then replays the step's events through its own copy
  of the line cutting (SentenceLines gives the same pieces for the same
  events) to note when each piece's last word was spoken, and what closed it:
  a piece closed as the text streams in is known by its cut; an engine line,
  and each piece cut from its final, by what closed the engine line.
- The engine's length limit closes a line once the audio given since the
  line began reaches the limit plus one chunk: the model decodes a chunk only
  once the next has come, so every such line measured 20.64 s on the four
  PC-test recordings (2026-12-14), while the longest line the silence closed
  measured 20.16 s. Any shorter line, the silence closed.
- SpokenTimes holds both, per source, for the timer that reads the UI queue.

A word is a Chinese character or an English word or number, as TR3 and the
line cutting count them. Only times are kept, never text (B1).
"""

import re
import threading
from collections import deque

from realtime_subtitles.audio.convert import RECOGNIZER_RATE
from realtime_subtitles.pipeline.sentence_lines import CJK, COMMAS, EARLY_COMMA, WORD, SentenceLines, width
from realtime_subtitles.recognition.engine import CHUNK_SECONDS, FINAL, RecognitionEvent

# A token that starts a new word begins with the model's mark (U+2581), which sherpa-onnx's results give
# as a space (seen 2026-12-13, sherpa-onnx 2.0.4)
WORD_STARTS = (" ", "▁")
JOINERS = "'’.,-"  # between letters or digits they keep one word: it's, 3.5, 1,000, well-known
LETTER_OR_DIGIT = re.compile(r"[A-Za-z0-9]")
SAME_TIME = 1e-6  # s: two times this close are the same moment

# What closed a line (Step 3 judges each against its own limit)
SENTENCE_END = "sentence end"  # cut as the text streamed in, at a sentence end
COMMA_PAST_30 = "comma past 30"  # ... at a comma, once the part before it was wider than 30 (RE8)
FALLBACK_40 = "40 fallback"  # ... at its last comma that fit, once the sentence grew wider than 40
LENGTH_LIMIT = "length limit"  # an engine line the engine's length limit closed, and the pieces cut from its final
SILENCE = "silence"  # an engine line the line-closing silence closed, and the pieces cut from its final
UNMATCHED = "not matched"  # a shown line the tool found no note for
STREAMED = (SENTENCE_END, COMMA_PAST_30, FALLBACK_40)


def word_times(tokens, times) -> list[float]:
    """Each word's latest timestamp, in order, from a result's tokens and their times."""
    words: list[float] = []
    in_word = False  # the last token was part of an English word or number, or a joiner inside one
    for token, at in zip(tokens, times):
        bare = token.lstrip("".join(WORD_STARTS))
        if CJK.search(bare):
            words += [at] * len(CJK.findall(bare))
            in_word = False
        elif LETTER_OR_DIGIT.search(bare):
            if in_word and not token.startswith(WORD_STARTS):
                words[-1] = at  # more of the same word: its latest timestamp moves on
            else:
                words.append(at)
            in_word = True
        else:
            in_word = in_word and bare != "" and all(mark in JOINERS for mark in bare)
    return words


def count_words(text: str) -> int:
    """How many words a line holds, as word_times counts them."""
    return len(CJK.findall(text)) + len(WORD.findall(text))


def streamed_kind(text: str) -> str:
    """Which cut closed a piece as the text streamed in: its sentence end, or a comma by the rule that cut there."""
    if text.rstrip()[-1:] in COMMAS + ",;:":
        return COMMA_PAST_30 if width(text) > EARLY_COMMA else FALLBACK_40
    return SENTENCE_END


class TokenTap:
    """Stands in front of a loaded sherpa-onnx recognizer, keeping each decoding thread's latest result."""

    def __init__(self, recognizer):
        self._recognizer, self._latest = recognizer, {}

    def __getattr__(self, name):
        return getattr(self._recognizer, name)

    def get_result_all(self, stream):
        result = self._recognizer.get_result_all(stream)
        self._latest[threading.get_ident()] = result
        return result

    def take(self):
        """The calling thread's latest result since it last took one, or None."""
        return self._latest.pop(threading.get_ident(), None)


class SpokenTimes:
    """Per source: the words not yet shown, each with when it was spoken, and when each line's last word was."""

    def __init__(self):
        self._words: dict[str, deque] = {}
        self._lines: dict[str, deque] = {}
        self._lock = threading.Lock()

    def add_words(self, source: str, times: list[float]) -> None:
        with self._lock:
            self._words.setdefault(source, deque()).extend(times)

    def add_line(self, source: str, end: float, spoken: float, closed_by: str) -> None:
        with self._lock:
            self._lines.setdefault(source, deque()).append((end, spoken, closed_by))

    def shown(self, source: str, end: float) -> list[float]:
        """The words an event ending at end shows for the first time: when each was spoken, each once."""
        with self._lock:
            words, first = self._words.get(source, deque()), []
            while words and words[0] <= end + SAME_TIME:
                first.append(words.popleft())
            return first

    def line(self, source: str, end: float) -> tuple[float, str]:
        """When the last word of a shown line ending at end was spoken, and what closed the line. Lines never
        shown -- dropped as an echo, or all filler -- are passed over; a line not found counts from its own end."""
        with self._lock:
            lines = self._lines.get(source, deque())
            found = next((i for i, (line_end, _, _) in enumerate(lines) if abs(line_end - end) <= SAME_TIME), None)
            if found is None:
                return end, UNMATCHED
            for _ in range(found):
                lines.popleft()
            _, spoken, closed_by = lines.popleft()
            return spoken, closed_by


class _Replay:
    """Hands the copy of the line cutting the events the engine just gave."""

    def __init__(self):
        self.events: list[RecognitionEvent] = []

    def accept(self, samples) -> list[RecognitionEvent]:
        return self.events


class TimedEngine:
    """One source's engine, noting in spoken when each new word and each line's last word was spoken."""

    def __init__(self, engine, source: str, tap: TokenTap, spoken: SpokenTimes, one_sentence: bool,
                 length_limit: float):
        self._engine, self._source, self._tap, self._spoken = engine, source, tap, spoken
        self._replay = _Replay()
        self._lines = SentenceLines(self._replay, one_sentence)
        self._words: list[float] = []  # the open engine line's words, when each was spoken
        self._closed = 0  # how many of them are in pieces already closed
        self._length_limit = length_limit  # s: the engine's own, read from its runtime's settings
        self._heard = 0.0  # s of audio given to the engine, on the stream's clock
        self._line_start = 0.0  # s: where the open engine line began, on the same clock
        self.closed: list[tuple[float, float, str]] = []  # per engine line: its length, the gap after its last word,
        #                                                   and what closed it -- numbers only (B1)

    def accept(self, samples) -> list[RecognitionEvent]:
        events = self._engine.accept(samples)
        if samples is not None:
            self._heard += samples.size / RECOGNIZER_RATE
        return self._note(events)

    def finish(self) -> list[RecognitionEvent]:
        return self._note(self._engine.finish())

    def _note(self, events: list[RecognitionEvent]) -> list[RecognitionEvent]:
        result = self._tap.take()
        if events and result is not None and len(result.timestamps):
            offset = events[-1].end - result.timestamps[-1]  # the model times tokens from the line's start
            self._line_start = offset
            line = [offset + at for at in word_times(result.tokens, result.timestamps)]
            if len(line) > len(self._words):
                self._spoken.add_words(self._source, line[len(self._words):])
            self._words = line
        for event in events:  # one at a time, so a piece is known to come from a partial or from the final
            self._replay.events = [event]
            engine_closed = self._engine_closed() if event.kind == FINAL else ""
            for piece in self._lines.accept(None):
                if piece.kind == FINAL:
                    self._spoken.add_line(self._source, piece.end, self._last_word(piece, event),
                                          engine_closed or streamed_kind(piece.text))
            if event.kind == FINAL:
                self._words, self._closed = [], 0
        return events

    def _engine_closed(self) -> str:
        """What closed the engine line now ending: its length limit, or the line-closing silence."""
        length = self._heard - self._line_start
        closed_by = LENGTH_LIMIT if length >= self._length_limit + CHUNK_SECONDS - SAME_TIME else SILENCE
        self.closed.append((length, self._heard - (self._words[-1] if self._words else self._line_start), closed_by))
        return closed_by

    def _last_word(self, piece: RecognitionEvent, event: RecognitionEvent) -> float:
        """When a closed piece's last word was spoken."""
        self._closed += count_words(piece.text)
        if event.kind == FINAL:  # cut from the engine line's final: from the engine line's last word (Step 3)
            return self._words[-1] if self._words else event.end
        if 0 < self._closed <= len(self._words):
            return self._words[self._closed - 1]
        return piece.end
