# PyInstaller one-folder build of Realtime Subtitles (packaging-and-release.md PK1).
#
# Build from the repository root, with the locked requirements installed:
#   .venv/Scripts/pyinstaller --noconfirm --distpath build/dist --workpath build/work packaging/realtime_subtitles.spec
#
# One folder, never one file: a one-file exe unpacks itself on every start,
# which is slow and often flagged by antivirus tools. UPX stays off for the
# same reason. Model files are never bundled (RE5); only the model list is.

from pathlib import Path

from PyInstaller.utils.hooks import collect_dynamic_libs

ROOT = Path(SPECPATH).parent

a = Analysis(
    [str(ROOT / "packaging" / "launch.py")],
    pathex=[str(ROOT / "src")],
    # sherpa-onnx has no PyInstaller hook: its native module and onnxruntime
    # live together in sherpa_onnx/lib, and are kept together here.
    binaries=collect_dynamic_libs("sherpa_onnx"),
    datas=[
        (str(ROOT / "src" / "realtime_subtitles" / "recognition" / "models.toml"), "realtime_subtitles/recognition"),
        # The Settings Contract's defaults (infra/settings.py)
        (str(ROOT / "config" / "defaults.toml"), "config"),
        # The public-domain test WAV for the clean-sandbox test (PK5).
        (str(ROOT / "tests" / "fixtures" / "zh_en_librivox.wav"), "test_audio"),
    ],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="RealtimeSubtitles",
    console=True,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="RealtimeSubtitles", upx=False)
