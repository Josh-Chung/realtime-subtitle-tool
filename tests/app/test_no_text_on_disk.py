"""No text on disk (B1; the M5 gate): a recognized phrase reaches no file under the app's folders.

A child process runs the real pipeline -- the real model on the public-domain
test WAV, the real transcript writer, the log file, a settings save, and a
stub translator whose usage is counted -- with %APPDATA%, %LOCALAPPDATA% and
%TEMP% pointed at fresh folders. Then every file under them is searched for
the phrase, as UTF-8 and as UTF-16: with transcript saving off; with it on,
where only the save folder may hold it; and after the process is killed
mid-session. The child says only whether it recognized the phrase, never
the text. The app has no crash report yet (phase-2 Step 3); it will live
under these folders, so this scan covers it once it exists.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from realtime_subtitles.recognition import models

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "zh_en_librivox.wav"
MODEL_DIR = Path(os.environ.get("RTS_MODEL_DIR") or models.model_dir(models.load_model_spec()))
needs_model = pytest.mark.skipif(not MODEL_DIR.is_dir(), reason=f"model not downloaded: {MODEL_DIR}")
PHRASES = ("seven years ago", "许多梦")  # what the test WAV decodes to (tests/app/test_main.py)
SPEED = 2.0  # the WAV plays at twice real time

CHILD = r"""
import copy, os, queue, sys, time, wave
from pathlib import Path

import numpy as np

from realtime_subtitles.recognition import sherpa_engine

models_root, wav_path, mode, save, speed = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4]), float(sys.argv[5])
phrases = sys.argv[6:]
sherpa_engine.model_dir = lambda spec: models_root / spec.key  # the model from its real folder; everything else here

from realtime_subtitles.app.gui import open_sinks
from realtime_subtitles.app.translate import usage_file
from realtime_subtitles.audio.devices import LOOPBACK, AudioDevice
from realtime_subtitles.infra.log import start_log_file
from realtime_subtitles.infra.paths import data_root
from realtime_subtitles.infra.settings import load_defaults, save_setting
from realtime_subtitles.pipeline.coordinator import TRANSLATED, Line
from realtime_subtitles.pipeline.session import Session, StreamPlan
from realtime_subtitles.recognition.engine import PC_AUDIO
from realtime_subtitles.recognition.sherpa_engine import EngineMaker
from realtime_subtitles.recognition.models import load_model_spec
from realtime_subtitles.translation.provider import ProviderReply
from realtime_subtitles.translation.quota import Usage
from realtime_subtitles.translation.translator import Translator

with wave.open(str(wav_path)) as recording:
    audio = np.frombuffer(recording.readframes(recording.getnframes()), dtype=np.int16).astype(np.float32) / 32768


class WavLoopback:
    device = AudioDevice("Test speakers", LOOPBACK, 1, 16000, True, 0)

    def __init__(self):
        self.started, self.sent = time.monotonic(), 0

    def read_ready(self):
        # the WAV, then silence, at the same speed: the last sentence needs silence after it to end
        due = round((time.monotonic() - self.started) * speed * 16000)
        piece = np.concatenate([audio[self.sent:due], np.zeros(max(0, due - max(self.sent, audio.size)), np.float32)])
        self.sent = max(self.sent, due)
        return piece

    def close(self):
        pass


class StubProvider:
    name, label = "stub", "Stub"

    def translate(self, request, timeout):
        return ProviderReply("(stub)", characters=len(request.text))


start_log_file(data_root() / "logs")
settings = copy.deepcopy(load_defaults())
settings["transcript"].update(enabled=mode != "off", plain_text=True, srt=True)
settings["save_folder"]["path"] = str(save)
save_setting("transcript", "enabled", mode != "off")  # a settings file, to be searched too
ui = queue.Queue()
translator = Translator(StubProvider(), ("en", "zh"), usage=Usage(usage_file()), notify=ui.put)
engines = EngineMaker(load_model_spec().key)
session = Session([StreamPlan(PC_AUDIO, WavLoopback, lambda: engines(PC_AUDIO))], ui,
                  lambda: open_sinks(settings, ui.put, save / "default"), translate=translator.translate)
translator.start()
session.start()
heard, translated, deadline = set(), False, time.monotonic() + audio.size / 16000 / speed + 10.0
while time.monotonic() < deadline and (len(heard) < len(phrases) or not translated):
    try:
        item = ui.get(timeout=0.1)
    except queue.Empty:
        continue
    if isinstance(item, Line):
        heard |= {phrase for phrase in phrases if phrase in item.final.text.lower()}
        translated = translated or item.status == TRANSLATED  # its usage count is saved before it is answered
print("recognized" if len(heard) == len(phrases) else "not recognized", flush=True)
if mode == "crash":
    time.sleep(60)  # killed here, mid-session
session.stop()
translator.stop()
print("stopped", flush=True)
"""


def holders(folder: Path) -> list[str]:
    """The files under folder that hold any phrase, as UTF-8 or UTF-16."""
    found = []
    for path in folder.rglob("*"):
        if path.is_file():
            data = path.read_bytes().lower()
            if any(phrase.encode(encoding) in data for phrase in PHRASES for encoding in ("utf-8", "utf-16-le")):
                found.append(path.relative_to(folder).as_posix())
    return found


@needs_model
@pytest.mark.parametrize("mode", ["off", "on", "crash"])
def test_a_recognized_phrase_reaches_no_file_but_the_save_folder(tmp_path, mode):
    roots = {name: tmp_path / name for name in ("appdata", "localappdata", "temp")}
    for folder in roots.values():
        folder.mkdir()
    save = tmp_path / "save"
    env = {**os.environ, "APPDATA": str(roots["appdata"]), "LOCALAPPDATA": str(roots["localappdata"]),
           "TEMP": str(roots["temp"]), "TMP": str(roots["temp"]), "PYTHONIOENCODING": "utf-8"}
    env.pop("RTS_DATA_DIR", None)  # logs go to the fresh %LOCALAPPDATA%
    child = subprocess.Popen([sys.executable, "-c", CHILD, str(MODEL_DIR.parent), str(FIXTURE), mode, str(save),
                              str(SPEED), *PHRASES], stdout=subprocess.PIPE, text=True, env=env)
    try:
        assert child.stdout.readline().strip() == "recognized"  # else the search below proves nothing
        if mode != "crash":
            assert child.stdout.readline().strip() == "stopped"
    finally:
        child.kill()
        child.wait()
    written = sorted(path.relative_to(tmp_path).as_posix() for folder in roots.values()
                     for path in folder.rglob("*") if path.is_file())
    assert any(name.endswith(".log") for name in written) and "appdata/RealtimeSubtitles/settings.json" in written
    assert "appdata/RealtimeSubtitles/usage.json" in written  # the translator counted what it sent
    assert {name: holders(folder) for name, folder in roots.items()} == {name: [] for name in roots}
    saved = holders(save) if save.exists() else []
    assert saved if mode != "off" else not save.exists()  # with saving on, the save folder holds the lines
