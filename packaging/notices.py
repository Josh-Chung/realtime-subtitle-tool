"""The third-party notices shipped with the app (packaging-and-release.md PK4).

Run directly, it fetches the license texts no installed package carries into
packaging/licenses/, each checked against its pin in packaging/licenses.toml
with the typeface's checker (git ignores the folder: some texts hold their
authors' email addresses, MEMORY rule 6):

    .venv/Scripts/python.exe packaging/notices.py

The build spec calls notices_text() and ships the result as
THIRD-PARTY-NOTICES.txt. It lists every package in the lock file with the
license the record (docs/third-party-licenses.md, entry file B5) names and the
license texts its installed copy carries; the components that are not pip
packages; the third-party code inside Qt, from Qt's own attribution files; and
every model the app may download. A package missing from the record, at
another version, or with no license text stops it: the notices are never
shipped short.
"""

import json
import posixpath
import re
import sys
import tomllib
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_fonts  # noqa: E402  (the pinned-file checker the typeface uses)

ROOT = Path(__file__).resolve().parent.parent
PINS = ROOT / "packaging" / "licenses.toml"
FOLDER = ROOT / "packaging" / "licenses"
LOCK = ROOT / "requirements.txt"
RECORD = ROOT / "docs" / "third-party-licenses.md"
MODELS = ROOT / "src" / "realtime_subtitles" / "recognition" / "models.toml"
TEST_SLICE = ROOT / "src" / "realtime_subtitles" / "pctest" / "test_slice.toml"
FONT_LICENSE = ROOT / "src" / "realtime_subtitles" / "ui" / "fonts" / "LICENSE-NotoSansSC.txt"
NAME = "THIRD-PARTY-NOTICES.txt"

# Packages whose installed copy does not carry the right text by itself.
# LGPL-3.0 is written as additions to the GPL-3.0, so the two travel together.
LGPL = ["lgpl-3.0.txt", "gpl-3.0.txt"]
TEXTS_INSTEAD = {"pyside6-essentials": LGPL, "shiboken6": LGPL}  # their wheels hold only Qt's commercial license
TEXTS_ADDED = {"lameenc": ["gpl-3.0.txt"]}  # its own file is the LGPL-3.0
SAME_TEXTS_AS = {"sherpa-onnx-core": "sherpa-onnx"}  # the same project's native part; its wheel has no license file
LICENSE_FILE = re.compile(r"(LICEN[CS]E|COPYING|NOTICE)", re.IGNORECASE)
RESEARCH_NOTE = re.compile(r"\s*\([^()]*\d{4}-\d{2}-\d{2}[^()]*\)")  # the record's "(PyPI, read 2026-12-10)"
RULE, THIN = "=" * 78, "-" * 78


class NoticesProblem(ValueError):
    """The notices would be incomplete; the message names every gap."""


@dataclass(frozen=True)
class Entry:
    name: str
    version: str
    license: str
    source: str
    texts: list[tuple[str, str]]  # (label, text)
    inside: str = ""


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def load_pins(path: Path = PINS) -> list[fetch_fonts.PinnedFile]:
    pins = tomllib.loads(path.read_text(encoding="utf-8"))
    return [fetch_fonts.PinnedFile(f["name"], f["url"], f["size"], f["sha256"]) for f in pins["files"]]


def locked(lock_text: str) -> list[tuple[str, str]]:
    """(name, version) for every package the lock file pins."""
    return re.findall(r"^([A-Za-z0-9_.\-]+)==([^\s\\;]+)", lock_text, re.MULTILINE)


def recorded(record_text: str) -> dict[str, tuple[str, str]]:
    """The record's shipped packages: normalized name -> (version, license)."""
    section = record_text.split("## Shipped with the app", 1)[1].split("\n## ", 1)[0]
    rows = {}
    for line in section.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) >= 3 and cells[0] != "Package" and not set(cells[0]) <= {"-"}:
            rows[norm(cells[0])] = (cells[1], RESEARCH_NOTE.sub("", cells[2]))
    return rows


