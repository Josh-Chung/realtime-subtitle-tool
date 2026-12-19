"""Selection translation's flow (#7): from the hotkey to what the popup shows.

A lookup reads the selection (lookup/selection.py) off the GUI thread,
or, where a program cannot share it, copies it (lookup/copying.py) as the
user allowed: asked each time unless they chose always (Josh, 2026-12-19),
default No, and never in a program that must not copy. A copy's notes (its clipboard history entry kept, an entry pushed
out, the clipboard not put back) go with every later state of its lookup.
It then checks the text for private parts (lookup/privacy.py) and its length, then sends
it to the lookup translator. Each step's result is a LookupState handed to
`show`, from whichever thread reached it; the Qt adapter carries it to the
popup on the GUI thread. A private part or an over-long text stops the
lookup until the user chooses; nothing is sent before then.

One lookup at a time: a new press replaces the one in progress, and a late
answer or choice for an older lookup is dropped.

The lookup translator is the subtitles' Translator with one worker of its
own (TR8's attempts, limits and pause), built from the translator settings
on first use and again whenever they or the provider's key change, and
counting into the app's one usage counter. Keys live in Credential Manager,
not in the settings, so each lookup reads the key and compares a SHA-256
fingerprint of it; no second copy is kept (TR9). The log gets each step's
outcome and time, and the program's file name; never the text (B1).

While Save lookups is on, each translation the popup shows -- the ones the
history gets -- is also handed to the lookups file (output/lookups_file.py,
F6) with the parts hidden from the translator, off the GUI thread, so a
slow drive never holds the subtitles up. The setting is read per lookup.

A new connection to Microsoft costs 1.5-2 s through a proxy, an open one
0.2-0.4 s (the log of 2026-12-19), and lookups come minutes apart. So for
WARM_SECONDS after each lookup sent, a provider that can (Microsoft's warm())
is asked every WARM_GAP_SECONDS to keep its connection open, with a request
that carries no key and no text; an idle app sends nothing (Josh's choice B,
2026-12-19). Each lookup and each warm-up is logged with the connections the
provider has opened so far: the same number again means the connection held,
a higher one that it had to be opened anew.
"""

import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from typing import Callable

from realtime_subtitles.app.translate import provider_for as settings_provider
from realtime_subtitles.audio.core_audio import com_apartment
from realtime_subtitles.infra.log import log_event
from realtime_subtitles.lookup import copying, selection
from realtime_subtitles.lookup.clipboard_history import history_and_sync
from realtime_subtitles.lookup.privacy import PrivatePart, find_private, hide, put_back
from realtime_subtitles.output.save_folder import resolve
from realtime_subtitles.translation.direction import lookup_direction
from realtime_subtitles.translation.keys import load_key
from realtime_subtitles.translation.presets import chosen_model, lookup_cost, prices_with
from realtime_subtitles.translation.provider import TranslationRequest
from realtime_subtitles.translation.quota import MICROSOFT
from realtime_subtitles.translation.translator import Translator

LIMIT = 2_000  # characters a lookup sends without asking (URD open point 2)
WARM_SECONDS = 600.0  # the connection is kept open this long after a lookup (Josh's choice B: about 10 minutes)
WARM_GAP_SECONDS = 60.0  # one warm-up this often: a lookup 80 s after the last found it open (the log of 2026-12-19)
WARM_TIMEOUT_SECONDS = 5.0

# what the popup shows
READING = "reading"
ASK_COPY = "ask copy"  # the offer to read by copying: COPY_YES (this once), COPY_ALWAYS or COPY_NO, default No
COPYING = "copying"  # after the user's yes: reading by copying
NOTHING_SELECTED = "nothing selected"
UNREADABLE = "unreadable"
PRIVATE = "private"  # asks: HIDE, SEND or CANCEL
TOO_LONG = "too long"  # asks: TRANSLATE_ANYWAY, or nothing
TRANSLATING = "translating"
TRANSLATED = "translated"
NOT_TRANSLATED = "not translated"
PAUSED = "paused"  # the free limit: the popup offers the switch prompt (B2)
NO_TRANSLATOR = "no translator"  # no key, say: message says why

# the user's choices
HIDE, SEND, CANCEL, TRANSLATE_ANYWAY = "hide", "send", "cancel", "translate anyway"
COPY_YES, COPY_ALWAYS, COPY_NO = "copy yes", "copy always", "copy no"


