"""The per-user installer (packaging-and-release.md PK2, M6).

The script is read, never run here: compiling it is the build step, and
installing it is the clean-sandbox gate's job (PK5). These checks hold the
rules PK2 names to the script's own lines.
"""

import re
import tomllib
from pathlib import Path

import make_installer

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = (ROOT / "packaging" / "realtime_subtitles.iss").read_text(encoding="utf-8")


def setup(directive: str) -> str:
    return re.search(rf"^{directive}=(.*)$", SCRIPT, re.MULTILINE).group(1).strip()


def test_the_version_is_the_project_s_own():
    assert make_installer.version() == tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def test_it_installs_for_this_user_only_and_asks_for_no_admin_rights():
    assert setup("PrivilegesRequired") == "lowest"
    assert setup("DefaultDirName").startswith("{autopf}\\")  # the user's own Programs folder in a per-user install


def test_setup_speaks_the_language_windows_shows_in_english_simplified_or_traditional_chinese():
    """As the app's Follow Windows: Windows' UI language if it is one of the three, else English (issue #5)."""
    languages = re.findall(r'^Name: "(\w+)"; MessagesFile: "compiler:([^"]+)"$', SCRIPT, re.MULTILINE)
    assert languages == [("en", "Default.isl"), ("zh_Hans", "Languages\\ChineseSimplified.isl"),
                         ("zh_Hant", "Languages\\ChineseTraditional.isl")]  # English first: no match falls back to it
    assert setup("LanguageDetectionMethod") == "uilanguage" and setup("ShowLanguageDialog") == "no"
    compiler = make_installer.find_compiler()
    if compiler is not None:  # each file ships with Inno Setup itself
        assert [name for _, name in languages if not (compiler.parent / name).is_file()] == []


def test_the_start_menu_entry_opens_the_app_with_no_console_window():
    entries = re.findall(r'^Name: "\{autoprograms\}\\([^"]+)"; Filename: "\{app\}\\([^"]+)"', SCRIPT, re.MULTILINE)
    assert entries == [("Realtime Subtitles", "RealtimeSubtitles.exe")]


def test_the_whole_build_folder_is_installed():
    assert re.search(r'^Source: "\.\.\\build\\dist\\RealtimeSubtitles\\\*"; DestDir: "\{app\}"; Flags: .*recursesubdirs',
                     SCRIPT, re.MULTILINE)


def test_uninstalling_deletes_the_models_and_the_test_slice_and_nothing_else_of_the_user_s():
    code = SCRIPT.split("[Code]", 1)[1]
    assert re.findall(r"DelTree\(([^;]+)\);", code) == ["AddBackslash(DataRoot) + 'models', True, True, True",
                                                       "AddBackslash(DataRoot) + 'test-sets\\ascend-slice', True, True, True"]
    assert re.findall(r"RemoveDir\(([^;]+)\);", code) == ["AddBackslash(DataRoot) + 'test-sets'"]  # only when empty
    # the data folder found as infra/paths.py finds it: RTS_DATA_DIR, or the user's local app data
    assert "Trim(GetEnv('RTS_DATA_DIR'))" in code and "ExpandConstant('{localappdata}\\RealtimeSubtitles')" in code
    assert "[UninstallDelete]" not in SCRIPT and "[InstallDelete]" not in SCRIPT
    assert not re.search(r"\{(userappdata|appdata|userdocs|mydocs)\}", SCRIPT)  # settings and the save folder stay


def test_a_build_folder_missing_a_program_or_the_notices_is_named(tmp_path):
    (tmp_path / "RealtimeSubtitles.exe").write_bytes(b"MZ")
    assert make_installer.missing(tmp_path) == ["RealtimeSubtitles-cli.exe", "THIRD-PARTY-NOTICES.txt"]


def test_the_compiler_is_found_on_path_first_then_in_the_per_user_install(tmp_path):
    installed = tmp_path / "Programs" / "Inno Setup 7" / "ISCC.exe"
    installed.parent.mkdir(parents=True)
    installed.write_bytes(b"MZ")
    env = {"LOCALAPPDATA": str(tmp_path)}
    assert make_installer.find_compiler(env, which=lambda name: "C:\\Tools\\ISCC.exe") == Path("C:\\Tools\\ISCC.exe")
    assert make_installer.find_compiler(env, which=lambda name: None) == installed
    assert make_installer.find_compiler({"LOCALAPPDATA": str(tmp_path / "none")}, which=lambda name: None) is None


def test_the_compiler_is_given_the_version_and_the_script():
    command = make_installer.command(Path("ISCC.exe"), "1.2.3")
    assert command == ["ISCC.exe", "/DAppVersion=1.2.3", str(ROOT / "packaging" / "realtime_subtitles.iss")]
    assert make_installer.installer_path("1.2.3") == ROOT / "build" / "installer" / "RealtimeSubtitles-Setup-1.2.3.exe"
    assert setup("OutputBaseFilename") == "RealtimeSubtitles-Setup-{#AppVersion}" and setup("OutputDir") == "..\\build\\installer"
