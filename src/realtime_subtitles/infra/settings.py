"""The Settings Contract's defaults, as the app reads them (config/defaults.toml).

From the source tree the file is read in place; the packaged app carries a
copy in its bundle (packaging/realtime_subtitles.spec). Each user's own
choices live in %APPDATA%\\RealtimeSubtitles\\settings.json: only what the user
changed, layered over the defaults, as plain JSON. Keys never go there
(TR9), and nothing from speech does (B1).
"""

import copy
import json
import os
import sys
import tomllib
from pathlib import Path

from realtime_subtitles.infra.paths import settings_root

USER_FILE = "settings.json"


def _defaults_path() -> Path:
    bundle = getattr(sys, "_MEIPASS", None)  # set only inside the packaged app
    root = Path(bundle) if bundle else Path(__file__).resolve().parents[3]
    return root / "config" / "defaults.toml"


def load_defaults() -> dict:
    """Every default setting, as nested tables."""
    return tomllib.loads(_defaults_path().read_text(encoding="utf-8"))



def user_settings_path() -> Path:
    """Where the user's own choices live: %APPDATA%\\RealtimeSubtitles\\settings.json."""
    return settings_root() / USER_FILE


def _user_choices(path: Path) -> dict:
    try:
        choices = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):  # damaged or unreadable: the defaults stand, and the next save replaces it
        return {}
    return {section: values for section, values in choices.items() if isinstance(values, dict)} if isinstance(choices, dict) else {}


def load_settings(path: Path | None = None) -> dict:
    """The defaults with the user's own choices on top."""
    settings = copy.deepcopy(load_defaults())
    for section, values in _user_choices(path or user_settings_path()).items():
        settings.setdefault(section, {}).update(values)
    return settings


def save_setting(section: str, key: str, value, path: Path | None = None) -> None:
    """Keep one choice. The file holds only what the user changed, and is replaced whole, never half-written."""
    path = path or user_settings_path()
    choices = _user_choices(path)
    choices.setdefault(section, {})[key] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(choices, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)
