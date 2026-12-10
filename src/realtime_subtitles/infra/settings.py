"""The Settings Contract's defaults, as the app reads them (config/defaults.toml).

From the source tree the file is read in place; the packaged app carries a
copy in its bundle (packaging/realtime_subtitles.spec). Each user's own
choices, saved under %APPDATA%, arrive with the settings window (M5).
"""

import sys
import tomllib
from pathlib import Path


def _defaults_path() -> Path:
    bundle = getattr(sys, "_MEIPASS", None)  # set only inside the packaged app
    root = Path(bundle) if bundle else Path(__file__).resolve().parents[3]
    return root / "config" / "defaults.toml"


def load_defaults() -> dict:
    """Every default setting, as nested tables."""
    return tomllib.loads(_defaults_path().read_text(encoding="utf-8"))
