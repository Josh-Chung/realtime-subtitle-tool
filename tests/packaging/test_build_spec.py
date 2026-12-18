"""The one-folder build's programs (packaging-and-release.md PK1, PK5; M6).

The app people open has no console window; a second, console program in the
same folder serves the command-line checks, and the clean-sandbox gate runs
that one. The spec is read as Python, never run: running it builds the app.
"""

import ast
from pathlib import Path

import sandbox_gate

SPEC = Path(__file__).resolve().parents[2] / "packaging" / "realtime_subtitles.spec"


def calls(name: str) -> list[ast.Call]:
    tree = ast.parse(SPEC.read_text(encoding="utf-8"))
    return [node for node in ast.walk(tree) if isinstance(node, ast.Call) and getattr(node.func, "id", "") == name]


def keywords(call: ast.Call) -> dict:
    return {keyword.arg: ast.literal_eval(keyword.value) for keyword in call.keywords if keyword.arg in ("name", "console")}


def test_the_build_makes_a_windowed_app_and_a_console_program_for_the_command_line():
    programs = {keywords(call)["name"]: keywords(call)["console"] for call in calls("EXE")}
    assert programs == {"RealtimeSubtitles": False, "RealtimeSubtitles-cli": True}


def test_both_programs_land_in_one_folder_and_share_its_files():
    tree = ast.parse(SPEC.read_text(encoding="utf-8"))
    made = {target.id for node in ast.walk(tree) if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
            and getattr(node.value.func, "id", "") == "EXE" for target in node.targets}
    (collect,) = calls("COLLECT")
    assert made and made <= {arg.id for arg in collect.args if isinstance(arg, ast.Name)}


def test_the_sandbox_gate_runs_the_console_program_so_it_can_read_the_output_and_the_exit_code():
    console = [keywords(call)["name"] for call in calls("EXE") if keywords(call)["console"]]
    assert sandbox_gate.GATE_EXE == f"{console[0]}.exe"


def assigned(name: str):
    tree = ast.parse(SPEC.read_text(encoding="utf-8"))
    (value,) = [node.value for node in ast.walk(tree) if isinstance(node, ast.Assign)
                and any(getattr(target, "id", "") == name for target in node.targets)]
    return value


def test_the_software_opengl_renderer_is_left_out_because_the_app_never_draws_with_opengl():
    # Josh, 2026-12-12: opengl32sw.dll (Mesa llvmpipe, 20 MB) is Qt's fallback for OpenGL drawing
    assert "opengl32sw.dll" in ast.literal_eval(assigned("LEFT_OUT"))
    (collect,) = calls("COLLECT")
    assert "a.binaries" not in [ast.unparse(arg) for arg in collect.args]


def test_the_build_carries_the_interface_s_words_and_qt_s_own_chinese_catalogs():
    """Issue #5: the catalogs go in as data; Qt's hook already takes every qtbase_*.qm (33, the v0.1.0 build too)."""
    from PySide6.QtCore import QLibraryInfo

    (analysis,) = calls("Analysis")
    datas = next(keyword.value for keyword in analysis.keywords if keyword.arg == "datas")
    entries = [ast.unparse(entry) for entry in datas.elts]
    assert [entry for entry in entries if "'wording'" in entry and "'realtime_subtitles/wording'" in entry]
    qt = Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath))  # where the app loads them from
    assert (qt / "qtbase_zh_CN.qm").is_file() and (qt / "qtbase_zh_TW.qm").is_file()


def test_the_build_makes_the_notices_first_and_writes_them_beside_the_two_programs():
    source = SPEC.read_text(encoding="utf-8")
    made, analysed, written = (source.find(text) for text in
                               ("notices.notices_text()", "a = Analysis(", "write_bytes(notice_text.encode"))
    assert -1 < made < analysed < written  # a gap stops the build before the slow part
    assert "Path(DISTPATH) / \"RealtimeSubtitles\" / notices.NAME" in source
