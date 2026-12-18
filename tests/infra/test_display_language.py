"""Which interface language a run uses: the setting, or Windows' display language (issue #5)."""

import re

import pytest

from realtime_subtitles.infra.display_language import FOLLOW_WINDOWS, pick_language, windows_display_language
from realtime_subtitles.infra.wording import ENGLISH, SIMPLIFIED, TRADITIONAL


@pytest.mark.parametrize("windows, expected", [
    ("zh-CN", SIMPLIFIED), ("zh-SG", SIMPLIFIED), ("zh-Hans-HK", SIMPLIFIED),
    ("zh-TW", TRADITIONAL), ("zh-HK", TRADITIONAL), ("zh-MO", TRADITIONAL), ("zh-Hant-TW", TRADITIONAL),
    ("en-US", ENGLISH), ("en-GB", ENGLISH), ("ja-JP", ENGLISH), ("", ENGLISH),  # "": Windows could not say
])
def test_following_windows_picks_its_chinese_script_or_else_english(windows, expected):
    assert pick_language(FOLLOW_WINDOWS, windows) == expected


@pytest.mark.parametrize("setting", [ENGLISH, SIMPLIFIED, TRADITIONAL])
def test_a_language_chosen_in_settings_wins_over_windows(setting):
    assert pick_language(setting, "zh-TW") == setting and pick_language(setting, "en-US") == setting


def test_a_setting_the_app_does_not_know_follows_windows():
    """A damaged or future value in the settings file never blocks the start."""
    assert pick_language("klingon", "zh-TW") == TRADITIONAL


def test_windows_says_its_display_language_as_a_locale_name():
    assert re.fullmatch(r"[a-z]{2,3}(-[A-Za-z0-9]+)*", windows_display_language())