@dataclass(frozen=True)
class CopyNotes:
    """What reading by copying left behind, for the popup to tell."""

    history: str  # what became of the copy's clipboard history entry (clipboard_history's outcomes)
    pushed_out: bool = False  # it pushed the oldest entry out of a full history, and the user wants to know
    put_back: bool = True  # False: the user's clipboard could not be put back


@dataclass(frozen=True)
class LookupState:
    """What the popup shows for one step of a lookup."""

    number: int  # which lookup: a choice names it
    kind: str
    text: str = ""  # the selected text
    translation: str = ""
    private: tuple[PrivatePart, ...] = ()  # PRIVATE: where the private parts are in text
    lost: tuple[str, ...] = ()  # TRANSLATED: hidden parts whose marker the translation lost, to show after it
    message: str = ""  # NO_TRANSLATOR: why
    paid: bool = False  # TOO_LONG: the translator is a paid one
    cost: float | None = None  # TOO_LONG: estimated dollars, None when free or no price is known
    history_on: bool = False  # ASK_COPY: Windows' clipboard history is on
    cloud_sync_on: bool = False  # ASK_COPY: clipboard history syncs to the user's other devices
    copy: CopyNotes | None = None  # this lookup read by copying


@dataclass(frozen=True)
class _Waiting:
    kind: str  # PRIVATE, TOO_LONG or ASK_COPY
    text: str
    sent: str = ""  # TOO_LONG: what would be sent
    originals: tuple[str, ...] = ()
    private: tuple[PrivatePart, ...] = ()
    window: int = 0  # ASK_COPY: the program in front as the lookup began


def copy_selection(window: int) -> copying.Copied:
    """Read the selection of window by copying, in the COM apartment clipboard history needs."""
    with com_apartment():  # clipboard history's WinRT calls need one
        return copying.read_by_copying(window)


def clipboard_state() -> tuple[bool, bool]:
    """(clipboard history on, its cloud sync on), as Windows' settings are now."""
    with com_apartment():
        return history_and_sync()


