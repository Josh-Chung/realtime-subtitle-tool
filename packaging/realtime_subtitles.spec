# PyInstaller one-folder build of Realtime Subtitles (packaging-and-release.md PK1).
#
# Build from the repository root, with the locked requirements installed:
#   .venv/Scripts/pyinstaller --noconfirm --distpath build/dist --workpath build/work packaging/realtime_subtitles.spec
#
# One folder, never one file: a one-file exe unpacks itself on every start,
# which is slow and often flagged by antivirus tools. UPX stays off for the
# same reason. Model files are never bundled (RE5); only the model list is.
# The typeface is bundled, but fetched first (packaging/fetch_fonts.py): the
# build stops while any font file is missing or does not match its pin. The
# third-party notices (packaging/notices.py, PK4) are made before the build
# and stop it while any gap is left; they land beside the two programs.

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_dynamic_libs

ROOT = Path(SPECPATH).parent
UI = ROOT / "src" / "realtime_subtitles" / "ui"

sys.path.insert(0, SPECPATH)
import fetch_fonts  # noqa: E402
import notices  # noqa: E402

if font_problems := fetch_fonts.problems(fetch_fonts.load_pins(), fetch_fonts.FOLDER):
    raise SystemExit("Fonts not ready (run packaging/fetch_fonts.py): " + "; ".join(font_problems))
if license_problems := fetch_fonts.problems(notices.load_pins(), notices.FOLDER):
    raise SystemExit("License texts not ready (run packaging/notices.py): " + "; ".join(license_problems))
try:
    notice_text = notices.notices_text()
except notices.NoticesProblem as problem:
    raise SystemExit(f"Third-party notices incomplete: {problem}")

a = Analysis(
    [str(ROOT / "packaging" / "launch.py")],
    pathex=[str(ROOT / "src")],
    # sherpa-onnx has no PyInstaller hook: its native module and onnxruntime
    # live together in sherpa_onnx/lib, and are kept together here.
    binaries=collect_dynamic_libs("sherpa_onnx"),
    datas=[
        (str(ROOT / "src" / "realtime_subtitles" / "recognition" / "models.toml"), "realtime_subtitles/recognition"),
        # The test slice's pins, for Test my PC (RE6); the slice itself is downloaded
        (str(ROOT / "src" / "realtime_subtitles" / "pctest" / "test_slice.toml"), "realtime_subtitles/pctest"),
        # The subtitle typeface, its license and its pins (M5)
        (str(UI / "fonts.toml"), "realtime_subtitles/ui"),
        (str(UI / "fonts"), "realtime_subtitles/ui/fonts"),
        # The four themes, the layout roles and the settings window's colors (T3)
        (str(UI / "themes"), "realtime_subtitles/ui/themes"),
        # The interface's words in each Chinese script (infra/wording.py, issue #5); Qt's own Chinese catalogs
        # come with PySide6's hook, which takes every qtbase_*.qm
        (str(ROOT / "src" / "realtime_subtitles" / "wording"), "realtime_subtitles/wording"),
        # The Settings Contract's defaults (infra/settings.py)
        (str(ROOT / "config" / "defaults.toml"), "config"),
        # The public-domain test WAV for the clean-sandbox test (PK5).
        (str(ROOT / "tests" / "fixtures" / "zh_en_librivox.wav"), "test_audio"),
    ],
)
pyz = PYZ(a.pure)
# Two programs share the folder's files: the app people open, with no console
# window, and a console one for the command-line checks (--decode-wav and the
# rest), which the clean-sandbox gate runs (M6; a blind second opinion agreed).
app = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="RealtimeSubtitles",
    console=False,
    upx=False,
)
cli = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="RealtimeSubtitles-cli",
    console=True,
    upx=False,
)
# Qt's software OpenGL renderer (Mesa llvmpipe, 20 MB) stays out: the app
# draws with Qt's painter only and never loads it (Josh, 2026-12-12).
LEFT_OUT = {"opengl32sw.dll"}
binaries = [binary for binary in a.binaries if Path(binary[0]).name.lower() not in LEFT_OUT]
coll = COLLECT(app, cli, binaries, a.datas, name="RealtimeSubtitles", upx=False)
(Path(DISTPATH) / "RealtimeSubtitles" / notices.NAME).write_bytes(notice_text.encode("utf-8"))
