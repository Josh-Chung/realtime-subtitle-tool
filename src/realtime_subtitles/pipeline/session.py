"""A session: from Start to Stop (SE1-SE3).

Start reads the saving switches now and opens new files (SE2); every stream
gets a fresh engine and a clock that begins at zero. Turning a saving switch
on applies from the next session, so one session's files always share one
clock; switching one off closes that file at once. Stop closes each stream's
open sentence and releases its device, waits at most 5 seconds for pending
translations, keeps the rest marked "not translated" and closes the files
(SE3). A source switched off mid-session lets go of its device at once and
keeps its open sentence; one switched on joins the session's clock (DI4).
The audio file hears every stream from the capture threads, starts on the
session's clock, and closes as soon as the streams stop -- it waits for no
translation, so its length is the session's (AF2-AF3).

The coordinator runs on the session's own thread. The streams, the
translator and saving_off() reach it only through its inbox, so the files
are only ever touched from that one thread.
"""

import queue
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from realtime_subtitles.audio.convert import INPUT_1
from realtime_subtitles.output.audio_file import AUDIO
from realtime_subtitles.pipeline.coordinator import Coordinator, Line, SentenceClosed
from realtime_subtitles.pipeline.echo_guard import EchoGuardSettings
from realtime_subtitles.pipeline.stream_worker import StreamWorker

STOP_WAIT_SECONDS = 5.0  # SE3: the longest Stop waits for pending translations
SAVING_OFF_WAIT_SECONDS = 2.0  # a file is closed between two lines, so this is never reached in practice


@dataclass(frozen=True)
class StreamPlan:
    """One source to open at Start: how to open its device, and a fresh engine for it."""

    source: str
    open_device: Callable  # () -> an open CaptureStream; raises DeviceMissing or OSError
    make_engine: Callable  # () -> Engine, with its own decoding state
    input_channel: str = INPUT_1


@dataclass(frozen=True)
class _CloseSink:
    name: str
    done: threading.Event = field(default_factory=threading.Event)


@dataclass(frozen=True)
class SessionStarted:
    """On the UI queue before anything of the session: the window empties and shows what is saved (SE2)."""

    saving: tuple[str, ...] = ()  # the files this session writes: "transcript", "audio"
    sources: tuple[str, ...] = ()  # the sources listening from Start; the window marks the others off (issue #1)


@dataclass(frozen=True)
class SessionStopped:
    """On the UI queue after everything of the session, its last lines included (SE3)."""


@dataclass(frozen=True)
class SourceSwitched:
    """On the UI queue when the user starts or stops a source mid-session: its "off" mark comes or goes (issue #1)."""

    source: str
    on: bool


@dataclass(frozen=True)
class SavingEnded:
    """On the UI queue once a file switched off mid-session is closed: its mark goes (SE2)."""

    name: str


_STOP = object()


