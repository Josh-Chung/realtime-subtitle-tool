"""Where the app keeps its large data: models, PC-test files and test sets.

The default is the user's own profile, %LOCALAPPDATA%\RealtimeSubtitles,
outside the app's install folder (RE5). Setting the environment variable
RTS_DATA_DIR moves all of it elsewhere, for example to a larger drive.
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
