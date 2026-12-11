"""Each user's own settings, layered over the Settings Contract's defaults (DI2, SF1, PHASE 1 contract)."""

import json

from realtime_subtitles.infra.settings import load_defaults, load_settings, save_setting


def test_without_a_settings_file_every_value_is_its_default(tmp_path):
    assert load_settings(tmp_path / "settings.json") == load_defaults()


def test_a_saved_value_comes_back_and_every_other_value_keeps_its_default(tmp_path):
    path = tmp_path / "RealtimeSubtitles" / "settings.json"  # the folder is made on the first save
    save_setting("window", "theme", "outline_only", path)
    save_setting("transcript", "srt", True, path)
    settings = load_settings(path)
    assert settings["window"]["theme"] == "outline_only" and settings["transcript"]["srt"] is True
    assert settings["window"]["line_pairs"] == load_defaults()["window"]["line_pairs"]
    assert settings["transcript"]["enabled"] is False


def test_the_file_holds_only_what_the_user_changed(tmp_path):
    path = tmp_path / "settings.json"
    save_setting("window", "font_size", 28, path)
    assert json.loads(path.read_text(encoding="utf-8")) == {"window": {"font_size": 28}}


def test_a_section_the_defaults_do_not_have_is_kept(tmp_path):
    path = tmp_path / "settings.json"
    save_setting("window_positions", "1920x1080@0,0*1.25", [100, 800, 1200, 180], path)
    assert load_settings(path)["window_positions"] == {"1920x1080@0,0*1.25": [100, 800, 1200, 180]}


def test_saving_writes_utf8_without_bom_and_leaves_no_temporary_file(tmp_path):
    path = tmp_path / "settings.json"
    save_setting("save_folder", "path", r"E:\字幕", path)
    assert not path.read_bytes().startswith(b"\xef\xbb\xbf") and path.read_text(encoding="utf-8").count("字幕") == 1
    assert [item.name for item in tmp_path.iterdir()] == ["settings.json"]


def test_a_damaged_settings_file_falls_back_to_the_defaults_without_a_crash(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{ not json", encoding="utf-8")
    assert load_settings(path) == load_defaults()
    save_setting("window", "locked", True, path)  # the next change writes a sound file again
    assert load_settings(path)["window"]["locked"] is True


def test_a_value_of_the_wrong_shape_in_the_file_is_ignored(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"window": "not a table", "transcript": {"enabled": True}}), encoding="utf-8")
    settings = load_settings(path)
    assert settings["window"] == load_defaults()["window"] and settings["transcript"]["enabled"] is True


def test_the_default_place_is_the_users_own_settings_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    save_setting("window", "locked", True)
    assert (tmp_path / "RealtimeSubtitles" / "settings.json").is_file()
    assert load_settings()["window"]["locked"] is True
