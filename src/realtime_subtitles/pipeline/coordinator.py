"""The coordinator: what is shown, translated and saved.

Both streams' events arrive here, in one thread. Partials are shown, never
translated or saved (TR1). A PC final, or a microphone final that passes the
echo guard (CA6), becomes a numbered line: shown at once, sent to the
translator, and handed to the file sinks once its translation has arrived or
failed -- in spoken order, so a line may wait for one spoken before it
(output/ordering.py, TF5). A stream that stops no longer holds lines back.
Stop gives up on translations still pending, which keeps their lines marked
"not translated", and hands every line left to the sinks (SE3).
"""

import queue
from collections import deque
from dataclasses import dataclass, replace

from realtime_subtitles.infra.log import log_event
from realtime_subtitles.output.ordering import SpokenOrder
from realtime_subtitles.pipeline.echo_guard import EchoGuardSettings, is_echo
from realtime_subtitles.pipeline.stream_worker import STOPPED, StreamNotice
from realtime_subtitles.recognition.engine import MICROPHONE, PARTIAL, PC_AUDIO, RecognitionEvent

PENDING = "pending"  # shown; its translation line shows "..." (TR8)
TRANSLATED = "translated"
NOT_TRANSLATED = "not_translated"  # failed, paused or given up: kept with a dim mark (TR8)

# PC finals kept for the echo guard: far more than its 5 s window, so a
# microphone stream running a little behind is still compared fairly
KEEP_PC_SECONDS = 60.0


@dataclass(frozen=True)
class Line:
    """One final as it is shown, translated and saved; number counts the session's lines."""

    number: int
    final: RecognitionEvent
    translation: str = ""
    status: str = PENDING


@dataclass(frozen=True)
class SentenceClosed:
    """The source's open sentence ended without a line: an echo dropped (CA6), or the source switched off (DI4).

    The coordinator sends it to the window, so the partial goes; the session sends it to the coordinator."""

    source: str


@dataclass(frozen=True)
class Translation:
    """The translator's answer for a line: its text, or None when it gave up (TR8)."""

    number: int
    text: str | None


class Coordinator:
    """Only the coordinator thread calls these methods."""

    def __init__(self, ui: queue.Queue, translate=None, echo_guard: EchoGuardSettings | None = EchoGuardSettings(),
                 mute_microphone: bool = False):
        self._ui = ui
        self._translate = translate  # (Line) -> None, queues it for the translator; None: no translator
        self._echo_guard = echo_guard  # None while the echo guard is off
        self._mute_microphone = mute_microphone  # CA6: microphone lines spoken over PC speech are dropped
        self._sinks: dict[str, object] = {}
        self._pc_finals: deque[RecognitionEvent] = deque()
        self._pc_open = ""
        self._pending: dict[int, Line] = {}
        self._order = SpokenOrder()
        self._count = 0
        self.echoes_dropped = 0
        self.microphone_muted = 0

    def add_sink(self, name: str, sink) -> None:
        """Start handing finished lines to sink.write(line)."""
        self._sinks[name] = sink

    def remove_sink(self, name: str):
        """Stop handing lines to this sink; return it for closing."""
        return self._sinks.pop(name, None)

    def handle(self, item) -> None:
        """One item from the streams or the translator."""
        if isinstance(item, StreamNotice):
            self._ui.put(item)
            if item.kind == STOPPED:  # its open sentence will never close
                self._order.sentence_closed(item.source)
                if item.source == PC_AUDIO:
                    self._pc_open = ""
                self._save_ready()
        elif isinstance(item, SentenceClosed):  # a source switched off: its sentence will never close by itself
            self._order.sentence_closed(item.source)
            if item.source == PC_AUDIO:
                self._pc_open = ""
            self._ui.put(item)
            self._save_ready()
        elif isinstance(item, Translation):
            line = self._pending.pop(item.number, None)
            if line is not None:  # None: already given up at Stop
                self._finish(replace(line, translation=item.text or "", status=TRANSLATED if item.text else NOT_TRANSLATED))
        elif item.kind == PARTIAL:
            if item.source == PC_AUDIO:
                self._pc_open = item.text
            self._order.sentence_open(item.source, item.start)
            if not (self._mute_microphone and item.source == MICROPHONE and self._pc_open):
                self._ui.put(item)
        else:
            self._final(item)

    def _pc_heard(self, final: RecognitionEvent) -> bool:
        """PC speech while this line was spoken: an open PC sentence, or a PC line overlapping it in time."""
        return bool(self._pc_open) or any(pc.start < final.end and pc.end > final.start for pc in self._pc_finals)

    def _close_without_line(self, source: str) -> None:
        self._ui.put(SentenceClosed(source))  # its partial leaves the window
        self._save_ready()

    def pending(self) -> int:
        """Lines still waiting for their translation."""
        return len(self._pending)

    def give_up_pending(self) -> None:
        """Stop: every line still waiting keeps its "not translated" mark, and is saved (SE3)."""
        for number in sorted(self._pending):
            self._finish(replace(self._pending.pop(number), status=NOT_TRANSLATED))
        self._save(self._order.take_all())

    def _final(self, final: RecognitionEvent) -> None:
        self._order.sentence_closed(final.source)
        if final.source == PC_AUDIO:
            self._pc_open = ""
            self._pc_finals.append(final)
            while self._pc_finals[0].end < final.end - KEEP_PC_SECONDS:
                self._pc_finals.popleft()
        elif self._mute_microphone and self._pc_heard(final):
            self.microphone_muted += 1  # never shown, translated or saved (CA6)
            self._close_without_line(final.source)
            return
        elif self._echo_guard and is_echo(final, list(self._pc_finals), self._pc_open, self._echo_guard):
            self.echoes_dropped += 1  # never shown, translated or saved
            log_event("echo_dropped", final.source)
            self._close_without_line(final.source)
            return
        self._count += 1
        line = Line(self._count, final)
        self._order.add(line)
        if self._translate is None:
            self._finish(replace(line, status=NOT_TRANSLATED))
            return
        self._pending[line.number] = line
        self._ui.put(line)
        self._translate(line)
        self._save_ready()  # its sentence closed: lines spoken before this one may go now

    def _finish(self, line: Line) -> None:
        self._ui.put(line)
        self._order.finish(line)
        self._save_ready()

    def _save_ready(self) -> None:
        self._save(self._order.take_ready())

    def _save(self, lines: list[Line]) -> None:
        for line in lines:
            for sink in self._sinks.values():
                sink.write(line)
