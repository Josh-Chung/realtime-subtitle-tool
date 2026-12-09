"""Code scan: no audio device is ever opened in exclusive mode (B3, CA3).

PyAudioWPatch opens WASAPI in shared mode unless a host-API stream-info
object is passed, and that object is the only way to ask for exclusive mode.
So the scan flags code (never comments or docstrings) that names anything
"exclusive" or passes such an object. A hit needs a human look.
"""

import io
import re
import tokenize
from dataclasses import dataclass
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"

# A name in code, or an API name spelled inside a string (as in getattr).
FLAGGED_NAME = re.compile(r"(?i)exclusive|host_api_specific_stream_info")
FLAGGED_STRING = re.compile(r"(?i)wasapi\w*exclusive|sharemode\w*exclusive|host_api_specific_stream_info")
# Names that say "exclusive" but have nothing to do with devices, each looked
# at by a person: argparse's group of options that cannot be used together.
ALLOWED_NAMES = {"add_mutually_exclusive_group"}


@dataclass(frozen=True)
class Hit:
    path: Path
    line: int
    text: str


def exclusive_mode_uses(folder: Path) -> list[Hit]:
    """Every code token in folder's .py files that could open exclusive mode."""
    hits = []
    for path in sorted(Path(folder).rglob("*.py")):
        source = path.read_text(encoding="utf-8")
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            flagged_name = (
                token.type == tokenize.NAME
                and token.string not in ALLOWED_NAMES
                and FLAGGED_NAME.search(token.string)
            )
            flagged_string = token.type == tokenize.STRING and FLAGGED_STRING.search(token.string)
            if flagged_name or flagged_string:
                hits.append(Hit(path, token.start[0], token.line.strip()))
    return hits


def plant(tmp_path, code):
    (tmp_path / "planted.py").write_text(code, encoding="utf-8")
    return tmp_path


def test_scan_flags_an_exclusive_mode_flag(tmp_path):
    folder = plant(tmp_path, "info = make_info(flags=pa.paWinWasapiExclusive)\n")
    assert [hit.line for hit in exclusive_mode_uses(folder)] == [1]


def test_scan_flags_any_host_api_stream_info(tmp_path):
    folder = plant(tmp_path, "x = 1\nstream = audio.open(rate=48000, input_host_api_specific_stream_info=info)\n")
    assert [hit.line for hit in exclusive_mode_uses(folder)] == [2]


def test_scan_ignores_comments_and_docstrings(tmp_path):
    folder = plant(tmp_path, '"""Never exclusive mode (B3)."""\n# never exclusive mode\nshared = True\n')
    assert exclusive_mode_uses(folder) == []


def test_scan_allows_argparse_option_groups(tmp_path):
    folder = plant(tmp_path, "mode = parser.add_mutually_exclusive_group(required=True)\n")
    assert exclusive_mode_uses(folder) == []


def test_the_app_opens_no_device_in_exclusive_mode():
    assert exclusive_mode_uses(SRC) == []
