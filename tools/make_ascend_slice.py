"""Cut the PC test's public slice from ASCEND's test split (RE4).

Development only: it needs pyarrow (requirements-dev.txt). Reads the pinned
ASCEND test file from the data folder's test-sets/ascend/, refuses it if its
SHA-256 does not match, and writes to test-sets/ascend-slice/:

- ascend-slice.wav: the chosen clips, 16 kHz mono 16-bit, a second of silence
  after each (realtime_subtitles.pctest.test_set);
- references.tsv: clip id, start and end in seconds, transcript;
- CREDIT.md: the dataset's credit and license (CC BY-SA 4.0), which the slice
  is shared under too: it travels with the slice wherever it goes (RE6).

Run from the repository root:
    .venv/Scripts/python tools/make_ascend_slice.py
"""

import hashlib
import io
import sys
import wave

import numpy as np
import pyarrow.parquet as pq

from realtime_subtitles.audio.convert import Resampler, to_mono, ALL_CHANNELS
from realtime_subtitles.infra.paths import data_root
from realtime_subtitles.pctest.test_set import Clip, choose_clips, join_clips

SOURCE = "test-sets/ascend/test-00000-of-00001.parquet"
SOURCE_SHA256 = "a4c81d2b5ed6124f052089a695972808c16e0ce0c365ec9773c5d1a8fcf043a7"  # Hugging Face LFS, read 2026-12-09
SLICE_SECONDS = 300
CREDIT = """# ASCEND slice: credit and license

This folder holds a slice of the test split of **ASCEND: A Spontaneous
Chinese-English Dataset for Code-switching in Multi-turn Conversation**, by
Holy Lovenia, Samuel Cahyawijaya, Genta Indra Winata, Peng Xu, Xu Yan, Zihan
Liu, Rita Frieske, Tiezheng Yu, Wenliang Dai, Elham J. Barezi and others
(Proceedings of the 13th Language Resources and Evaluation Conference, LREC
2022), as cited in the dataset's own card at
https://huggingface.co/datasets/CAiRE/ASCEND, revision
737e9800ae31be9932ba8464c80366559bd28424.

License: Creative Commons Attribution-ShareAlike 4.0 International
(https://creativecommons.org/licenses/by-sa/4.0/). Changes: only clips
labelled "mixed" were kept, every {step}-th in clip-id order, joined into one
recording with one second of silence after each clip.

The slice is shared under the same license. Realtime Subtitles downloads it
for Test my PC, to measure speech recognition on the user's own PC; that use
implies no endorsement by the dataset's authors.
"""


def _sha256(path) -> str:
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _clip_samples(wav_bytes: bytes) -> np.ndarray:
    with wave.open(io.BytesIO(wav_bytes), "rb") as wav:
        if wav.getsampwidth() != 2:
            raise ValueError("expected 16-bit clips")
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(np.float32) / 32768
        resampler = Resampler(wav.getframerate())
        mono = to_mono(samples, wav.getnchannels(), ALL_CHANNELS)
    return np.concatenate([resampler.process(mono), resampler.flush()])


def main() -> int:
    root = data_root()
    source = root / SOURCE
    if not source.is_file() or _sha256(source) != SOURCE_SHA256:
        print(f"{source} is missing or does not match its pin", file=sys.stderr)
        return 1
    table = pq.read_table(source, columns=["id", "audio", "transcription", "language"]).to_pylist()
    clips = [Clip(row["id"], row["language"], row["transcription"], _clip_samples(row["audio"]["bytes"])) for row in table]
    chosen = choose_clips(clips, SLICE_SECONDS)
    audio, spans = join_clips(chosen)
    out = root / "test-sets" / "ascend-slice"
    out.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out / "ascend-slice.wav"), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(np.clip(np.round(audio * 32767), -32767, 32767).astype("<i2").tobytes())
    transcripts = {clip.clip_id: clip.transcript for clip in chosen}
    lines = [f"{clip_id}\t{start:.2f}\t{end:.2f}\t{transcripts[clip_id]}\n" for clip_id, start, end in spans]
    (out / "references.tsv").write_text("".join(lines), encoding="utf-8", newline="\n")
    mixed_total = sum(len(c.samples) for c in clips if c.language == "mixed") / 16000
    step = max(1, int(mixed_total // SLICE_SECONDS))
    (out / "CREDIT.md").write_text(CREDIT.format(step=step), encoding="utf-8", newline="\n")
    print(f"{len(chosen)} clips, {sum(len(c.samples) for c in chosen) / 16000:.1f} s of speech, {len(audio) / 16000:.1f} s with gaps, every {step}th mixed clip -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
