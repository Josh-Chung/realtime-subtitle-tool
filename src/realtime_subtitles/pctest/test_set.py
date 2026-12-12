"""The public test slice (audio-and-recognition.md RE4, RE6).

A slice of ASCEND's test split: only clips its authors label "mixed" (Chinese
and English in one utterance), every k-th one in clip-id order, so the slice
spreads over all the recorded conversations and speakers and is the same
every time it is cut. The clips are joined into one recording with a second
of silence after each, and each clip's span is kept beside its transcript;
the PC test scores the recording whole against all the transcripts in order.

Test my PC (RE6) downloads the slice as cut, pinned like a model file
(test_slice.toml), into the data folder's test-sets/ascend-slice/.
"""

import tomllib
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from realtime_subtitles.audio.convert import ALL_CHANNELS, RECOGNIZER_RATE, Resampler, to_mono
from realtime_subtitles.infra.paths import data_root
from realtime_subtitles.infra.pinned import PinnedFile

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


SLICE_MANIFEST = Path(__file__).with_name("test_slice.toml")
SLICE_FOLDER = Path("test-sets") / "ascend-slice"
SLICE_WAV = "ascend-slice.wav"
SLICE_REFERENCES = "references.tsv"


def load_slice() -> dict:
    return tomllib.loads(SLICE_MANIFEST.read_text(encoding="utf-8"))


def slice_files() -> list[PinnedFile]:
    """The slice's files, each with its download address, size and SHA-256."""
    manifest = load_slice()
    return [PinnedFile(file["name"], manifest["release"] + file["name"], file["size"], file["sha256"])
            for file in manifest["files"]]


def slice_dir() -> Path:
    return data_root() / SLICE_FOLDER


def slice_reference(folder: Path) -> str:
    """The slice's transcripts in order, one per line: the text it is scored against."""
    lines = (folder / SLICE_REFERENCES).read_text(encoding="utf-8").splitlines()
    return "\n".join(line.split("\t", 3)[3] for line in lines)


def read_wav_16k(path: Path) -> np.ndarray:
    """A 16-bit PCM WAV at any rate and channel count, as 16 kHz mono float32."""
    with wave.open(str(path), "rb") as wav:
        if wav.getsampwidth() != 2:
            raise ValueError(f"{path.name}: only 16-bit PCM WAV is supported")
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(np.float32) / 32768
        resampler = Resampler(wav.getframerate())
        mono = to_mono(samples, wav.getnchannels(), ALL_CHANNELS)
    return np.concatenate([resampler.process(mono), resampler.flush()])