class Session:
    """One run from Start to Stop; a new Start makes a new Session."""

    def __init__(self, plans: list[StreamPlan], ui: queue.Queue, open_sinks: Callable,
                 translate: Callable | None = None, echo_guard: EchoGuardSettings | None = EchoGuardSettings(),
                 clean_up: bool = True, mute_microphone: bool = False, one_sentence: bool = True):
        self._plans = plans
        self._ui = ui
        self._open_sinks = open_sinks  # () -> {name: sink} for the saving switches that are on now
        self._translate = translate  # (Line, reply) -> None; reply(Translation) later, from any thread
        self._echo_guard = echo_guard
        self._clean_up = clean_up
        self._mute_microphone = mute_microphone  # CA6, off by default
        self._one_sentence = one_sentence  # one sentence per line; the user may switch it mid-session
        self._inbox: queue.Queue = queue.Queue()
        self._workers: dict[str, StreamWorker] = {}
        self._session_start = 0.0
        self._sink_names: list[str] = []
        self._audio = None  # the audio file while audio saving is on: it hears the streams themselves
        self._thread: threading.Thread | None = None
        self._coordinator: Coordinator | None = None

    @property
    def echoes_dropped(self) -> int:
        """Microphone finals the echo guard dropped so far (CA6)."""
        return self._coordinator.echoes_dropped if self._coordinator else 0

    def start(self) -> None:
        """Open the chosen sources and, if saving is on, new files (SE2)."""
        coordinator = self._coordinator = Coordinator(self._ui, self._send_for_translation if self._translate else None,
                                                      self._echo_guard, mute_microphone=self._mute_microphone)
        sinks = self._open_sinks()
        self._sink_names = list(sinks)
        self._audio = sinks.get(AUDIO)
        sources = tuple(plan.source for plan in self._plans)
        self._ui.put(SessionStarted(tuple(sinks), sources))  # one queue serves every session: this marks where this one begins
        for name, sink in sinks.items():
            coordinator.add_sink(name, sink)
        self._thread = threading.Thread(target=self._serve, args=(coordinator,), name="coordinator", daemon=True)
        self._thread.start()
        self._workers = {plan.source: self._worker(plan) for plan in self._plans}
        self._session_start = time.monotonic()  # after the engines exist, so every clock begins at zero together
        if self._audio is not None:
            self._audio.start(self._session_start)
        for worker in self._workers.values():
            worker.start(self._session_start)

    def _worker(self, plan: StreamPlan) -> StreamWorker:
        return StreamWorker(plan.source, plan.open_device, plan.make_engine(), self._inbox, plan.input_channel, self._clean_up,
                            tap=self._audio, one_sentence=self._one_sentence)

    @property
    def sources(self) -> list[str]:
        """The sources listening now."""
        return list(self._workers)

    def start_source(self, plan: StreamPlan) -> None:
        """A source switched on mid-session joins the session's clock now (DI4)."""
        if plan.source in self._workers or self._thread is None or not self._thread.is_alive():
            return
        worker = self._workers[plan.source] = self._worker(plan)
        worker.start(self._session_start, joined_at=time.monotonic() - self._session_start)
        self._ui.put(SourceSwitched(plan.source, True))

    def stop_source(self, source: str) -> None:
        """A source switched off mid-session: its device is let go now, its open sentence kept (DI4)."""
        if self._thread is None or not self._thread.is_alive():  # after Stop, nothing is listening to switch off
            return
        worker = self._workers.pop(source, None)
        if worker is None:
            return
        worker.stop()  # its open sentence becomes a final
        self._inbox.put(SentenceClosed(source))  # and if that final was empty, nothing waits for it
        self._ui.put(SourceSwitched(source, False))

    def set_one_sentence(self, on: bool) -> None:
        """The user's switch: each stream applies it at the end of its line in progress; a source joining later follows it."""
        self._one_sentence = on
        for worker in self._workers.values():
            worker.set_one_sentence(on)

    def saving_off(self, name: str) -> None:
        """Close that file now, where it stands; the session goes on without it (SE2)."""
        if self._thread is None or not self._thread.is_alive():
            return
        request = _CloseSink(name)
        self._inbox.put(request)
        request.done.wait(SAVING_OFF_WAIT_SECONDS)

    def stop(self) -> None:
        """End the session (SE3); returns once every device and file is closed."""
        for worker in self._workers.values():
            worker.stop()  # its open sentence becomes a final; its device is released
        if self._audio is not None:
            self._audio.close()  # closing again at the end, from the coordinator, does nothing
        if self._thread is not None:
            self._inbox.put(_STOP)
            self._thread.join()
            self._ui.put(SessionStopped())

    def _send_for_translation(self, line: Line) -> None:
        self._translate(line, self._inbox.put)

    def _serve(self, coordinator: Coordinator) -> None:
        while (item := self._inbox.get()) is not _STOP:
            self._handle(coordinator, item)
        deadline = time.monotonic() + STOP_WAIT_SECONDS
        while coordinator.pending() and (left := deadline - time.monotonic()) > 0:
            try:
                item = self._inbox.get(timeout=left)
            except queue.Empty:
                break
            self._handle(coordinator, item)
        coordinator.give_up_pending()
        for name in self._sink_names:
            if (sink := coordinator.remove_sink(name)) is not None:
                sink.close()

    def _handle(self, coordinator: Coordinator, item) -> None:
        if isinstance(item, _CloseSink):
            if (sink := coordinator.remove_sink(item.name)) is not None:
                sink.close()
                self._ui.put(SavingEnded(item.name))
            item.done.set()
        else:
            coordinator.handle(item)


def on_launch(start_at_launch: bool, start_session: Callable) -> None:
    """The app opens stopped, holding no device, unless "Start a session at launch" is on (SE1)."""
    if start_at_launch:
        start_session()
