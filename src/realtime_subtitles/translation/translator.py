"""Translation on its own threads (TR1, TR5, TR8).

The coordinator hands over each line as it appears, and lines come only from
finals (TR1). Handing over never waits: the line goes on a queue served by
three worker threads, so one slow request never holds up the lines behind
it, and recognition never waits for the network (TR8).

Each line has 10 seconds from when it is handed over. Within them it gets at
most three attempts in all (TR8): the second 0.5 s after the first fails, the
third 1.5 s after the second, each with a timeout of 5 s or the time left,
whichever is smaller; an attempt with under 1 s left is not started. A line
out of attempts or time is answered None, so it keeps its original text with
the "not translated" mark. During a network outage each line shows "..." for
at most 10 seconds, and nothing piles up. A rate limit (429) holds every
worker until the time the provider named.

The direction rule (TR3) and the context, the last three finals (TR5), are
settled at hand-off, on the coordinator thread, in spoken order. Decided
2026-12-10 with a blind second opinion (MEMORY Decision Memory).
"""

import queue
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable

from realtime_subtitles.infra.log import log_event
from realtime_subtitles.pipeline.coordinator import Line, Translation
from realtime_subtitles.translation.direction import direction
from realtime_subtitles.translation.provider import ProviderError, RateLimited, TranslationRequest

WORKERS = 3  # one per source, plus one spare for a stuck request
LINE_SECONDS = 10.0  # a line's whole time, from hand-off to its answer
ATTEMPTS = 3  # TR8: at most three attempts in all
ATTEMPT_SECONDS = 5.0  # TR8: about 5 seconds per request
BACKOFF_SECONDS = (0.5, 1.5)  # the waits before the second and the third attempt
MIN_ATTEMPT_SECONDS = 1.0  # an attempt with less time left is not started
CONTEXT_FINALS = 3  # TR5


@dataclass(frozen=True)
class _Job:
    number: int
    audio_source: str  # for the log
    request: TranslationRequest
    deadline: float  # time.monotonic()
    reply: Callable[[Translation], None]


_STOP = object()


class Translator:
    """translate() is called on the coordinator thread; every other method from any thread."""

    def __init__(self, provider, pair, workers: int = WORKERS, line_seconds: float = LINE_SECONDS,
                 attempt_seconds: float = ATTEMPT_SECONDS, backoff: tuple[float, float] = BACKOFF_SECONDS,
                 min_attempt_seconds: float = MIN_ATTEMPT_SECONDS):
        self._provider = provider
        self._pair = tuple(pair)
        self._worker_count = workers
        self._line_seconds = line_seconds
        self._attempt_seconds = attempt_seconds
        self._backoff = backoff
        self._min_attempt_seconds = min_attempt_seconds
        self._jobs: queue.Queue = queue.Queue()
        self._stopping = threading.Event()
        self._lock = threading.Lock()  # guards _provider and _not_before
        self._not_before = 0.0  # no attempt starts before this time (a 429's wait)
        self._threads: list[threading.Thread] = []
        self._context: deque[str] = deque(maxlen=CONTEXT_FINALS)  # coordinator thread only
        self._last_language: dict[str, str] = {}  # per audio source; coordinator thread only

    def start(self) -> None:
        for number in range(self._worker_count):
            thread = threading.Thread(target=self._work, name=f"translator-{number + 1}", daemon=True)
            thread.start()
            self._threads.append(thread)

    def stop(self) -> None:
        """Lines still queued send no request; a request in flight is not waited for."""
        if self._stopping.is_set():
            return
        self._stopping.set()
        for _ in self._threads:
            self._jobs.put(_STOP)

    def set_provider(self, provider) -> None:
        """Takes effect from the next line that starts, without a restart."""
        with self._lock:
            self._provider = provider

    def translate(self, line: Line, reply: Callable[[Translation], None]) -> None:
        """Queue a line; reply(Translation) comes later, from a worker thread."""
        final = line.final
        source, target = direction(final.text, self._pair, final.language, self._last_language.get(final.source, ""))
        self._last_language[final.source] = source
        request = TranslationRequest(final.text, source, target, tuple(self._context))
        self._context.append(final.text)
        self._jobs.put(_Job(line.number, final.source, request, time.monotonic() + self._line_seconds, reply))

    def _work(self) -> None:
        while (job := self._jobs.get()) is not _STOP:
            if not self._stopping.is_set():
                job.reply(Translation(job.number, self._answer(job)))

    def _answer(self, job: _Job) -> str | None:
        with self._lock:
            provider = self._provider  # one provider for all of a line's attempts
        error, made = "out_of_time", 0
        for attempt in range(ATTEMPTS):
            if attempt:
                self._stopping.wait(self._backoff[attempt - 1])
            with self._lock:
                wait = self._not_before - time.monotonic()
            if wait > 0:
                self._stopping.wait(wait)
            left = job.deadline - time.monotonic()
            if self._stopping.is_set() or left < self._min_attempt_seconds:
                break
            made += 1
            try:
                return provider.translate(job.request, min(self._attempt_seconds, left)).text or None
            except RateLimited as limited:
                error = type(limited).__name__
                if limited.retry_after:
                    with self._lock:
                        self._not_before = max(self._not_before, time.monotonic() + limited.retry_after)
            except ProviderError as failed:
                error = type(failed).__name__
                if not failed.retry:
                    break
            except Exception as failed:  # an error a provider did not map: treated like a lost connection
                error = type(failed).__name__
        log_event("not_translated", job.audio_source, error=error, attempts=made)
        return None
