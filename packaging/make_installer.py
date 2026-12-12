"""Build the per-user installer from the one-folder build (packaging-and-release.md PK2).

Run it after the PyInstaller build:

    .venv/Scripts/python.exe packaging/make_installer.py

It reads the version from pyproject.toml, checks the build folder holds both
programs and the third-party notices, finds Inno Setup's compiler (ISCC.exe
on PATH, or in Inno Setup 7's per-user install folder), and writes
build/installer/RealtimeSubtitles-Setup-<version>.exe. Standard library only.
"""

import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "packaging" / "realtime_subtitles.iss"
BUILD = ROOT / "build" / "dist" / "RealtimeSubtitles"
NEEDED = ("RealtimeSubtitles.exe", "RealtimeSubtitles-cli.exe", "THIRD-PARTY-NOTICES.txt")
COMPILER = "ISCC.exe"


def version() -> str:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def missing(build: Path = BUILD) -> list[str]:
    """What the build folder lacks of what the installer must carry."""
    return [name for name in NEEDED if not (build / name).is_file()]


def find_compiler(env=os.environ, which=shutil.which) -> Path | None:
    """Inno Setup's compiler: on PATH first, else where its per-user install puts it."""
    on_path = which(COMPILER)
    if on_path:
        return Path(on_path)
    installed = Path(env.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 7" / COMPILER
    return installed if installed.is_file() else None


def command(compiler: Path, app_version: str) -> list[str]:
    return [str(compiler), f"/DAppVersion={app_version}", str(SCRIPT)]


def installer_path(app_version: str) -> Path:
    return ROOT / "build" / "installer" / f"RealtimeSubtitles-Setup-{app_version}.exe"


def main() -> int:
    if gaps := missing():
        print(f"The build in {BUILD} lacks {', '.join(gaps)}: build it first (packaging/realtime_subtitles.spec)")
        return 1
    compiler = find_compiler()
    if compiler is None:
        print("Inno Setup 7 not found: install it (https://jrsoftware.org/isdl.php), or put ISCC.exe on PATH")
        return 1
    app_version = version()
    result = subprocess.run(command(compiler, app_version))
    if result.returncode != 0:
        print(f"Inno Setup's compiler stopped with exit code {result.returncode}")
        return result.returncode
    print(f"Installer: {installer_path(app_version)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
