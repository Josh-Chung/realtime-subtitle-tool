"""Files pinned by size and SHA-256: checked, and fetched into place only when they match (RE5, PK3).

Three users share it: the app's first-run model download (PK3) and two build
steps, the typeface (packaging/fetch_fonts.py) and the license texts
(packaging/notices.py). Standard library only, so the build steps run on a
fresh clone with nothing installed.

A file is downloaded beside its place as "<name>.part", checked for its
pinned size and SHA-256, and only then moved into place; a file that fails
the check is deleted, never kept. With resume on (the model files, up to
593 MB), a download cut off by the network keeps its part, and the next try
asks the server for the rest; a server that ignores the request sends the
whole file again. The size is compared first, since it is free; the SHA-256
then catches a file whose bytes changed but whose length did not.

Certificates are checked the way Windows checks them, through truststore
(which the app bundles for its translators): Python's own check reads only
the root certificates already on the PC, and a fresh Windows fetches a
missing root only when it checks a site itself, so on a clean PC the model
download failed where a browser would not. The build steps run without the
app's packages; there, Python's own check serves.
"""

import hashlib
import ssl
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

PART = ".part"
DOWNLOAD_FAILED = "download failed"  # the words that mark a network failure, as opposed to a wrong file
READ_SECONDS = 60  # per network read, not for the whole file
CHUNK = 1 << 20


@dataclass(frozen=True)
class PinnedFile:
    name: str  # its name in the folder
    url: str
    size: int
    sha256: str


class Cancelled(Exception):
    """The user stopped the download; what arrived is kept for the next try."""


def problem(file: PinnedFile, path: Path) -> str | None:
    """Why the file at path is not the pinned one, or None when it is."""
    if not path.is_file():
        return f"{file.name}: missing"
    if (size := path.stat().st_size) != file.size:
        return f"{file.name}: {size} bytes, expected {file.size}"
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != file.sha256:
            return f"{file.name}: SHA-256 does not match its pin"
    return None


def failing(files: list[PinnedFile], folder: Path) -> list[PinnedFile]:
    """The files missing from folder or not matching their pins."""
    return [file for file in files if problem(file, folder / file.name)]


def problems(files: list[PinnedFile], folder: Path) -> list[str]:
    """Every file missing from folder or not matching its pin; empty when all are right."""
    return [found for file in files if (found := problem(file, folder / file.name))]


def part_bytes(file: PinnedFile, folder: Path) -> int:
    """How much of the file an earlier, cut-off download left; 0 when none."""
    part = folder / (file.name + PART)
    return part.stat().st_size if part.is_file() else 0


def _windows_check() -> ssl.SSLContext | None:
    """Windows' own certificate check, or None (Python's own) where truststore is not installed."""
    try:
        import truststore
    except ImportError:
        return None
    return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


def open_url(url: str, offset: int = 0):
    """The server's answer from offset on, and where it really starts: 0 when it ignored the range."""
    headers = {"Range": f"bytes={offset}-"} if offset else {}
    response = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=READ_SECONDS,
                                      context=_windows_check())
    return response, (offset if offset and response.status == 206 else 0)


def fetch(files: list[PinnedFile], folder: Path, opener=open_url, *, resume: bool = False, chunk: int = CHUNK,
          progress: Callable[[int, int], None] | None = None, cancelled: Callable[[], bool] | None = None) -> list[str]:
    """Download each file not yet right in folder; return the problems left.

    progress(done, total) counts bytes over every file still to fetch.
    cancelled() is asked between reads; when it says yes, Cancelled is raised.
    """
    folder.mkdir(parents=True, exist_ok=True)
    todo = failing(files, folder)
    total = sum(file.size for file in todo)
    done = sum(min(part_bytes(file, folder), file.size) for file in todo) if resume else 0
    tell = progress or (lambda done, total: None)
    tell(done, total)
    left = []
    for file in todo:
        part = folder / (file.name + PART)
        had = part_bytes(file, folder) if resume else 0
        try:
            if had < file.size:
                done = _download(file, part, opener, had, done, total, chunk, tell, cancelled)
            wrong = problem(file, part)
        except OSError as error:
            wrong = f"{file.name}: {DOWNLOAD_FAILED} ({error})"
            if resume:
                left.append(wrong)
                continue
        if wrong is None:
            part.replace(folder / file.name)
        else:
            part.unlink(missing_ok=True)
            left.append(wrong)
    return left


def _download(file, part, opener, had, done, total, chunk, tell, cancelled) -> int:
    """Write the file's bytes into part, from had on; returns the bytes done over all files."""
    response, start = opener(file.url, had)
    done -= had - start  # a server that ignored the range sends everything again
    with response, part.open("ab" if start else "wb") as out:
        while True:
            if cancelled and cancelled():
                raise Cancelled
            data = response.read(chunk)
            if not data:
                return done
            out.write(data)
            done += len(data)
            tell(done, total)
