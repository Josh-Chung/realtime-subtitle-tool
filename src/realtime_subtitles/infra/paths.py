r"""Where the app keeps its files.

Large data -- models, PC-test files and test sets -- goes to the user's own
profile, %LOCALAPPDATA%\RealtimeSubtitles, outside the app's install folder
(RE5). Setting the environment variable RTS_DATA_DIR moves all of it
elsewhere, for example to a larger drive.

Each user's own settings and usage counts go to %APPDATA%\RealtimeSubtitles,
small files that RTS_DATA_DIR does not move.
"""

import os
from pathlib import Path

DATA_DIR_VARIABLE = "RTS_DATA_DIR"


def data_root() -> Path:
    """The folder that holds models/, pc-test/ and test-sets/."""
    custom = os.environ.get(DATA_DIR_VARIABLE, "").strip()
    if custom:
        return Path(custom)
    return Path(os.environ["LOCALAPPDATA"]) / "RealtimeSubtitles"


def settings_root() -> Path:
    """The folder for each user's own settings and translation usage counts."""
    return Path(os.environ["APPDATA"]) / "RealtimeSubtitles"
