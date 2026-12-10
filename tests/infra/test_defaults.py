"""The Settings Contract's defaults file (config/defaults.toml)."""

import tomllib
from pathlib import Path

DEFAULTS = Path(__file__).resolve().parents[2] / "config" / "defaults.toml"


def test_repeat_cleanup_is_on_by_default():
    # docs/repeated-word-cleanup.md: on by default, for both sources
    with DEFAULTS.open("rb") as file:
        assert tomllib.load(file)["cleanup"]["repeats_and_fillers"] is True
