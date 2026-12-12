"""Fetch the bundled typeface into ui/fonts/, checked against its pins.

The font files are shipped inside the app but never committed (M5 decision,
2026-12-10). Run this once on a new clone, before building or before the
window tests:

    .venv/Scripts/python.exe packaging/fetch_fonts.py

Each file is downloaded beside its final place, checked for its pinned size
and SHA-256, and only then moved into place; a file that fails the check is
deleted, never kept. A file already in place with the right bytes is not
downloaded again. The build spec refuses to run while any file is missing or
wrong. The checker is the one the app's model download and the license texts
share (src/realtime_subtitles/infra/pinned.py): standard library only, so a
fresh clone needs nothing installed.
"""

import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from realtime_subtitles.infra.pinned import PinnedFile, fetch, problems  # noqa: E402,F401  (fetch, problems: used by callers)

PINS = ROOT / "src" / "realtime_subtitles" / "ui" / "fonts.toml"
FOLDER = ROOT / "src" / "realtime_subtitles" / "ui" / "fonts"
RAW = "https://raw.githubusercontent.com/notofonts/noto-cjk/{commit}/{path}"


def load_pins(path: Path = PINS) -> list[PinnedFile]:
    """The pinned files, each with its download address at the pinned commit."""
    pins = tomllib.loads(path.read_text(encoding="utf-8"))
    return [
        PinnedFile(file["name"], RAW.format(commit=pins["commit"], path=file["remote_path"]), file["size"], file["sha256"])
        for file in pins["files"]
    ]


def main() -> int:
    files = load_pins()
    left = fetch(files, FOLDER)
    for problem in left:
        print(problem)
    if not left:
        print(f"{len(files)} files in place and checked: {FOLDER}")
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main())
