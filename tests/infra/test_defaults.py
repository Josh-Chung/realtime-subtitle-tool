"""The Settings Contract's defaults file (config/defaults.toml)."""

import tomllib
from pathlib import Path

DEFAULTS = Path(__file__).resolve().parents[2] / "config" / "defaults.toml"


def test_repeat_cleanup_is_on_by_default():
    # docs/repeated-word-cleanup.md: on by default, for both sources
    with DEFAULTS.open("rb") as file:
        assert tomllib.load(file)["cleanup"]["repeats_and_fillers"] is True


def test_the_app_reads_this_same_file():
    from realtime_subtitles.infra.settings import load_defaults

    with DEFAULTS.open("rb") as file:
        assert load_defaults() == tomllib.load(file)


def test_the_packaged_app_reads_the_copy_inside_its_bundle(tmp_path, monkeypatch):
    from realtime_subtitles.infra.settings import load_defaults

    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "defaults.toml").write_text('[cleanup]\nrepeats_and_fillers = false\n', encoding="utf-8")
    monkeypatch.setattr("sys._MEIPASS", str(tmp_path), raising=False)
    assert load_defaults() == {"cleanup": {"repeats_and_fillers": False}}


def test_the_build_puts_the_file_in_the_bundle():
    spec = (DEFAULTS.parents[1] / "packaging" / "realtime_subtitles.spec").read_text(encoding="utf-8")
    assert '(str(ROOT / "config" / "defaults.toml"), "config")' in spec
