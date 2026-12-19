"""A lookup's trace (B1, TR9; #7's Step 5): it reaches the translator alone, and no file but the lookups file.

A child process runs the real lookup flow -- the real Microsoft connector
pointed at a local stub, the real log file, a settings save, the usage count
and the real lookups file -- with %APPDATA%, %LOCALAPPDATA% and %TEMP%
pointed at fresh folders. Only the selection is given, as UI Automation
would read it: a known phrase and a test card number, which the user hides.
Every connection the child opens and every name it looks up is recorded:
the network scan. Then every file under those folders is searched, as
UTF-8 and as UTF-16, for the phrase, the card number and the key: with Save
lookups off; with it on, where only the lookups file may hold the phrase,
the card still hidden; and after the process is killed once the lookup is
done. The child prints only its progress and the places it reached, never
the text.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.translation.conftest import StubServer

PHRASES = ("zebra quartz lighthouse", "斑马石英灯塔")
CARD = "4111 1111 1111 1111"  # the test card number: it looks private, so the user is asked and hides it
HIDDEN = (CARD, CARD.replace(" ", ""))
KEY = "scan-key-7f3a9c41d2e8"  # a known key, searched for afterwards (TR9)
TEXT = f"{PHRASES[0]} {PHRASES[1]} {CARD}"

CHILD = r"""
import json, queue, socket, sys, time
from pathlib import Path

stub_url, mode, save, key, text = sys.argv[1], sys.argv[2], Path(sys.argv[3]), sys.argv[4], sys.argv[5]

reached = set()  # the network scan: every connection opened and every name looked up, from here on
real_connect, real_getaddrinfo = socket.socket.connect, socket.getaddrinfo


def connect(self, address):
    reached.add(f"{address[0]}:{address[1]}")
    return real_connect(self, address)


def getaddrinfo(host, *args, **kwargs):
    reached.add(f"name {host}")
    return real_getaddrinfo(host, *args, **kwargs)


socket.socket.connect, socket.getaddrinfo = connect, getaddrinfo

from realtime_subtitles.app import lookups as flow
from realtime_subtitles.app.translate import usage_file
from realtime_subtitles.infra.log import start_log_file
from realtime_subtitles.infra.paths import data_root
from realtime_subtitles.infra.settings import load_defaults, save_setting
from realtime_subtitles.lookup import selection
from realtime_subtitles.output.lookups_file import LookupsFile
from realtime_subtitles.translation.microsoft import MicrosoftTranslator
from realtime_subtitles.translation.quota import Usage

start_log_file(data_root() / "logs")
settings = load_defaults()
settings["lookups"]["save"] = mode != "off"
settings["save_folder"]["path"] = str(save)
save_setting("lookups", "save", mode != "off")  # a settings file, to be searched too
shown = queue.Queue()
lookups = flow.Lookups(settings, shown.put, Usage(usage_file()),
                       read=lambda: selection.Reading(selection.READ, text, program="notepad.exe"),
                       provider_for=lambda translator: (MicrosoftTranslator(key, endpoint=stub_url), ""),
                       key_of=lambda provider: key, warm_for=10.0, warm_gap=0.2,
                       save_lookup=LookupsFile(save / "default", notify=shown.put).add)


def wait_for(kind):
    deadline = time.monotonic() + 20.0
    while time.monotonic() < deadline:
        try:
            state = shown.get(timeout=0.1)
        except queue.Empty:
            continue
        if getattr(state, "kind", None) == kind:
            return state
    print(f"no {kind}", flush=True)
    sys.exit(1)


lookups.look_up()
asked = wait_for(flow.PRIVATE)
lookups.choose(asked.number, flow.HIDE)  # Hide them and send the rest
wait_for(flow.TRANSLATED)
time.sleep(1.0)  # the lookups file written (saving on), and the connection kept warm a few times
print("translated", flush=True)
print(json.dumps(sorted(reached)), flush=True)
if mode == "crash":
    time.sleep(60)  # killed here, the lookup done
