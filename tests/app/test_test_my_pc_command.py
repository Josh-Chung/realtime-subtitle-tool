"""--test-my-pc: the model checked, the slice fetched like a model, the runs, the report and the numbers saved (RE6)."""

import hashlib
import io
import json
import re
import time
import wave

import numpy as np
import pytest

from realtime_subtitles.app import test_my_pc_command as command
from realtime_subtitles.infra.pinned import PinnedFile
from realtime_subtitles.pctest import test_my_pc as check
from realtime_subtitles.recognition.engine import MICROPHONE, PC_AUDIO


def wav_bytes(seconds=0.5):
    out = io.BytesIO()
    with wave.open(out, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(np.zeros(int(16000 * seconds), dtype="<i2").tobytes())
    return out.getvalue()


def test_test_my_pc_loads_the_model_as_the_app_does_with_its_line_closing_silence(monkeypatch):
    made = []
    monkeypatch.setattr(command, "EngineMaker", lambda key, threads, silence: made.append((key, threads, silence)) or
                        (lambda source: f"engine for {source}"))
    engines = command.app_engines("x-asr-zh-en-480ms", 1.2)(2, (MICROPHONE, PC_AUDIO))
    assert made == [("x-asr-zh-en-480ms", 2, 1.2)]
    assert engines == {MICROPHONE: f"engine for {MICROPHONE}", PC_AUDIO: f"engine for {PC_AUDIO}"}


SLICE = {"ascend-slice.wav": wav_bytes(), "references.tsv": "a\t0.00\t0.50\tgood 早上\n".encode(), "CREDIT.md": b"# credit\n"}


class Server:
    """Serves the slice's files by address; can fail every request."""

    def __init__(self, fail=False):
        self.fail, self.asked = fail, []

    def __call__(self, url, offset=0):
        self.asked.append(url)
        if self.fail:
            raise OSError("connection dropped")
        return io.BytesIO(SLICE[url.rsplit("/", 1)[1]][offset:]), offset


class Lines(io.StringIO):
    """Output that counts its flushes: the window reads the lines as they come."""

    flushes = 0

    def flush(self):
        self.flushes += 1


@pytest.fixture
def ready(monkeypatch, tmp_path):
    monkeypatch.setenv("RTS_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(command.models, "check_files", lambda spec, folder: [])
    pins = [PinnedFile(name, f"https://example.test/{name}", len(body), hashlib.sha256(body).hexdigest())
            for name, body in SLICE.items()]
    monkeypatch.setattr(command, "slice_files", lambda: pins)
    monkeypatch.setattr(command, "cpu_name", lambda: "Test CPU")
    return tmp_path


def fast_pc(setup):
    return check.Measurement(setup, {source: 0.21 for source in setup.sources}, 0.4, 31.0, 950, 0.102)


def test_without_the_speech_model_it_says_how_to_get_it_and_fetches_nothing(ready, monkeypatch):
    monkeypatch.setattr(command.models, "check_files", lambda spec, folder: ["encoder-480ms.onnx: missing"])
    out, server = Lines(), Server()
    assert command.command(out, opener=server, measure_one=fast_pc) == 1
    assert "--download-model" in out.getvalue() and server.asked == []


def test_a_missing_slice_is_fetched_checked_then_measured_reported_and_saved_as_numbers(ready, tmp_path):
    out, server, report = Lines(), Server(), tmp_path / "report.json"
    assert command.command(out, report=report, opener=server, measure_one=fast_pc) == 0
    text = out.getvalue()
    assert len(server.asked) == 3 and "Downloading the public test slice" in text
    assert check.progress_line(check.run_event(1, check.Setup(2, check.BOTH))) in text.splitlines()  # fields, for the window
    assert "real-time factor 0.21" in text and "Recommendation: This PC keeps up with the default settings" in text
    assert out.flushes >= text.count("\n")  # every line reaches the window as it is printed
    saved = list((tmp_path / "pc-test").glob("test-my-pc-*.json"))
    assert len(saved) == 1
    record = json.loads(saved[0].read_text(encoding="utf-8"))
    assert record["runs"][0]["real_time_factors"] == {PC_AUDIO: 0.21, MICROPHONE: 0.21} and "早上" not in saved[0].read_text(encoding="utf-8")
    shown = json.loads(report.read_text(encoding="utf-8"))
    assert shown["recommendation"]["threads"] == 2 and shown["advice"].startswith("This PC keeps up")
    assert any(line.startswith("Run 1") for line in shown["details"])
    assert not any("Recommendation" in line or "This PC keeps up" in line for line in shown["details"])  # said once


def test_a_slice_that_cannot_be_fetched_is_named_and_nothing_is_measured(ready):
    measured = []
    out = Lines()
    code = command.command(out, opener=Server(fail=True), measure_one=lambda setup: measured.append(setup) or fast_pc(setup),
                           pause=lambda seconds: None)
    assert code == 1 and measured == []
    assert "could not be downloaded" in out.getvalue() and "again" in out.getvalue()


def test_a_slice_already_in_place_is_not_fetched_again(ready):
    folder = ready / "test-sets" / "ascend-slice"
    folder.mkdir(parents=True)
    for name, body in SLICE.items():
        (folder / name).write_bytes(body)
    server = Server()
    assert command.command(Lines(), opener=server, measure_one=fast_pc) == 0 and server.asked == []


def test_a_run_prints_how_far_it_is_while_it_measures(ready):
    def slow_pc(setup):
        time.sleep(0.3)
        return fast_pc(setup)

    out, window = Lines(), Lines()
    assert command.command(out, minutes=0.05, opener=Server(), measure_one=slow_pc, tick_seconds=0.05) == 0
    assert any(re.fullmatch(r"  0:0\d of 0:03", line) for line in out.getvalue().splitlines())  # a console reads these
    assert command.command(window, minutes=0.05, report=ready / "report.json", opener=Server(), measure_one=slow_pc,
                           tick_seconds=0.05) == 0
    ticks = [seen for line in window.getvalue().splitlines() if (seen := check.progress_of(line)) and "elapsed" in seen]
    assert ticks and all(tick["total"] == 3 for tick in ticks)  # the window turns these into its progress bar
