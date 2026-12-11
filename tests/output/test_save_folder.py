"""The save folder: where saved files go, and the OneDrive warning (SF1, SF2)."""

import os
import winreg
from datetime import datetime
from pathlib import Path

from realtime_subtitles.output import save_folder

START = datetime(2026, 12, 8, 14, 3, 21)


def test_documents_is_the_users_own_documents_folder_wherever_windows_keeps_it():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders") as key:
        expected = winreg.QueryValueEx(key, "Personal")[0]
    assert save_folder.documents_folder() == Path(expected)


def test_the_default_setting_resolves_inside_documents():
    assert save_folder.resolve(r"{Documents}\Realtime Subtitles") == save_folder.documents_folder() / "Realtime Subtitles"


def test_a_plain_path_setting_is_kept():
    assert save_folder.resolve(r"E:\Recordings") == Path(r"E:\Recordings")


def test_a_folder_inside_onedrive_is_detected_from_its_variables():
    environ = {"OneDrive": r"C:\Users\someone\OneDrive", "OneDriveCommercial": r"C:\Users\someone\OneDrive - Work"}
    assert save_folder.in_onedrive(Path(r"C:\Users\someone\OneDrive\Documents\Realtime Subtitles"), environ)
    assert save_folder.in_onedrive(Path(r"c:\users\SOMEONE\onedrive - work\Notes"), environ)  # Windows ignores case
    assert not save_folder.in_onedrive(Path(r"C:\Users\someone\Documents\Realtime Subtitles"), environ)
    assert not save_folder.in_onedrive(Path(r"C:\Users\someone\OneDriveBackup"), environ)  # a look-alike name is not inside
    assert not save_folder.in_onedrive(Path(r"C:\Users\someone\OneDrive"), {})


def test_this_pcs_default_folder_is_checked_against_its_real_variables():
    folder = save_folder.resolve(r"{Documents}\Realtime Subtitles")
    roots = [Path(os.environ[name]) for name in save_folder.ONEDRIVE_VARIABLES if os.environ.get(name)]
    expected = any(str(folder).lower().startswith(str(root).lower() + os.sep) for root in roots)
    assert save_folder.in_onedrive(folder) == expected


def test_a_session_is_named_by_its_start_minute(tmp_path):
    assert save_folder.session_name(tmp_path, START) == "2026-12-08_14-03"


def test_a_second_session_in_the_same_minute_never_reuses_a_name(tmp_path):
    (tmp_path / "2026-12-08_14-03.srt").write_text("an earlier session", encoding="utf-8")
    assert save_folder.session_name(tmp_path, START) == "2026-12-08_14-03 (2)"
    (tmp_path / "2026-12-08_14-03 (2).mp3").write_bytes(b"")
    assert save_folder.session_name(tmp_path, START) == "2026-12-08_14-03 (3)"