lookups.close()
print("stopped", flush=True)
"""


def holders(folder: Path, needles) -> list[str]:
    """The files under folder that hold any needle, as UTF-8 or UTF-16."""
    found = []
    for path in folder.rglob("*"):
        if path.is_file():
            data = path.read_bytes()
            if any(needle.encode(encoding) in raw for needle in needles for encoding in ("utf-8", "utf-16-le")
                   for raw in (data, data.lower())):
                found.append(path.relative_to(folder).as_posix())
    return sorted(found)


def answer(record):
    """Microsoft's replies: a translation that keeps the marker it was sent; the language list, with its ETag."""
    if record["method"] == "POST":
        sent = record["body"]["inputs"][0]["text"]
        return 200, {}, {"value": [{"translations": [{"text": f"译文：{sent}", "language": "zh-Hans"}]}]}
    return 200, {"ETag": '"languages-1"'}, {"translation": {}}


@pytest.mark.parametrize("mode", ["off", "on", "crash"])
def test_a_lookup_reaches_only_the_translator_and_no_file_but_the_lookups_file(tmp_path, mode):
    roots = {name: tmp_path / name for name in ("appdata", "localappdata", "temp")}
    for folder in roots.values():
        folder.mkdir()
    save = tmp_path / "save"
    save.mkdir()  # a chosen folder that exists; a missing one moves the file to the default (SF3)
    env = {**os.environ, "APPDATA": str(roots["appdata"]), "LOCALAPPDATA": str(roots["localappdata"]),
           "TEMP": str(roots["temp"]), "TMP": str(roots["temp"]), "PYTHONIOENCODING": "utf-8",
           "NO_PROXY": "127.0.0.1"}  # straight to the stub: Windows' proxy setting would carry it otherwise
    env.pop("RTS_DATA_DIR", None)  # logs go to the fresh %LOCALAPPDATA%
    server = StubServer(answer, keep_alive=True)
    child = subprocess.Popen([sys.executable, "-c", CHILD, server.url, mode, str(save), KEY, TEXT],
                             stdout=subprocess.PIPE, text=True, encoding="utf-8", env=env)
    try:
        assert child.stdout.readline().strip() == "translated"  # else the searches below prove nothing
        reached = json.loads(child.stdout.readline())
        if mode != "crash":
            assert child.stdout.readline().strip() == "stopped"
    finally:
        child.kill()
        child.wait()
        server.close()

    stub = server.url.removeprefix("http://")
    assert stub in reached and set(reached) <= {stub, "name 127.0.0.1"}  # the translator's address, and nowhere else
    posts = [record for record in server.records if record["method"] == "POST"]
    warm_ups = [record for record in server.records if record["method"] == "GET"]
    assert len(posts) == 1 and posts[0]["path"] == "/translate"
    sent = json.dumps(posts[0]["body"], ensure_ascii=False)
    assert all(phrase in sent for phrase in PHRASES) and not any(part in sent for part in HIDDEN)
    assert posts[0]["headers"]["Ocp-Apim-Subscription-Key"] == KEY  # the key really was used
    assert warm_ups and all(record["path"] == "/languages" and record["body"] is None
                            and "Ocp-Apim-Subscription-Key" not in record["headers"] for record in warm_ups)

    written = sorted(path.relative_to(tmp_path).as_posix() for folder in roots.values()
                     for path in folder.rglob("*") if path.is_file())
    assert any(name.endswith(".log") for name in written) and "appdata/RealtimeSubtitles/settings.json" in written
    assert "appdata/RealtimeSubtitles/usage.json" in written  # the lookup was counted
    assert {name: holders(folder, PHRASES + HIDDEN + (KEY,)) for name, folder in roots.items()} == \
        {name: [] for name in roots}
    if mode == "off":
        assert list(save.rglob("*")) == []
    else:
        saved = holders(save, PHRASES)
        assert len(saved) == 1 and saved[0].startswith("lookups_")  # the lookups file alone
        assert holders(save, HIDDEN + (KEY,)) == []  # the card stayed hidden there, as [hidden]
