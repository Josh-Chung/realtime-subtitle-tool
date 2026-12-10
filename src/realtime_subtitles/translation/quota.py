"""Usage and the free monthly limit (TR7).

Each provider's usage is counted per calendar month -- characters for
Microsoft, input and output tokens for AI models -- from what each answered
request was billed for. It is kept in a small JSON file of counts, never text
(B1), in the user's settings folder, so settings can show it (M5).

Microsoft's free tier F0 allows 2 million characters a month. At 90% the app
warns once a month; when Microsoft refuses with 403001, translation pauses
and never switches provider by itself (B2). Microsoft does not publish
whether its month resets on the 1st or on the sign-up date (its pricing,
service-limits and API pages, read 2026-12-10), so the pause names "about"
the 1st of next month, and each session start sends one short check (Josh's
choice, 2026-12-10).
"""

import json
import os
import threading
from datetime import date
from pathlib import Path
from typing import Callable

MICROSOFT = "microsoft"
# Microsoft Translator F0: "2 million characters ... free per month",
# https://azure.microsoft.com/en-us/pricing/details/translator/ (read 2026-12-10)
FREE_CHARACTERS = 2_000_000
WARN_SHARE = 0.9
COUNTS = ("characters", "input_tokens", "output_tokens")


def next_month_start(day: date) -> date:
    return date(day.year + 1, 1, 1) if day.month == 12 else date(day.year, day.month + 1, 1)


class Usage:
    """Safe to call from any thread."""

    def __init__(self, path: Path | None, limits: dict[str, int] | None = None, today: Callable[[], date] = date.today):
        self._path = path  # None: counted in memory only
        self._limits = {MICROSOFT: FREE_CHARACTERS} if limits is None else limits
        self._today = today
        self._lock = threading.Lock()
        self._data = self._load()

    def add(self, provider: str, reply) -> bool:
        """Count one answered request; True when it crossed 90% of the provider's free limit (once a month)."""
        with self._lock:
            month = self._month(provider)
            for name in COUNTS:
                month[name] += getattr(reply, name)
            limit = self._limits.get(provider)
            crossed = bool(limit) and not month["warned"] and month["characters"] >= WARN_SHARE * limit
            month["warned"] = month["warned"] or crossed
            self._save()
        return crossed

    def counts(self, provider: str) -> dict[str, int]:
        """This month's counts for one provider."""
        with self._lock:
            month = self._data["months"].get(self._today().strftime("%Y-%m"), {}).get(provider, {})
            return {name: month.get(name, 0) for name in COUNTS}

    def limit(self, provider: str) -> int | None:
        return self._limits.get(provider)

    def pause(self, provider: str) -> date | None:
        """Pause a provider until about the 1st of next month; returns that date, or None if it was paused already."""
        with self._lock:
            if provider in self._data["paused"]:
                return None
            until = next_month_start(self._today())
            self._data["paused"][provider] = until.isoformat()
            self._save()
        return until

    def paused_until(self, provider: str) -> date | None:
        with self._lock:
            until = self._data["paused"].get(provider)
        return date.fromisoformat(until) if until else None

    def resume(self, provider: str) -> bool:
        """Lift a pause; True if there was one."""
        with self._lock:
            was = self._data["paused"].pop(provider, None) is not None
            self._save()
        return was

    def _month(self, provider: str) -> dict:
        months = self._data["months"].setdefault(self._today().strftime("%Y-%m"), {})
        return months.setdefault(provider, {**{name: 0 for name in COUNTS}, "warned": False})

    def _load(self) -> dict:
        empty = {"months": {}, "paused": {}}
        if self._path is None or not self._path.exists():
            return empty
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return empty  # a damaged file starts again at zero
        if not (isinstance(data, dict) and isinstance(data.get("months"), dict) and isinstance(data.get("paused"), dict)):
            return empty
        return data

    def _save(self) -> None:
        if self._path is None:
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        draft = self._path.with_suffix(".tmp")
        draft.write_text(json.dumps(self._data, indent=1), encoding="utf-8")
        os.replace(draft, self._path)  # a crash mid-write never leaves half a file