def installed_texts(name: str, version: str) -> list[tuple[str, str]]:
    """The license files an installed package carries; it must be the locked version."""
    dist = metadata.distribution(name)
    if dist.version != version:
        raise NoticesProblem(f"{name}: {dist.version} is installed, the lock file pins {version}")
    files = [f for f in dist.files or [] if ".dist-info" in str(f) and LICENSE_FILE.search(f.name)]
    return [(str(f).split(".dist-info/", 1)[1], Path(dist.locate_file(f)).read_text(encoding="utf-8", errors="replace"))
            for f in sorted(files, key=str)]


def _pinned(name: str, folder: Path) -> tuple[str, str]:
    if not (folder / name).is_file():
        raise NoticesProblem(f"{name} is missing from {folder} (run packaging/notices.py)")
    return name, (folder / name).read_text(encoding="utf-8", errors="replace")


def _special(text: str) -> list[tuple[str, str]]:
    if text == "@python":
        return [("Python's LICENSE.txt", (Path(sys.base_prefix) / "LICENSE.txt").read_text(encoding="utf-8"))]
    if text == "@pyinstaller":
        return [(f"PyInstaller's {label}", body) for label, body in installed_texts("pyinstaller", metadata.version("pyinstaller"))]
    if text == "@font":
        return [(FONT_LICENSE.name, FONT_LICENSE.read_text(encoding="utf-8"))]
    raise NoticesProblem(f"unknown text source {text}")


def package_entries(lock_text: str, record_text: str, folder: Path, texts_of=installed_texts) -> list[Entry]:
    """One entry per locked package, or a NoticesProblem naming every gap."""
    record, entries, gaps = recorded(record_text), [], []
    for name, version in locked(lock_text):
        key = norm(name)
        if key not in record:
            gaps.append(f"{name}: not in {RECORD.name} -- record its license first (B5)")
            continue
        if record[key][0] != version:
            gaps.append(f"{name}: the record says {record[key][0]}, the lock file pins {version}")
            continue
        try:
            if key in TEXTS_INSTEAD:
                texts = [_pinned(file, folder) for file in TEXTS_INSTEAD[key]]
            elif key in SAME_TEXTS_AS:
                other = SAME_TEXTS_AS[key]
                texts = [(f"{other}'s {label}", body) for label, body in texts_of(other, dict(locked(lock_text))[other])]
            else:
                texts = texts_of(name, version) + [_pinned(file, folder) for file in TEXTS_ADDED.get(key, [])]
        except NoticesProblem as problem:
            gaps.append(str(problem))
            continue
        if not texts:
            gaps.append(f"{name}: its installed copy carries no license text")
            continue
        entries.append(Entry(name, version, record[key][1], f"https://pypi.org/project/{name}/{version}/", texts))
    if gaps:
        raise NoticesProblem("; ".join(gaps))
    return entries


def component_entries(pins_path: Path, folder: Path) -> list[Entry]:
    entries = []
    for part in tomllib.loads(pins_path.read_text(encoding="utf-8"))["components"]:
        texts = [item for text in part["texts"]
                 for item in (_special(text) if text.startswith("@") else [_pinned(text, folder)])]
        version = {"@python": sys.version.split()[0]}.get(part["version"], part["version"])
        if version == "@pyinstaller":
            version = metadata.version("pyinstaller")
        entries.append(Entry(part["name"], version, part["license"], part["source"], texts, part["inside"]))
    return entries


def _qt_name(url: str) -> tuple[str, str]:
    """A pinned Qt file's repository and path, from its address."""
    repo, path = re.fullmatch(r"https://raw\.githubusercontent\.com/qt/([^/]+)/v[\d.]+/(.+)", url).groups()
    return repo, path


def local_name(repo: str, path: str) -> str:
    """Where a Qt license file is kept: its repository and path, flattened."""
    return f"qt-license-{repo}-" + path.replace("src/3rdparty/", "").replace("src/", "").replace("/", "-")


