"""Fetch the bundled typeface into ui/fonts/, checked against its pins.

The font files are shipped inside the app but never committed (M5 decision,
2026-12-10). Run this once on a new clone, before building or before the
window tests:

    .venv/Scripts/python.exe packaging/fetch_fonts.py

Each file is downloaded beside its final place, checked for its pinned size
and SHA-256, and only then moved into place; a file that fails the check is
deleted, never kept. A file already in place with the right bytes is not
downloaded again. The build spec refuses to run while any file is missing or
wrong. Standard library only, so a fresh clone needs nothing installed.

(The model files' check in recognition/models.py is the same pattern, a
second use; the first-run download (PK3) will be the third, and the moment to
share one checker.)
"""

import hashlib
import sys
import tomllib
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PINS = ROOT / "src" / "realtime_subtitles" / "ui" / "fonts.toml"
FOLDER = ROOT / "src" / "realtime_subtitles" / "ui" / "fonts"
DOWNLOAD_SECONDS = 60  # per network read, not for the whole file
RAW = "https://raw.githubusercontent.com/notofonts/noto-cjk/{commit}/{path}"


@dataclass(frozen=True)
class PinnedFile:
    name: str
    url: str
    size: int
    sha256: str


def load_pins(path: Path = PINS) -> list[PinnedFile]:
    """The pinned files, each with its download address at the pinned commit."""
    pins = tomllib.loads(path.read_text(encoding="utf-8"))
    return [
        PinnedFile(file["name"], RAW.format(commit=pins["commit"], path=file["remote_path"]), file["size"], file["sha256"])
        for file in pins["files"]
    ]


def _problem(file: PinnedFile, path: Path) -> str | None:
    if not path.is_file():
        return f"{file.name}: missing"
    if (size := path.stat().st_size) != file.size:
        return f"{file.name}: {size} bytes, expected {file.size}"
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != file.sha256:
            return f"{file.name}: SHA-256 does not match its pin"
    return None


def problems(files: list[PinnedFile], folder: Path) -> list[str]:
    """Every file missing from folder or not matching its pin; empty when all are right."""
    return [problem for file in files if (problem := _problem(file, folder / file.name))]


def _download(url: str, destination: Path) -> None:
    with urllib.request.urlopen(url, timeout=DOWNLOAD_SECONDS) as response, destination.open("wb") as out:
        while chunk := response.read(1 << 20):
            out.write(chunk)


def fetch(files: list[PinnedFile], folder: Path, download=_download) -> list[str]:
    """Download each file not yet right in folder; return the problems left."""
    folder.mkdir(parents=True, exist_ok=True)
    left = []
    for file in files:
        target = folder / file.name
        if _problem(file, target) is None:
            continue
        part = folder / (file.name + ".part")
        try:
            download(file.url, part)
            problem = _problem(file, part)
        except OSError as error:
            problem = f"{file.name}: download failed ({error})"
        if problem is None:
            part.replace(target)
        else:
            part.unlink(missing_ok=True)
            left.append(problem)
    return left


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
