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

Usage is counted from every answered request (TR7). When the free limit is
reached, translation pauses with a notice: each new line is marked "not
translated" at once, with no request, and the provider never changes by
itself (B2). Each start with a pause in place sends one short check, which
lifts the pause once the provider answers again.

A lookup (#7) comes through translate_request: a request its caller built,
with no direction rule or context added here, and the same attempts, time
limit, counting and pause as a line. It is logged as source "lookup",
never with its text (B1).
"""

import queue
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable

from realtime_subtitles.infra.log import log_event
from realtime_subtitles.infra.wording import t
from realtime_subtitles.pipeline.coordinator import Line, Translation
from realtime_subtitles.translation.direction import direction
from realtime_subtitles.translation.provider import KeyRejected, ProviderError, QuotaExceeded, RateLimited, TranslationRequest

WORKERS = 3  # one per source, plus one spare for a stuck request
LINE_SECONDS = 10.0  # a line's whole time, from hand-off to its answer
ATTEMPTS = 3  # TR8: at most three attempts in all
ATTEMPT_SECONDS = 5.0  # TR8: about 5 seconds per request
BACKOFF_SECONDS = (0.5, 1.5)  # the waits before the second and the third attempt
MIN_ATTEMPT_SECONDS = 1.0  # an attempt with less time left is not started
CONTEXT_FINALS = 3  # TR5
CHECK_TEXT = "Hello"  # the session-start check while paused: a fixed word, never speech

# notice kinds (shown in the window like the streams' notices)
PAUSED, RESUMED, WARNED, KEY_REJECTED = "paused", "resumed", "warned", "key_rejected"


@dataclass(frozen=True)
class TranslationNotice:
    kind: str
    message: str


@dataclass(frozen=True)
class _Job:
    source: str  # for the log: the audio source, or LOOKUP
    request: TranslationRequest
    deadline: float  # time.monotonic()
    reply: Callable[[str | None], None]  # the translation, or None: not translated


LOOKUP = "lookup"


_STOP = object()
_CHECK = object()


class Translator:
    """translate() is called on the coordinator thread; every other method from any thread."""

    def __init__(self, provider, pair, workers: int = WORKERS, line_seconds: float = LINE_SECONDS,
                 attempt_seconds: float = ATTEMPT_SECONDS, backoff: tuple[float, float] = BACKOFF_SECONDS,
                 min_attempt_seconds: float = MIN_ATTEMPT_SECONDS, usage=None, notify=None):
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
        self._usage = usage  # a quota.Usage, or None: nothing counted, no pause
        self._notify = notify or (lambda notice: None)  # (TranslationNotice) -> None, from any thread
        self._rejected: set[str] = set()  # providers whose key was refused since their last answer
        self._context: deque[str] = deque(maxlen=CONTEXT_FINALS)  # coordinator thread only
        self._last_language: dict[str, str] = {}  # per audio source; coordinator thread only

    def start(self) -> None:
        for number in range(self._worker_count):
            thread = threading.Thread(target=self._work, name=f"translator-{number + 1}", daemon=True)
            thread.start()
            self._threads.append(thread)
        if self._usage is not None and self._usage.paused_until(self._current().name):
            self._jobs.put(_CHECK)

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
        if self._usage is not None and self._usage.paused_until(self._current().name):
            reply(Translation(line.number, None))  # paused: no request, the mark at once (TR7)
            return
        self._jobs.put(_Job(final.source, request, time.monotonic() + self._line_seconds,
                            lambda answer: reply(Translation(line.number, answer))))

    def translate_request(self, request: TranslationRequest, reply: Callable[[str | None], None]) -> None:
        """Queue a lookup's request; reply(translation or None) comes later, from a worker thread."""
        if self._usage is not None and self._usage.paused_until(self._current().name):
            reply(None)  # paused: no request (TR7, B2)
            return
        self._jobs.put(_Job(LOOKUP, request, time.monotonic() + self._line_seconds, reply))

    def _current(self):
        with self._lock:
            return self._provider

    def _work(self) -> None:
        while (job := self._jobs.get()) is not _STOP:
            if self._stopping.is_set():
                continue
            try:
                if job is _CHECK:
                    self._check()
                else:
                    job.reply(self._answer(job))
            except Exception as failed:  # a bug never shrinks the pool or leaves a line at "..."
                if job is not _CHECK:
                    log_event("not_translated", job.source, error=type(failed).__name__, attempts=0)
                    job.reply(None)

    def _answer(self, job: _Job) -> str | None:
        provider = self._current()  # one provider for all of a line's attempts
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
                answer = provider.translate(job.request, min(self._attempt_seconds, left))
                self._answered(provider, answer)
                return answer.text or None
            except QuotaExceeded as refused:
                error = type(refused).__name__
                self._pause(provider)
                break
            except KeyRejected as refused:
                error = type(refused).__name__
                with self._lock:
                    first = provider.name not in self._rejected
                    self._rejected.add(provider.name)
                if first:
                    log_event("key_rejected", provider=provider.name)
                    self._notify(TranslationNotice(KEY_REJECTED, t("The {provider} key was rejected. Check it in "
                                                                   "settings; original subtitles continue.",
                                                                   provider=provider.label)))
                break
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
        log_event("not_translated", job.source, error=error, attempts=made)
        return None

    def _answered(self, provider, answer) -> None:
        with self._lock:
            self._rejected.discard(provider.name)
        if self._usage is not None and self._usage.add(provider.name, answer):
            used, limit = self._usage.counts(provider.name)["characters"], self._usage.limit(provider.name)
            log_event("translation_warned", provider=provider.name, characters=used)
            self._notify(TranslationNotice(WARNED, t("Free translation is 90% used this month: {used:,} of {limit:,} "
                                                     "characters.", used=used, limit=limit)))

    def _pause(self, provider) -> None:
        if self._usage is None:
            return
        until = self._usage.pause(provider.name)
        if until is not None:  # three refusals in flight still give one pause and one notice
            log_event("translation_paused", provider=provider.name)
            self._notify(self._paused_notice(until))

    @staticmethod
    def _paused_notice(until) -> TranslationNotice:
        return TranslationNotice(PAUSED, t("Free translation limit reached for this month. Translation is paused until "
                                           "about {until:%Y-%m-%d}; original subtitles continue.", until=until))

    def _check(self) -> None:
        """The session-start check while paused: one fixed word; an answer lifts the pause."""
        provider = self._current()
        source, target = direction(CHECK_TEXT, self._pair)
        try:
            answer = provider.translate(TranslationRequest(CHECK_TEXT, source, target), self._attempt_seconds)
        except Exception:
            until = self._usage.paused_until(provider.name)
            if until is not None:
                self._notify(self._paused_notice(until))
            return
        self._answered(provider, answer)
        if self._usage.resume(provider.name):
            log_event("translation_resumed", provider=provider.name)
            self._notify(TranslationNotice(RESUMED, t("Free translation is available again.")))
