"""One source's live stream: a capture thread, its backlog, a recognizer thread.

Capture (CA1-CA5): open_device finds the device afresh each time and opens
it read-only; its frames become 16 kHz mono on the chosen input channel
(CA2). While a loopback device sends nothing (CA4), or no device is open at
all -- busy (CA3) or unplugged (CA5) -- silence keeps the stream on the
session clock, so the open sentence still closes and both sources share one
clock (SE2). A device that refuses to open, or fails while being read, is
tried again every few seconds; it never crashes the app. After Windows'
devices change (audio/host.py) the device is opened again at once, and a
missing one is looked for every quarter second, so it resumes within about
a second of returning. Every notice is logged, without text (B1).

Recognition: 480 ms chunks go to the engine (RE2). Lines are one sentence
each while that setting is on, and a switch applies at the end of the line in
progress (docs/one-sentence-per-line.md). Each line is cleaned of
stumble repeats and fillers while that setting is on, and a final left empty
is dropped (docs/repeated-word-cleanup.md). Past 3 seconds of backlog the
stream shows a falling-behind mark and drops partials until it catches up
(RE7). A failing recognizer stops its own stream only (CA1).

Everything leaves through one queue: RecognitionEvents and StreamNotices.
While audio saving is on, the session's audio file (output/audio_file.py)
gets the same 16 kHz audio the recognizer hears, silence included, each
piece at its place on the session's clock (AF2, AF3).
"""

import queue
import threading
import time
from dataclasses import dataclass, replace

import numpy as np

from realtime_subtitles.audio.capture import POLL_SECONDS
from realtime_subtitles.audio.convert import ALL_CHANNELS, INPUT_1, RECOGNIZER_RATE, Resampler, to_mono
from realtime_subtitles.audio.devices import LOOPBACK, DeviceMissing
from realtime_subtitles.audio.host import DevicesChanged
from realtime_subtitles.audio.watchdog import silence_frames_needed
from realtime_subtitles.infra.log import log_event
from realtime_subtitles.infra.wording import t
from realtime_subtitles.pipeline.sentence_lines import SentenceLines
from realtime_subtitles.pipeline.stumbles import remove_stumbles
from realtime_subtitles.recognition.backlog import AudioBacklog
from realtime_subtitles.recognition.engine import CHUNK_SECONDS, MICROPHONE, PARTIAL, PC_AUDIO, Engine, RecognitionEvent

RETRY_SECONDS = 3.0  # CA3: a busy device is tried again this often
# A missing device is only looked for in the host's list, so looking often costs nothing (CA5)
MISSING_RETRY_SECONDS = 0.25
TAKE_SECONDS = 0.1  # how long the recognizer waits for a chunk before looking up

# A stream's states and events, as the user sees them
LISTENING = "listening"
BUSY = "busy"
DISCONNECTED = "disconnected"
FALLING_BEHIND = "falling_behind"
CAUGHT_UP = "caught_up"
STOPPED = "stopped"

def source_label(source: str) -> str:
    """A source's name, in the interface's language (issue #5)."""
    return {PC_AUDIO: t("PC audio"), MICROPHONE: t("Microphone")}[source]


def stream_message(kind: str, source: str) -> str:
    """A stream notice's words, each a whole sentence so a translation may order it its own way (issue #5)."""
    name = source_label(source)
    return {
        LISTENING: t("{source} listening", source=name),
        BUSY: t("{source} in use by another program", source=name),
        DISCONNECTED: t("{source} disconnected", source=name),
        FALLING_BEHIND: t("{source} is falling behind", source=name),
        CAUGHT_UP: t("{source} has caught up", source=name),
        STOPPED: t("{source} stopped: recognition failed", source=name),
    }[kind]


@dataclass(frozen=True)
class StreamNotice:
    """A change in one stream's state, with the words the user sees."""

    source: str
    kind: str
    message: str


def _close_quietly(stream) -> None:
    try:
        stream.close()
    except OSError:  # an unplugged device may fail even to close
        pass


