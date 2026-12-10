"""One data folder for models, PC-test files and test sets (RE5)."""

from realtime_subtitles.infra import paths


def test_the_data_folder_defaults_to_the_users_own_app_data(monkeypatch, tmp_path):
    monkeypatch.delenv("RTS_DATA_DIR", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert paths.data_root() == tmp_path / "RealtimeSubtitles"


def test_rts_data_dir_moves_all_data_to_another_drive(monkeypatch, tmp_path):
    monkeypatch.setenv("RTS_DATA_DIR", str(tmp_path / "big-drive"))
    assert paths.data_root() == tmp_path / "big-drive"


def test_each_users_settings_and_usage_live_in_their_roaming_app_data(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("RTS_DATA_DIR", str(tmp_path / "big-drive"))  # moves the large data only
    assert paths.settings_root() == tmp_path / "RealtimeSubtitles"
