"""One candidate's PC-test run (audio-and-recognition.md RE4).

Each stream -- PC audio and the microphone -- plays its test recordings one
after another, 2 s apart, repeated until the stream is long enough (RE4 asks
for 10 minutes or more with both running). Both streams run side by side,
each with its own engine. Every recording that has a reference text is scored
whole, on the first pass only: its finals are the ones that start inside its
span, and the 2 s gap is longer than any endpoint rule, so no final spans two
recordings.
"""

import re
from dataclasses import dataclass

import numpy as np

from realtime_subtitles.audio.convert import RECOGNIZER_RATE
from realtime_subtitles.pctest.scoring import Score, score
from realtime_subtitles.pctest.speed import SpeedResult, run_streams
from realtime_subtitles.recognition.engine import FINAL, Engine, RecognitionEvent

ITEM_GAP_SECONDS = 2.0
SCRIPT_LINE = re.compile(r"^\d+\.\s+(.*\S)\s*$")
STRUCK_OUT = re.compile(r"~~.*?~~")  # the reader's mark for words not said


@dataclass(frozen=True)
class TestItem:
    name: str
    samples: np.ndarray  # 16 kHz mono float32
    reference: str | None  # None: played for load only, not scored


@dataclass(frozen=True)
class CandidateResult:
    speed: dict[str, SpeedResult]
    scores: dict[str, Score]


def reference_from_script(text: str) -> str:
    """The reading script's numbered lines, one per line, numbers removed.

    The reader marks the script to match the recording: ~~words~~ were not
    said and are dropped; ==words== were said in addition and are kept.
    """
    lines = (m.group(1) for line in text.splitlines() if (m := SCRIPT_LINE.match(line)))
    return "\n".join(STRUCK_OUT.sub("", line).replace("==", "").strip() for line in lines)


def stream_seconds(items: list[TestItem], seconds: float) -> float:
    """How long a stream of these items plays: the seconds asked, never less than one whole pass (each item is scored)."""
    one_pass = sum(len(item.samples) for item in items) + len(items) * int(ITEM_GAP_SECONDS * RECOGNIZER_RATE)
    return max(one_pass, int(seconds * RECOGNIZER_RATE)) / RECOGNIZER_RATE


def build_stream(items: list[TestItem], seconds: float) -> tuple[np.ndarray, list[tuple[str, float, float]]]:
    """The items in order with gaps, repeated and cut to stream_seconds(); spans of the first pass."""
    gap = np.zeros(int(ITEM_GAP_SECONDS * RECOGNIZER_RATE), dtype=np.float32)
    one_pass, spans, offset = [], [], 0
    for item in items:
        spans.append((item.name, offset / RECOGNIZER_RATE, (offset + len(item.samples)) / RECOGNIZER_RATE))
        one_pass += [item.samples.astype(np.float32), gap]
        offset += len(item.samples) + len(gap)
    pass_audio = np.concatenate(one_pass)
    length = round(stream_seconds(items, seconds) * RECOGNIZER_RATE)
    return np.tile(pass_audio, int(np.ceil(length / len(pass_audio))))[:length], spans


def score_items(events: list[RecognitionEvent], items: list[TestItem], spans: list[tuple[str, float, float]]) -> dict[str, Score]:
    """Each referenced item's finals from the first pass, scored against its reference."""
    first_pass_end = spans[-1][2] + ITEM_GAP_SECONDS
    heard: dict[str, list[str]] = {name: [] for name, _, _ in spans}
    for event in events:
        if event.kind != FINAL or event.start >= first_pass_end:
            continue
        owner = next((name for name, start, _ in reversed(spans) if start <= event.start), spans[0][0])
        heard[owner].append(event.text)
    return {item.name: score(item.reference, " ".join(heard[item.name])) for item in items if item.reference}


def run_candidate(
    engines: dict[str, Engine],
    streams: dict[str, list[TestItem]],
    seconds: float,
    chunk_seconds: float,
    paced: bool = True,
) -> CandidateResult:
    """Run every stream at once with its own engine; score and time each."""
    sources = list(streams)
    built = {source: build_stream(streams[source], seconds) for source in sources}
    results = run_streams([(engines[source], built[source][0]) for source in sources], chunk_seconds, paced)
    scores: dict[str, Score] = {}
    for source, (events, _) in zip(sources, results):
        for name, item_score in score_items(events, streams[source], built[source][1]).items():
            scores[name] = scores[name] + item_score if name in scores else item_score
    return CandidateResult({source: speed for source, (_, speed) in zip(sources, results)}, scores)


SPEED_BAR = 0.5  # real-time factor per stream, with both streams running (RE4)
TIE_POINTS = 0.01  # the default wins a tie within 1 point of mixed error rate


@dataclass(frozen=True)
class Outcome:
    worst_real_time_factor: float  # the slower of the two streams
    mixed_error_rate: float


def decide(outcomes: dict[str, Outcome], default: str) -> str | None:
    """RE4's decision rule; None means no candidate passed the speed bar (escalate)."""
    fast_enough = {key: o for key, o in outcomes.items() if o.worst_real_time_factor <= SPEED_BAR}
    if not fast_enough:
        return None
    best = min(fast_enough, key=lambda key: fast_enough[key].mixed_error_rate)
    gap = fast_enough[default].mixed_error_rate - fast_enough[best].mixed_error_rate if default in fast_enough else None
    if gap is not None and round(gap, 9) <= TIE_POINTS:  # rounded: 0.13 - 0.12 is 0.010000000000000009
        return default
    return best