class StreamWorker:
    """Listens to one source from start() to stop()."""

    def __init__(self, source: str, open_device, engine: Engine, out: queue.Queue,
                 input_channel: str = INPUT_1, clean_up: bool = True, retry_seconds: float = RETRY_SECONDS, tap=None,
                 one_sentence: bool = True):
        self._source = source
        self._open_device = open_device  # () -> an open CaptureStream; raises DeviceMissing or OSError
        self._engine = SentenceLines(engine, one_sentence)  # one sentence per line (docs/one-sentence-per-line.md)
        self._out = out
        self._input_channel = input_channel
        self._clean_up = clean_up
        self._retry_seconds = retry_seconds
        self._tap = tap  # the session's audio file, or None: tap.add(source, position, samples)
        self._backlog = AudioBacklog(RECOGNIZER_RATE)
        self._stopping = threading.Event()
        self._threads: list[threading.Thread] = []
        self._state = ""
        self._session_start = 0.0
        self._joined_at = 0.0

    def start(self, session_start: float, joined_at: float = 0.0) -> None:
        """Start listening; times count from session_start, a time.monotonic() reading.

        A source switched on mid-session joins at joined_at seconds: its engine
        hears only what comes after, never silence for the time before, and its
        events are moved onto the session's clock."""
        self._session_start = session_start
        self._joined_at = joined_at
        self._threads = [
            threading.Thread(target=self._capture, name=f"capture-{self._source}", daemon=True),
            threading.Thread(target=self._recognize, name=f"recognize-{self._source}", daemon=True),
        ]
        for thread in self._threads:
            thread.start()

    def set_one_sentence(self, on: bool) -> None:
        """The user's switch, from any thread: it applies at the end of the line in progress."""
        self._engine.choose(on)

    def stop(self) -> None:
        """Release the device, recognize what is left, close the open sentence (SE3)."""
        self._stopping.set()
        for thread in self._threads:
            thread.join()

    def _notify(self, kind: str, **details) -> None:
        log_event(kind, self._source, **details)
        self._out.put(StreamNotice(self._source, kind, stream_message(kind, self._source)))

    def _set_state(self, kind: str, **details) -> None:
        if kind != self._state:
            self._state = kind
            self._notify(kind, **details)

    def _open(self, after_change: bool):
        try:
            stream = self._open_device()
        except DeviceMissing:
            self._set_state(DISCONNECTED)
            return None
        except OSError:  # held by another program, or its format changed under us
            self._set_state(BUSY)
            return None
        self._set_state(LISTENING, device=stream.device.display_name)
        if after_change:
            log_event("device_reopened", self._source, device=stream.device.display_name)
        return stream

    def _retry_delay(self) -> float:
        return MISSING_RETRY_SECONDS if self._state == DISCONNECTED else self._retry_seconds

    def _put(self, samples: np.ndarray, position: int) -> int:
        """Hand on audio that starts at position on the session's clock; returns how many samples."""
        self._backlog.put(samples)
        if self._tap is not None:
            self._tap.add(self._source, position, samples)
        return samples.size

    def _put_silence(self, count: int, position: int) -> int:
        return self._put(np.zeros(count, dtype=np.float32), position) if count > 0 else 0

    def _capture(self) -> None:
        written = round(self._joined_at * RECOGNIZER_RATE)  # 16 kHz samples, counted on the session's clock
        stream, resampler, retry_at = None, None, 0.0
        heard_at = 0.0  # session time of the device's last packet, for the watchdog (CA4)
        after_change = False  # Windows' devices changed since this stream last had its device
        try:
            while not self._stopping.is_set():
                elapsed = time.monotonic() - self._session_start
                if stream is None:
                    written += self._put_silence(round(elapsed * RECOGNIZER_RATE) - written, written)
                    if time.monotonic() >= retry_at:
                        stream = self._open(after_change)
                        if stream is not None:
                            resampler, after_change = Resampler(stream.device.sample_rate), False
                            continue
                        retry_at = time.monotonic() + self._retry_delay()
                    self._stopping.wait(POLL_SECONDS)
                    continue
                try:
                    frames = stream.read_ready()
                except DevicesChanged:  # the host restarted PortAudio: open the device again now
                    _close_quietly(stream)
                    stream, retry_at, after_change = None, 0.0, True
                    continue
                except OSError:
                    _close_quietly(stream)
                    stream = None
                    self._set_state(BUSY)
                    retry_at = time.monotonic() + self._retry_seconds
                    continue
                if frames.size:
                    heard_at = elapsed
                    choice = ALL_CHANNELS if stream.device.kind == LOOPBACK else self._input_channel
                    written += self._put(resampler.process(to_mono(frames, stream.device.channels, choice)), written)
                    continue
                if stream.device.kind == LOOPBACK:  # nothing plays: feed silence (CA4)
                    needed = silence_frames_needed(elapsed, written, RECOGNIZER_RATE, elapsed - heard_at)
                    written += self._put_silence(needed, written)
                self._stopping.wait(POLL_SECONDS)
        finally:
            if stream is not None:
                _close_quietly(stream)
            self._backlog.close()

    def _recognize(self) -> None:
        chunk = round(CHUNK_SECONDS * RECOGNIZER_RATE)
        behind = False
        try:
            while not self._backlog.drained:
                samples = self._backlog.take(chunk, timeout=TAKE_SECONDS)
                if samples is None:
                    continue
                if self._backlog.falling_behind != behind:
                    behind = not behind
                    self._notify(FALLING_BEHIND if behind else CAUGHT_UP)
                self._forward(self._engine.accept(samples), keep_partials=not behind)
            self._forward(self._engine.finish(), keep_partials=False)
        except Exception as error:  # the model failed: stop this stream, never the other (CA1)
            self._notify(STOPPED, error=type(error).__name__)
            self._stopping.set()

    def _forward(self, events: list[RecognitionEvent], keep_partials: bool) -> None:
        for event in events:
            if event.kind == PARTIAL and not keep_partials:
                continue
            text = remove_stumbles(event.text) if self._clean_up else event.text
            if text:
                if self._joined_at:
                    event = replace(event, start=event.start + self._joined_at, end=event.end + self._joined_at)
                self._out.put(event if text == event.text else replace(event, text=text))
