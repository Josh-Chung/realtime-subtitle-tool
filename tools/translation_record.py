"""What translation did during a timing run (phase-2-execution.md Step 3; translation.md TR8).

The translator logs a line it gives up on with only its last error's type,
so a timeout and a server error look alike, and it logs nothing about slow
replies that still came. AttemptLog stands in for the provider inside the
timing tool and keeps every attempt the translator makes through it: when
it began, how long it took, and how it ended -- "ok", or the failure's type
with the connector's code or transport error, such as
"ProviderError ReadTimeout" or "ProviderError 500". The app is unchanged.

Only times, counts and codes are kept, never text (B1): an error's message
is kept only when it is a number or one class-style name, as the connectors
give them; otherwise only its type.
"""

import re
import threading
import time

import numpy as np

from realtime_subtitles.translation.provider import ProviderError

OK = "ok"
WINDOW_SECONDS = 600.0
_CODE = re.compile(r"\d+|[A-Z][A-Za-z]+")  # an error code, or a transport error's class name


def ended_by(error: Exception) -> str:
    """How a failed attempt ended: its type, and the connector's code when the message is one."""
    kind = type(error).__name__
    message = str(error.args[0]) if isinstance(error, ProviderError) and error.args else ""
    return f"{kind} {message}" if _CODE.fullmatch(message) else kind


class AttemptLog:
    """Stands in for a provider, keeping each attempt as (seconds into the run it began, seconds it took, how
    it ended). Set started to the run's start, on clock, before the run."""

    def __init__(self, provider, clock=time.monotonic):
        self._provider, self._clock = provider, clock
        self.started = 0.0
        self.attempts: list[tuple[float, float, str]] = []
        self._lock = threading.Lock()  # the translator's workers attempt at once

    def __getattr__(self, name):  # name, label: the translator still sees the provider
        return getattr(self._provider, name)

    def translate(self, request, timeout):
        began = self._clock()
        try:
            reply = self._provider.translate(request, timeout)
        except Exception as error:
            self._keep(began, ended_by(error))
            raise
        self._keep(began, OK)
        return reply

    def _keep(self, began: float, ended: str) -> None:
        with self._lock:
            self.attempts.append((began - self.started, self._clock() - began, ended))


def _failed(attempts) -> dict[str, int]:
    counts: dict[str, int] = {}
    for _, _, ended in attempts:
        if ended != OK:
            counts[ended] = counts.get(ended, 0) + 1
    return dict(sorted(counts.items(), key=lambda item: -item[1]))


def attempt_summary(attempts: list[tuple[float, float, str]], target: float) -> dict:
    """Every attempt: how many came back, how fast, how many slower than the target, and how the rest failed."""
    took = np.array([seconds for _, seconds, ended in attempts if ended == OK])
    return {"count": len(attempts), "ok": int(took.size),
            "ok_median": float(np.median(took)) if took.size else None,
            "ok_p90": float(np.percentile(took, 90)) if took.size else None,
            "slow": int(np.sum(took > target)), "failed": _failed(attempts)}


def translation_windows(translations, given_up: list[float], attempts: list[tuple[float, float, str]],
                        target: float, seconds: float = WINDOW_SECONDS) -> list[dict]:
    """Ten minutes at a time: the lines translated and given up, the share within the target (a line given up
    is never within), the 90th percentile, and the attempts made, slow and failed."""
    def window(at: float) -> int:
        return int(at // seconds)

    rows = []
    indexes = {window(d.arrived) for d in translations} | {window(at) for at in given_up} \
        | {window(at) for at, _, _ in attempts}
    for index in sorted(indexes):
        delays = np.array([d.seconds for d in translations if window(d.arrived) == index])
        lost = sum(window(at) == index for at in given_up)
        tried = [a for a in attempts if window(a[0]) == index]
        rows.append({"from_minute": int(index * seconds / 60), "translated": int(delays.size), "not_translated": lost,
                     "within": float(np.sum(delays <= target)) / (delays.size + lost) if delays.size + lost else 0.0,
                     "p90": float(np.percentile(delays, 90)) if delays.size else None, "attempts": len(tried),
                     "slow": sum(ended == OK and took > target for _, took, ended in tried), "failed": _failed(tried)})
    return rows
