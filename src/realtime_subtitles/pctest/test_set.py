"""The public test slice (audio-and-recognition.md RE4, RE6).

A slice of ASCEND's test split: only clips its authors label "mixed" (Chinese
and English in one utterance), every k-th one in clip-id order, so the slice
spreads over all the recorded conversations and speakers and is the same
every time it is cut. The clips are joined into one stream with a second of
silence after each, which lets a streaming recognizer close each clip's
sentence, and the time span of every clip is kept so its finals can be
scored against its own transcript.
"""

from dataclasses import dataclass

import numpy as np

from realtime_subtitles.audio.convert import RECOGNIZER_RATE

MIXED = "mixed"


@dataclass(frozen=True)
class Clip:
    clip_id: str
    language: str
    transcript: str
    samples: np.ndarray  # 16 kHz mono float32


def choose_clips(clips: list[Clip], seconds: float) -> list[Clip]:
    """Every k-th mixed-language clip in id order, until together they last `seconds`."""
    mixed = sorted((c for c in clips if c.language == MIXED), key=lambda c: c.clip_id)
    available = sum(len(c.samples) for c in mixed) / RECOGNIZER_RATE
    step = max(1, int(available // seconds)) if seconds > 0 else 1
    chosen, total = [], 0.0
    for clip in mixed[::step]:
        if total >= seconds:
            break
        chosen.append(clip)
        total += len(clip.samples) / RECOGNIZER_RATE
    return chosen


def join_clips(clips: list[Clip], gap_seconds: float = 1.0) -> tuple[np.ndarray, list[tuple[str, float, float]]]:
    """One stream of the clips, each followed by silence, and each clip's span in it."""
    gap = np.zeros(int(gap_seconds * RECOGNIZER_RATE), dtype=np.float32)
    pieces, spans, offset = [], [], 0
    for clip in clips:
        spans.append((clip.clip_id, offset / RECOGNIZER_RATE, (offset + len(clip.samples)) / RECOGNIZER_RATE))
        pieces += [clip.samples.astype(np.float32), gap]
        offset += len(clip.samples) + len(gap)
    return (np.concatenate(pieces) if pieces else np.zeros(0, dtype=np.float32)), spans