def qt_entries(pins_path: Path, folder: Path) -> list[Entry]:
    """Every third-party part inside the Qt the build ships, from Qt's attribution files."""
    pins = tomllib.loads(pins_path.read_text(encoding="utf-8"))
    entries = []
    for pin in pins["files"]:
        if not pin["name"].startswith("qt-attribution-"):
            continue
        repo, path = _qt_name(pin["url"])
        data = json.loads((folder / pin["name"]).read_text(encoding="utf-8"), strict=False)  # Qt's files hold raw tabs
        for part in data if isinstance(data, list) else [data]:
            files = [part["LicenseFile"]] if "LicenseFile" in part else part.get("LicenseFiles", [])
            if not files:
                ids = [i for i in re.findall(r"[A-Za-z0-9.+-]+", part["LicenseId"]) if i not in ("OR", "AND", "WITH")]
                files = [f"/LICENSES/{i}.txt" for i in ids]
            texts = []
            for file in files:
                full = file[1:] if file.startswith("/") else posixpath.normpath(posixpath.join(posixpath.dirname(path), file))
                texts.append(_pinned(local_name(repo, full), folder))
            copyright = part.get("Copyright", "")
            copyright = "\n".join(copyright) if isinstance(copyright, list) else copyright
            if copyright:
                texts.insert(0, ("Copyright", copyright))
            entries.append(Entry(part["Name"], part.get("Version", ""), f"{part['License']} ({part['LicenseId']})",
                                 part.get("Homepage", "") or part.get("DownloadLocation", ""), texts,
                                 f"Qt {pins['qt_version']}, {part.get('QtUsage', '').strip()}"))
    return entries


def model_entries(models_path: Path) -> list[Entry]:
    models = tomllib.loads(models_path.read_text(encoding="utf-8"))["models"]
    return [Entry(model["name"], "", model["license"], f"{model['source']} ({model['revision']})", [],
                  "downloaded on first use into your models folder; never part of the app")
            for model in models.values()]


def test_data_entries(test_slice_path: Path) -> list[Entry]:
    test_slice = tomllib.loads(test_slice_path.read_text(encoding="utf-8"))
    return [Entry(test_slice["name"], "", test_slice["license"], test_slice["source"], [],
                  "downloaded by Test my PC into your data folder, with its CREDIT.md; never part of the app")]


def _render(entry: Entry) -> str:
    lines = [RULE, f"{entry.name} {entry.version}".rstrip(), f"License: {entry.license}", f"Source: {entry.source}"]
    if entry.inside:
        lines.append(f"Where: {entry.inside}")
    for label, text in entry.texts:
        lines += [THIN, f"[{label}]", text.strip()]
    return "\n".join(lines)


def notices_text(lock: Path = LOCK, record: Path = RECORD, models: Path = MODELS, pins: Path = PINS,
                 folder: Path = FOLDER, texts_of=installed_texts, test_slice: Path = TEST_SLICE) -> str:
    """The whole notices file, or a NoticesProblem naming every gap."""
    parts = [
        ("1. Python packages (the lock file, requirements.txt)",
         package_entries(lock.read_text(encoding="utf-8"), record.read_text(encoding="utf-8"), folder, texts_of)),
        ("2. Other components inside the app", component_entries(pins, folder)),
        ("3. Third-party code inside Qt", qt_entries(pins, folder)),
        ("4. Models the app downloads (not bundled)", model_entries(models)),
        ("5. Test data the app downloads (not bundled)", test_data_entries(test_slice)),
    ]
    head = [
        "Realtime Subtitles -- third-party notices",
        "",
        "Realtime Subtitles (MIT License) includes, or downloads on first use, the",
        "software and data below. Each entry gives its name, version, license and",
        "source, then its license texts as their authors published them.",
        "",
        *[title for title, _ in parts],
    ]
    body = [f"\n\n{RULE}\n{title}\n" + "\n\n".join(_render(entry) for entry in entries) for title, entries in parts]
    return "\n".join(head) + "".join(body) + "\n"


def main() -> int:
    files = load_pins()
    left = fetch_fonts.fetch(files, FOLDER)
    for problem in left:
        print(problem)
    if not left:
        print(f"{len(files)} license texts in place and checked: {FOLDER}")
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main())
