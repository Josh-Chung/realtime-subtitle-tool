"""The app's log: time, source, event kind and non-text details -- never subtitle text (B1).

An event is one of a fixed set of kinds. Its details are numbers, or text
only in fields meant for device names and error codes, so a line of speech
or its translation has nowhere to go. The M5 disk scan checks the result
for a known phrase.
"""

import json
import logging
import time
from pathlib import Path

LOGGER_NAME = "realtime_subtitles"

KINDS = {
    "session_started", "session_stopped",
    "listening", "busy", "disconnected", "falling_behind", "caught_up", "stopped",
    "devices_changed", "device_reopened", "device_watch_failed",
    "echo_dropped",
    "not_translated", "translation_warned", "translation_paused", "translation_resumed", "translation_switched", "key_rejected",
    "saving_moved", "saving_stopped",
    "hotkey_refused", "session_failed",
    "lookup_read", "lookup_translator_built", "lookup_answered", "lookup_copied", "lookup_warmed",  # #7: steps and
    # times, never the text
}
# device names (B1 allows them), error codes or class names, provider names, a fixed outcome word,
# a program's file name, such as Discord.exe (#7: which programs answer a lookup), and a fixed word for what
# became of a copy's clipboard history entry (#7)
TEXT_FIELDS = {"device", "error", "provider", "outcome", "program", "history"}

_logger = logging.getLogger(LOGGER_NAME)
_logger.setLevel(logging.INFO)
_logger.propagate = False
_file_handler: logging.Handler | None = None


def _value(value) -> str:
    return json.dumps(value, ensure_ascii=False) if isinstance(value, str) else str(value)


def log_event(kind: str, source: str = "", **details: str | int | float) -> None:
    """Write one event; raises ValueError for an unknown kind or text where text does not belong."""
    if kind not in KINDS:
        raise ValueError(f"unknown log event kind: {kind!r}")
    for field, value in details.items():
        if not isinstance(value, (int, float)) and field not in TEXT_FIELDS:
            raise ValueError(f"log field {field!r} takes a number only")
    parts = [kind] + ([f"source={source}"] if source else []) + [f"{field}={_value(value)}" for field, value in details.items()]
    _logger.info(" ".join(parts))


def start_log_file(folder: Path) -> Path:
    """Log to a new UTF-8 file in folder, named by date; returns its path."""
    global _file_handler
    stop_log_file()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{time.strftime('%Y-%m-%d')}.log"
    _file_handler = logging.FileHandler(path, encoding="utf-8")
    _file_handler.setFormatter(logging.Formatter("%(asctime)s.%(msecs)03d %(message)s", "%Y-%m-%d %H:%M:%S"))
    _logger.addHandler(_file_handler)
    return path


def stop_log_file() -> None:
    """Close the log file, if one is open."""
    global _file_handler
    if _file_handler is not None:
        _logger.removeHandler(_file_handler)
        _file_handler.close()
        _file_handler = None
