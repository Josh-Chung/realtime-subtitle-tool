"""Fixtures shared across test folders."""

import pytest

from realtime_subtitles.infra import wording
from realtime_subtitles.pctest.test_set import read_wav_16k, slice_dir
from realtime_subtitles.recognition import models
from realtime_subtitles.recognition.engine import CHUNK_SECONDS, FINAL, MICROPHONE
from realtime_subtitles.recognition.sherpa_engine import create_engine


@pytest.fixture(autouse=True)
def english_interface():
    """Every test starts and ends with the English interface: a test that loads a catalog never leaks it (issue #5)."""
    yield
    wording.use(wording.ENGLISH)


CHOSEN = "x-asr-zh-en-480ms"  # the PC test's choice (docs/pc-test-report.md)


@pytest.fixture(scope="session")
def chosen_model_events_on_slice():
    """The public ASCEND slice's transcript lines and every event the chosen
    model gives for it, decoded once per test run in the app's 480 ms chunks."""
    folder = slice_dir()
    spec = models.load_model_spec(CHOSEN)
    if models.check_files(spec, models.model_dir(spec)) or not (folder / "ascend-slice.wav").exists():
        pytest.skip("the chosen model or the ASCEND slice is not in the data folder")
    lines = (folder / "references.tsv").read_text(encoding="utf-8").splitlines()
    audio, engine, events = read_wav_16k(folder / "ascend-slice.wav"), create_engine(CHOSEN, MICROPHONE), []
    step = int(16000 * CHUNK_SECONDS)
    for offset in range(0, len(audio), step):
        events += engine.accept(audio[offset : offset + step])
    return [line.split("\t", 3)[3] for line in lines], events + engine.finish()


@pytest.fixture(scope="session")
def chosen_model_on_slice(chosen_model_events_on_slice):
    """The public ASCEND slice's transcript lines and the chosen model's finals for it."""
    lines, events = chosen_model_events_on_slice
    return lines, [e.text for e in events if e.kind == FINAL]


@pytest.fixture(scope="session")
def qapp():
    """One Qt application for every window test, on the real Windows platform (the flags are read back from it)."""
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])
