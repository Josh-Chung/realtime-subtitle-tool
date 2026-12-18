"""The interface's words in the run's language (issue #5): a Qt-free lookup into TOML catalogs."""

import pytest

from realtime_subtitles.infra import wording
from realtime_subtitles.infra.wording import ENGLISH, SIMPLIFIED, TRADITIONAL, t


def catalogs(folder, language, **areas):
    """One TOML file per area, each line "English" = "its text"."""
    (folder / language).mkdir(parents=True, exist_ok=True)
    for area, lines in areas.items():
        text = "".join(f'"{english}" = "{own}"\n' for english, own in lines.items())
        (folder / language / f"{area}.toml").write_text(text, encoding="utf-8", newline="\n")
    return folder


def test_with_no_catalog_loaded_every_lookup_gives_the_english_back():
    """The default, tests included: the English interface never changes."""
    assert wording.language() == ENGLISH
    assert t("Start session") == "Start session"
    assert t("{source} stopped: recognition failed", source="PC audio") == "PC audio stopped: recognition failed"


def test_a_loaded_language_gives_its_own_words_and_fills_the_blanks_after_the_lookup(tmp_path):
    folder = catalogs(tmp_path, SIMPLIFIED, tray={"Start session": "开始会话"},
                      notices={"{source} stopped: recognition failed": "{source}已停止：识别失败"})
    wording.use(SIMPLIFIED, folder)
    assert wording.language() == SIMPLIFIED
    assert t("Start session") == "开始会话"  # each area's file adds its lines
    assert t("{source} stopped: recognition failed", source="电脑音频") == "电脑音频已停止：识别失败"
    assert t("Not in any catalog") == "Not in any catalog"  # a line not yet worded shows in English, never blank


def test_each_script_reads_only_its_own_folder(tmp_path):
    catalogs(tmp_path, SIMPLIFIED, tray={"Settings": "设置"})
    catalogs(tmp_path, TRADITIONAL, tray={"Settings": "設定"})
    wording.use(TRADITIONAL, tmp_path)
    assert t("Settings") == "設定"
    wording.use(ENGLISH, tmp_path)
    assert t("Settings") == "Settings" and wording.language() == ENGLISH


def test_a_language_the_app_does_not_know_is_refused():
    with pytest.raises(ValueError):
        wording.use("fr")


def test_one_english_word_with_two_meanings_is_told_apart_by_its_context(tmp_path):
    """"Saving" is a status mark (saving now) and a settings page (about saving): each has its own line."""
    folder = catalogs(tmp_path, SIMPLIFIED, window={"mark|Saving": "保存中"}, settings={"Saving": "保存"})
    wording.use(SIMPLIFIED, folder)
    assert t("Saving", context="mark") == "保存中" and t("Saving") == "保存"
    wording.use(ENGLISH)
    assert t("Saving", context="mark") == "Saving"  # the context is never shown
