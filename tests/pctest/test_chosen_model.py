"""The M2 gate's regression check: fixed WAV clips stay within the chosen
model's recorded error rate (phase-2-execution.md M2; RE4)."""

import pytest

from realtime_subtitles.infra.paths import data_root
from realtime_subtitles.pctest.__main__ import CHUNK_SECONDS, SLICE, _read_16k
from realtime_subtitles.pctest.scoring import Score, score
from realtime_subtitles.recognition.engine import FINAL, MICROPHONE
from realtime_subtitles.recognition.sherpa_engine import create_engine
from tests.recognition.test_candidates import downloaded

CHOSEN = "x-asr-zh-en-480ms"
# docs/pc-test-report.md, 2026-12-10: the slice decoded alone, as here. Inside the
# gate's microphone stream it scored 107: the decoder carries context across recordings.
RECORDED = Score(108, 1057)
FOLDER = data_root() / SLICE


@downloaded(CHOSEN)
@pytest.mark.skipif(not (FOLDER / "ascend-slice.wav").exists(), reason="the ASCEND slice is not in the data folder")
def test_the_chosen_model_stays_within_its_recorded_error_rate_on_the_public_slice():
    lines = (FOLDER / "references.tsv").read_text(encoding="utf-8").splitlines()
    reference = "\n".join(line.split("\t", 3)[3] for line in lines)
    audio, engine, events = _read_16k(FOLDER / "ascend-slice.wav"), create_engine(CHOSEN, MICROPHONE), []
    step = int(16000 * CHUNK_SECONDS)
    for offset in range(0, len(audio), step):
        events += engine.accept(audio[offset : offset + step])
    result = score(reference, " ".join(e.text for e in events + engine.finish() if e.kind == FINAL))
    assert result.reference_tokens == RECORDED.reference_tokens
    assert result.errors <= RECORDED.errors, f"{result.rate:.1%} against the recorded {RECORDED.rate:.1%}"