class Lookups:
    """look_up() and choose() are called on the GUI thread; show() is called from any thread."""

    def __init__(self, settings: dict, show: Callable[[LookupState], None], usage, notify: Callable = lambda item: None,
                 interface_is_chinese: bool = False, read: Callable[[], selection.Reading] = selection.read_selection,
                 provider_for: Callable = settings_provider, key_of: Callable[[str], str] = load_key,
                 run: Callable | None = None, warm_for: float = WARM_SECONDS, warm_gap: float = WARM_GAP_SECONDS,
                 copy_selection: Callable[[int], copying.Copied] = copy_selection,
                 may_copy: Callable[[int], bool] = copying.copy_allowed,
                 clipboard_state: Callable[[], tuple[bool, bool]] = clipboard_state,
                 remember: Callable = lambda section, key, value: None,
                 save_lookup: Callable = lambda folder, text, translation, hidden: None):
        self._settings, self._show, self._usage, self._notify = settings, show, usage, notify
        self._chinese, self._read, self._provider_for, self._key_of = interface_is_chinese, read, provider_for, key_of
        self._copy, self._may_copy, self._clipboard_state = copy_selection, may_copy, clipboard_state
        self._remember = remember  # keeps a setting: the copy offer's Always
        self._save_lookup = save_lookup  # the lookups file's add()
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lookup") if run is None else None
        self._run = run or self._pool.submit
        self._lock = threading.Lock()  # guards everything below
        self._number = 0
        self._waiting: _Waiting | None = None
        self._notes: CopyNotes | None = None  # the newest lookup's, when it read by copying
        self._translator = self._provider = None
        self._problem = ""
        self._built_for = None
        self._began = 0.0  # when the newest lookup's hotkey came
        self._warm_for, self._warm_gap = warm_for, warm_gap
        self._warm_until = 0.0
        self._warmer: threading.Thread | None = None
        self._closed = threading.Event()

    def look_up(self, window: int = 0) -> None:
        """window: the program in front as the hotkey came; 0 when not known, and nothing is copied."""
        with self._lock:
            self._number += 1
            number, self._waiting, self._began, self._notes = self._number, None, time.perf_counter(), None
        self._show(LookupState(number, READING))
        self._run(lambda: self._after_reading(number, window))

    def choose(self, number: int, choice: str) -> None:
        """The user's choice for lookup number: hide, send, translate anyway, an answer to the copy offer, or cancel."""
        with self._lock:
            waiting = self._waiting if number == self._number else None
            self._waiting = None if waiting else self._waiting
        if waiting is None or choice == CANCEL:
            return
        if waiting.kind == PRIVATE:
            sent, originals = hide(waiting.text, list(waiting.private)) if choice == HIDE else (waiting.text, [])
            self._check_length(number, waiting.text, sent, tuple(originals))
        elif waiting.kind == TOO_LONG and choice == TRANSLATE_ANYWAY:
            self._send(number, waiting.text, waiting.sent, waiting.originals)
        elif waiting.kind == ASK_COPY:  # only Always changes the setting: Ask first asks every time
            if choice == COPY_ALWAYS:
                self._remember("lookups", "copy_to_read", "yes")
            if choice in (COPY_YES, COPY_ALWAYS):
                self._say(LookupState(number, COPYING))
                self._run(lambda: self._copy_and_check(number, waiting.window))
            else:
                self._say(LookupState(number, UNREADABLE))

    def close(self) -> None:
        """Stop the lookup translator and the keep-warm thread; any late answer is dropped."""
        self._closed.set()
        with self._lock:
            self._number += 1  # any late answer is dropped
            translator, self._translator = self._translator, None
        if translator is not None:
            translator.stop()
        if self._pool is not None:
            self._pool.shutdown(wait=False, cancel_futures=True)

    def _say(self, state: LookupState) -> bool:
        """Shows state if its lookup is still the newest; says whether it did."""
        with self._lock:
            current, notes = state.number == self._number, self._notes
        if current:
            self._show(replace(state, copy=notes) if notes else state)
        return current

    def _wait_for_choice(self, number: int, waiting: _Waiting) -> bool:
        with self._lock:
            if number != self._number:
                return False
            self._waiting = waiting
            return True

    def _after_reading(self, number: int, window: int) -> None:
        began = time.perf_counter()
        reading = self._read()
        log_event("lookup_read", outcome=reading.outcome, program=reading.program, ms=_ms_since(began))
        if reading.outcome == selection.NOTHING_SELECTED:
            self._say(LookupState(number, NOTHING_SELECTED))
        elif reading.outcome == selection.READ:
            self._check_private(number, reading.text)
        elif not window or not self._may_copy(window):
            self._say(LookupState(number, UNREADABLE))
        elif (choice := self._settings["lookups"]["copy_to_read"]) == "yes":
            self._copy_and_check(number, window)
        elif choice == "ask":
            history_on, cloud_sync_on = self._clipboard_state()
            if self._wait_for_choice(number, _Waiting(ASK_COPY, "", window=window)):
                self._say(LookupState(number, ASK_COPY, history_on=history_on, cloud_sync_on=cloud_sync_on))
        else:
            self._say(LookupState(number, UNREADABLE))

    def _copy_and_check(self, number: int, window: int) -> None:
        began = time.perf_counter()
        copied = self._copy(window)
        log_event("lookup_copied", outcome=copied.outcome, history=copied.history,
                  pushed_out=int(copied.pushed_out), ms=_ms_since(began))
        if copied.history:  # something was copied
            tell = copied.pushed_out and self._settings["lookups"]["tell_pushed_out"]
            with self._lock:
                if number == self._number:
                    self._notes = CopyNotes(copied.history, tell, copied.put_back)
        if copied.outcome == copying.COPIED:
            self._check_private(number, copied.text)
        else:
            self._say(LookupState(number, UNREADABLE))

    def _check_private(self, number: int, text: str) -> None:
        if parts := tuple(find_private(text)):
            if self._wait_for_choice(number, _Waiting(PRIVATE, text, private=parts)):
                self._say(LookupState(number, PRIVATE, text, private=parts))
        else:
            self._check_length(number, text, text, ())

    def _check_length(self, number: int, text: str, sent: str, originals: tuple[str, ...]) -> None:
        if len(sent) <= LIMIT:
            self._send(number, text, sent, originals)
            return
        translator = self._settings["translator"]
        provider = translator["provider"]
        paid = provider != MICROSOFT
        cost = lookup_cost(chosen_model(translator, provider), sent, prices_with(translator.get("prices", {}))) \
            if paid else None
        if self._wait_for_choice(number, _Waiting(TOO_LONG, text, sent, originals)):
            self._say(LookupState(number, TOO_LONG, text, paid=paid, cost=cost))

    def _send(self, number: int, text: str, sent: str, originals: tuple[str, ...]) -> None:
        translator, provider, problem = self._translator_now()
        if translator is None:
            self._say(LookupState(number, NO_TRANSLATOR, text, message=problem))
            return
        if self._usage.paused_until(provider.name):
            self._say(LookupState(number, PAUSED, text))
            return
        source, target = lookup_direction(sent, tuple(self._settings["language"]["pair"]), self._chinese)
        self._say(LookupState(number, TRANSLATING, text))
        sent_at = time.perf_counter()
        translator.translate_request(TranslationRequest(sent, source, target, lookup=True),
                                     lambda answer: self._answered(number, text, originals, provider, answer, sent_at))
        self._keep_warm_for_a_while()

    def _keep_warm_for_a_while(self) -> None:
        with self._lock:
            self._warm_until = time.perf_counter() + self._warm_for
            if self._warmer is None and not self._closed.is_set():
                self._warmer = threading.Thread(target=self._keep_warm, name="lookup-warm", daemon=True)
                self._warmer.start()

    def _keep_warm(self) -> None:
        while not self._closed.wait(self._warm_gap):
            with self._lock:
                provider = self._provider if time.perf_counter() < self._warm_until else None
            if (warm := getattr(provider, "warm", None)) is not None:
                began = time.perf_counter()
                try:
                    answered = warm(timeout=WARM_TIMEOUT_SECONDS)
                except Exception:  # e.g. a provider closed as the settings changed: it costs only speed
                    answered = False
                log_event("lookup_warmed", outcome="answered" if answered else "failed", provider=provider.name,
                          ms=_ms_since(began), **_connections(provider))

    def _answered(self, number: int, text: str, originals: tuple[str, ...], provider, answer: str | None,
                  sent_at: float) -> None:
        with self._lock:
            since_hotkey = _ms_since(self._began) if number == self._number else -1
        if answer is None:
            kind = PAUSED if self._usage.paused_until(provider.name) else NOT_TRANSLATED
        else:
            kind = TRANSLATED
        log_event("lookup_answered", outcome=kind, provider=provider.name, ms=_ms_since(sent_at),
                  since_hotkey_ms=since_hotkey, **_connections(provider))
        if answer is None:
            self._say(LookupState(number, kind, text))
            return
        translation, lost = put_back(answer, list(originals))
        if self._say(LookupState(number, TRANSLATED, text, translation, lost=tuple(lost))) \
                and self._settings["lookups"]["save"]:
            folder = self._settings["save_folder"]["path"]
            self._run(lambda: self._save_lookup(resolve(folder), text, translation, originals))

    def _translator_now(self):
        """(translator, provider, problem): built from the settings as they are now, again if they changed."""
        began = time.perf_counter()
        key = self._key_of(self._settings["translator"]["provider"]) or ""
        key_ms = _ms_since(began)
        wanted = json.dumps([self._settings["translator"], self._settings["language"]["pair"],
                             hashlib.sha256(key.encode("utf-8")).hexdigest()], sort_keys=True)
        with self._lock:
            if wanted != self._built_for:
                if self._translator is not None:
                    self._translator.stop()
                self._translator = None
                self._provider, self._problem = self._provider_for(self._settings["translator"])
                if self._provider is not None:
                    self._translator = Translator(self._provider, tuple(self._settings["language"]["pair"]), workers=1,
                                                  usage=self._usage, notify=self._notify)
                    self._translator.start()
                    log_event("lookup_translator_built", provider=self._provider.name, key_ms=key_ms,
                              ms=_ms_since(began))
                self._built_for = wanted
            return self._translator, self._provider, self._problem


def _ms_since(began: float) -> int:
    return round((time.perf_counter() - began) * 1000)


def _connections(provider) -> dict[str, int]:
    """The connections a provider has opened so far, for the log; nothing from one that does not count them."""
    count = getattr(provider, "connections", None)
    return {} if count is None else {"connections": count}
