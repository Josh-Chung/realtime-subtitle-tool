"""One source's live stream (CA1-CA5, RE7; the M3 gate's worker checks)."""

import queue
import time
from collections import deque

import numpy as np
import pytest

from realtime_subtitles.audio.convert import BOTH, INPUT_1, INPUT_2
from realtime_subtitles.audio.devices import INPUT, LOOPBACK, AudioDevice, DeviceMissing
from realtime_subtitles.audio.host import DevicesChanged
from realtime_subtitles.infra import log
from realtime_subtitles.pipeline import stream_worker
from realtime_subtitles.pipeline.stream_worker import (
    BUSY, CAUGHT_UP, DISCONNECTED, FALLING_BEHIND, LISTENING, STOPPED, StreamNotice, StreamWorker,
)
from realtime_subtitles.recognition.engine import FINAL, MICROPHONE, PARTIAL, PC_AUDIO, RecognitionEvent

RATE = 16000
LEVEL = 0.5
# The engine's endpoint: sherpa-onnx's rule2_min_trailing_silence default
# (1.2 s, read from sherpa-onnx 2.0.4 on 2026-12-10)
ENDPOINT_SECONDS = 1.2


def device(kind=INPUT, channels=2) -> AudioDevice:
    return AudioDevice(name="Test device", kind=kind, channels=channels, sample_rate=RATE, is_default=True, index=0)


def voice_on_channel_1(seconds: float) -> np.ndarray:
    """Two-channel interleaved frames: a tone on channel 1, silence on channel 2."""
    tone = LEVEL * np.sin(2 * np.pi * 440 * np.arange(int(seconds * RATE)) / RATE).astype(np.float32)
    return np.column_stack([tone, np.zeros_like(tone)]).ravel()


class FakeStream:
    """A device that has these pieces ready, one per read, then nothing."""

    def __init__(self, device, pieces=(), fail_with=None):
        self.device, self._pieces, self.closed, self._fail_with = device, deque(pieces), False, fail_with

    def read_ready(self) -> np.ndarray:
        if self._fail_with is not None and not self._pieces:
            raise self._fail_with
        return self._pieces.popleft() if self._pieces else np.zeros(0, np.float32)

    def close(self) -> None:
        self.closed = True


class PlayingLoopback:
    """WASAPI loopback on the real clock: nothing while nothing plays, then
    the sound in 10 ms packets, each readable a little after it played."""

    PACKET = RATE // 100

    def __init__(self, quiet_seconds: float, playing_seconds: float, late_seconds: float = 0.03):
        self.device, self.closed = device(LOOPBACK, channels=1), False
        self._quiet, self._late, self._sound = quiet_seconds, late_seconds, int(playing_seconds * RATE)
        self._opened, self._given = None, 0

    def read_ready(self) -> np.ndarray:
        now = time.monotonic()
        self._opened = now if self._opened is None else self._opened
        played = int((now - self._opened - self._quiet - self._late) * RATE)
        ready = min(self._sound, max(0, played)) // self.PACKET * self.PACKET
        frames, self._given = np.full(ready - self._given, LEVEL, np.float32), ready
        return frames

    def close(self) -> None:
        self.closed = True


class Opener:
    """Opens the given streams in turn; an exception in the list is raised instead."""

    def __init__(self, *results):
        self.results, self.calls = list(results), 0

    def __call__(self):
        self.calls += 1
        result = self.results.pop(0) if len(self.results) > 1 else self.results[0]
        if isinstance(result, Exception):
            raise result
        return result


class RecordingEngine:
    def __init__(self, events=()):
        self.samples, self.finished, self._events = [], False, list(events)

    def accept(self, samples):
        self.samples.append(samples.copy())
        events, self._events = self._events, []
        return events

    def finish(self):
        self.finished = True
        return []

    def heard(self) -> np.ndarray:
        return np.concatenate(self.samples) if self.samples else np.zeros(0, np.float32)


class EndpointEngine:
    """Says "hello" while it hears sound; closes the sentence after ENDPOINT_SECONDS of silence."""

    def __init__(self):
        self.speaking, self.silence = False, 0

    def accept(self, samples):
        if np.abs(samples).max(initial=0) > 0:
            self.speaking, self.silence = True, 0
            return [RecognitionEvent(PARTIAL, "hello", PC_AUDIO, 0.0, 0.3, "en")]
        self.silence += samples.size
        if self.speaking and self.silence >= ENDPOINT_SECONDS * RATE:
            self.speaking = False
            return [RecognitionEvent(FINAL, "hello", PC_AUDIO, 0.0, 0.3, "en")]
        return []

    def finish(self):
        return []


def drain(out: queue.Queue) -> list:
    items = []
    while not out.empty():
        items.append(out.get())
    return items


def wait_for(out: queue.Queue, seen: list, test, timeout: float):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            item = out.get(timeout=0.02)
        except queue.Empty:
            continue
        seen.append(item)
        if test(item):
            return item
    return None


def run(worker: StreamWorker, seconds: float) -> None:
    worker.start(time.monotonic())
    time.sleep(seconds)
    worker.stop()


@pytest.mark.parametrize(("choice", "expected_peak"), [(INPUT_1, LEVEL), (INPUT_2, 0.0), (BOTH, LEVEL / 2)])
def test_the_chosen_input_channel_reaches_the_recognizer(choice, expected_peak):
    engine, out = RecordingEngine(), queue.Queue()
    stream = FakeStream(device(INPUT, channels=2), [voice_on_channel_1(1.0)])
    run(StreamWorker(MICROPHONE, Opener(stream), engine, out, input_channel=choice), 0.3)
    heard = engine.heard()
    assert heard.size >= RATE  # all of it, the last part at Stop
    assert np.abs(heard).max() == pytest.approx(expected_peak, abs=0.01)


def test_a_loopback_stream_that_stops_sending_still_closes_its_sentence():
    out, speech_seconds = queue.Queue(), 0.3
    stream = FakeStream(device(LOOPBACK), [voice_on_channel_1(speech_seconds)])
    worker = StreamWorker(PC_AUDIO, Opener(stream), EndpointEngine(), out)
    started = time.monotonic()
    worker.start(started)
    final = wait_for(out, [], lambda item: getattr(item, "kind", "") == FINAL, timeout=5.0)
    took = time.monotonic() - started
    worker.stop()
    assert final is not None, "the open sentence never closed: no silence was fed"
    # the sound, the watchdog's slack, the endpoint, one chunk, and room for a busy PC
    assert took < speech_seconds + 0.1 + ENDPOINT_SECONDS + 0.48 + 1.0


def test_a_line_leaves_the_stream_one_sentence_at_a_time():
    events = [RecognitionEvent(PARTIAL, "你好。我们", MICROPHONE, 0.0, 0.5, "zh")]
    out = queue.Queue()
    stream = FakeStream(device(INPUT, 1), [np.full(RATE, 0.1, np.float32)])
    run(StreamWorker(MICROPHONE, Opener(stream), RecordingEngine(events), out), 0.3)
    lines = [(item.kind, item.text) for item in drain(out) if isinstance(item, RecognitionEvent)]
    assert lines == [(FINAL, "你好。"), (PARTIAL, "我们")]  # docs/one-sentence-per-line.md


@pytest.mark.parametrize("switched_by", ["setting", "switch"])
def test_switched_off_a_line_leaves_the_stream_whole(switched_by):
    events = [RecognitionEvent(PARTIAL, "你好。我们", MICROPHONE, 0.0, 0.5, "zh")]
    out = queue.Queue()
    stream = FakeStream(device(INPUT, 1), [np.full(RATE, 0.1, np.float32)])
    worker = StreamWorker(MICROPHONE, Opener(stream), RecordingEngine(events), out, one_sentence=switched_by != "setting")
    if switched_by == "switch":
        worker.set_one_sentence(False)  # the user's switch (Settings Contract row 17)
    run(worker, 0.3)
    lines = [(item.kind, item.text) for item in drain(out) if isinstance(item, RecognitionEvent)]
    assert lines == [(PARTIAL, "你好。我们")]


@pytest.mark.parametrize("clean_up", [True, False])
def test_lines_are_cleaned_before_they_leave_the_stream_while_the_setting_is_on(clean_up):
    events = [RecognitionEvent(PARTIAL, "我很很", MICROPHONE, 0.0, 0.5, "zh"),
              RecognitionEvent(FINAL, "我很很忙", MICROPHONE, 0.0, 0.9, "zh")]
    out = queue.Queue()
    stream = FakeStream(device(INPUT, 1), [np.full(RATE, 0.1, np.float32)])
    run(StreamWorker(MICROPHONE, Opener(stream), RecordingEngine(events), out, clean_up=clean_up), 0.3)
    texts = [item.text for item in drain(out) if isinstance(item, RecognitionEvent)]
    assert texts == (["我很", "我很忙"] if clean_up else ["我很很", "我很很忙"])


def test_an_all_filler_final_never_leaves_the_stream():
    events = [RecognitionEvent(FINAL, "呃", MICROPHONE, 0.0, 0.4, "zh"),
              RecognitionEvent(FINAL, "我觉得可以", MICROPHONE, 0.5, 1.2, "zh")]
    out = queue.Queue()
    stream = FakeStream(device(INPUT, 1), [np.full(RATE, 0.1, np.float32)])
    run(StreamWorker(MICROPHONE, Opener(stream), RecordingEngine(events), out), 0.3)
    assert [item.text for item in drain(out) if isinstance(item, RecognitionEvent)] == ["我觉得可以"]


def test_a_busy_device_is_reported_and_retried_not_a_crash():
    out = queue.Queue()
    stream = FakeStream(device(INPUT, 1))
    opener = Opener(OSError(-9985, "Device unavailable"), OSError(-9985, "Device unavailable"), stream)
    run(StreamWorker(MICROPHONE, opener, RecordingEngine(), out, retry_seconds=0.05), 0.4)
    notices = [item for item in drain(out) if isinstance(item, StreamNotice)]
    assert notices[0] == StreamNotice(MICROPHONE, BUSY, "Microphone in use by another program")
    assert notices[1].kind == LISTENING
    assert opener.calls == 3
    assert stream.closed


def test_a_device_lost_while_reading_is_reported_and_reopened():
    out = queue.Queue()
    lost = FakeStream(device(INPUT, 1), [np.full(800, 0.1, np.float32)], fail_with=OSError(-9999, "Unanticipated host error"))
    again = FakeStream(device(INPUT, 1))
    run(StreamWorker(MICROPHONE, Opener(lost, again), RecordingEngine(), out, retry_seconds=0.05), 0.4)
    kinds = [item.kind for item in drain(out) if isinstance(item, StreamNotice)]
    assert kinds == [LISTENING, BUSY, LISTENING]
    assert lost.closed and again.closed


def test_an_unplugged_microphone_is_reported_and_resumes_when_it_returns():
    out = queue.Queue()
    stream = FakeStream(device(INPUT, 1))
    opener = Opener(DeviceMissing("Test device"), stream)
    run(StreamWorker(MICROPHONE, opener, RecordingEngine(), out, retry_seconds=0.05), 0.3)
    notices = [item for item in drain(out) if isinstance(item, StreamNotice)]
    assert notices[0] == StreamNotice(MICROPHONE, DISCONNECTED, "Microphone disconnected")
    assert notices[1].kind == LISTENING


def test_a_missing_device_keeps_the_stream_on_the_session_clock():
    engine, out = RecordingEngine(), queue.Queue()
    run(StreamWorker(MICROPHONE, Opener(DeviceMissing("Test device")), engine, out, retry_seconds=0.05), 0.6)
    assert engine.heard().size >= int(0.5 * RATE)  # silence stood in for the missing device
    assert not np.abs(engine.heard()).any()


class GapStream:
    """A device on the real clock: sound in 10 ms packets as session time passes, none at all from gap[0] to
    gap[1] seconds in. Through the gap a loopback stream reads empty (nothing plays) and a microphone fails
    to read (unplugged); a stream opened afterwards gives only what comes after it opened."""

    PACKET = RATE // 100

    def __init__(self, kind, session_start, gap):
        self.device, self.closed = device(kind, channels=1), False
        self._start, (self._gap_from, self._gap_to) = session_start, gap
        self._given = None  # samples of session time already handed on, or passed over in the gap
        self.resumed = None  # session time of the first sample after the gap, and when it was read

    def read_ready(self) -> np.ndarray:
        now = time.monotonic() - self._start
        due = int(now * RATE) // self.PACKET * self.PACKET
        if self._given is None or self._gap_from <= now < self._gap_to:
            self._given = due
            if self._gap_from <= now < self._gap_to and self.device.kind == INPUT:
                raise OSError(-9999, "Unanticipated host error")  # pulled out while being read
            return np.zeros(0, np.float32)
        if due > self._given and now >= self._gap_to and self.resumed is None:
            self.resumed = (self._given / RATE, now)
        frames, self._given = np.full(due - self._given, LEVEL, np.float32), max(due, self._given)
        return frames

    def close(self) -> None:
        self.closed = True


class Unplugged:
    """Opens a microphone that is pulled out at gap[0] seconds into the session and back at gap[1]."""

    def __init__(self, session_start, gap):
        self._start, self._gap, self.streams = session_start, gap, []

    def __call__(self):
        if self._gap[0] <= time.monotonic() - self._start < self._gap[1]:
            raise DeviceMissing("Test device")
        self.streams.append(GapStream(INPUT, self._start, self._gap))
        return self.streams[-1]


@pytest.mark.parametrize("source", [PC_AUDIO, MICROPHONE])
def test_after_a_10_second_gap_the_stream_s_time_at_capture_matches_the_session_s_within_50_ms(source):
    # PC audio: loopback silence, nothing played. Microphone: unplugged, then plugged back in.
    started, gap, tap = time.monotonic(), (0.3, 10.3), Tap()
    if source == PC_AUDIO:
        stream = GapStream(LOOPBACK, started, gap)
        streams, opener = [stream], Opener(stream)
    else:
        opener = Unplugged(started, gap)
        streams = opener.streams
    worker = StreamWorker(source, opener, RecordingEngine(), queue.Queue(), retry_seconds=0.05, tap=tap)
    worker.start(started)
    time.sleep(gap[1] + 0.6)
    worker.stop()
    resumed = [stream.resumed for stream in streams if stream.resumed is not None]
    assert resumed, "the sound after the gap was never read"
    sound_time, read_at = resumed[0]
    after = [(position, samples) for _, position, samples in tap.pieces if position >= gap[1] * RATE - RATE]
    position, samples = next((position, samples) for position, samples in after if samples.any())
    captured_at = (position + int(np.flatnonzero(samples)[0])) / RATE  # the stream's time for that sound
    assert abs(captured_at - sound_time) < 0.05, f"{captured_at:.3f} s on the stream, {sound_time:.3f} s in the session"
    assert tap.contiguous_from(0)


class SlowEngine(RecordingEngine):
    """Slower than the audio arrives: a partial every chunk, a final every fourth."""

    def accept(self, samples):
        super().accept(samples)
        time.sleep(0.02)
        n = len(self.samples)
        return [RecognitionEvent(FINAL if n % 4 == 0 else PARTIAL, f"line {n}", MICROPHONE, 0.0, 0.1, "en")]


def test_a_slow_recognizer_shows_the_mark_and_drops_partials_until_it_catches_up():
    out = queue.Queue()
    chunk = np.full(int(0.48 * RATE), 0.1, np.float32)
    stream = FakeStream(device(INPUT, 1), [chunk] * 13)  # about 6 s, ready faster than it is decoded
    run(StreamWorker(MICROPHONE, Opener(stream), SlowEngine(), out), 1.0)
    items = drain(out)
    kinds = [getattr(item, "kind", None) for item in items]
    assert FALLING_BEHIND in kinds and CAUGHT_UP in kinds
    behind = items[kinds.index(FALLING_BEHIND) + 1 : kinds.index(CAUGHT_UP)]
    assert [item.kind for item in behind if isinstance(item, RecognitionEvent)].count(PARTIAL) == 0
    assert any(isinstance(item, RecognitionEvent) and item.kind == FINAL for item in behind)
    notice = items[kinds.index(FALLING_BEHIND)]
    assert notice.message == "Microphone is falling behind"


class SlowSentencesEngine(RecordingEngine):
    """Slower than the audio arrives, and never closes a line itself: each chunk's partial adds a sentence."""

    def accept(self, samples):
        super().accept(samples)
        time.sleep(0.02)
        n = len(self.samples)
        text = "".join(f"第{i}句。" for i in range(1, n + 1))
        return [RecognitionEvent(PARTIAL, text, MICROPHONE, 0.0, n * 0.48, "zh")]


def test_a_stream_falling_behind_still_cuts_its_lines():
    out = queue.Queue()
    chunk = np.full(int(0.48 * RATE), 0.1, np.float32)
    stream = FakeStream(device(INPUT, 1), [chunk] * 13)  # about 6 s, ready faster than it is decoded
    run(StreamWorker(MICROPHONE, Opener(stream), SlowSentencesEngine(), out), 1.0)
    items = drain(out)
    kinds = [getattr(item, "kind", None) for item in items]
    assert FALLING_BEHIND in kinds and CAUGHT_UP in kinds
    behind = [item for item in items[kinds.index(FALLING_BEHIND) + 1 : kinds.index(CAUGHT_UP)]
              if isinstance(item, RecognitionEvent)]
    # The engine gives partials only, and those are dropped while behind (RE7): every final here is a cut (RE8)
    assert behind and all(item.kind == FINAL for item in behind)
    finals = [item.text for item in items if isinstance(item, RecognitionEvent) and item.kind == FINAL]
    assert finals == [f"第{i}句。" for i in range(1, len(finals) + 1)]  # one sentence each, none lost or doubled


class BrokenEngine(RecordingEngine):
    def accept(self, samples):
        raise RuntimeError("model failed")


def test_a_failing_recognizer_stops_only_its_own_stream_with_a_notice():
    out = queue.Queue()
    stream = FakeStream(device(INPUT, 1), [np.full(RATE, 0.1, np.float32)])
    run(StreamWorker(MICROPHONE, Opener(stream), BrokenEngine(), out), 0.3)
    notices = [item for item in drain(out) if isinstance(item, StreamNotice)]
    assert notices[-1].kind == STOPPED
    assert stream.closed


def test_stop_closes_the_open_sentence_and_the_device():
    engine, out = RecordingEngine(), queue.Queue()
    stream = FakeStream(device(INPUT, 1), [np.full(RATE // 10, 0.1, np.float32)])
    run(StreamWorker(MICROPHONE, Opener(stream), engine, out), 0.2)
    assert engine.finished and stream.closed


@pytest.fixture
def log_lines(tmp_path):
    path = log.start_log_file(tmp_path)

    def read():
        for handler in log._logger.handlers:
            handler.flush()
        return path.read_text(encoding="utf-8").splitlines()

    yield read
    log.stop_log_file()


def headphones() -> AudioDevice:
    return AudioDevice("Headphones (USB)", INPUT, 1, RATE, True, 5)


def test_after_a_device_change_the_stream_reopens_at_once_and_logs_the_device(log_lines):
    out = queue.Queue()
    before = FakeStream(device(INPUT, 1), [np.full(800, 0.1, np.float32)], fail_with=DevicesChanged("changed"))
    after = FakeStream(headphones())
    opener = Opener(before, after)
    run(StreamWorker(MICROPHONE, opener, RecordingEngine(), out, retry_seconds=10.0), 0.3)
    assert opener.calls == 2  # at once, not after the 10 s busy retry
    assert [item.kind for item in drain(out) if isinstance(item, StreamNotice)] == [LISTENING]
    assert any(line.endswith('device_reopened source=microphone device="Headphones (USB)"') for line in log_lines())


def test_a_device_gone_after_a_change_is_disconnected_and_resumes_within_a_second_of_returning():
    out = queue.Queue()
    before = FakeStream(device(INPUT, 1), [np.full(800, 0.1, np.float32)], fail_with=DevicesChanged("changed"))
    gone = DeviceMissing("Test device")
    opener = Opener(before, gone, gone, FakeStream(device(INPUT, 1)))
    started = time.monotonic()
    worker = StreamWorker(MICROPHONE, opener, RecordingEngine(), out, retry_seconds=10.0)
    worker.start(started)
    seen = []
    back = wait_for(out, seen, lambda item: [getattr(x, "kind", "") for x in seen].count(LISTENING) == 2, 3.0)
    took = time.monotonic() - started
    worker.stop()
    assert [item.kind for item in seen if isinstance(item, StreamNotice)] == [LISTENING, DISCONNECTED, LISTENING]
    assert back is not None and took < 1.0


def test_stream_notices_are_logged_without_any_text(log_lines):
    out = queue.Queue()
    opener = Opener(OSError(-9985, "Device unavailable"), FakeStream(device(INPUT, 1)))
    run(StreamWorker(MICROPHONE, opener, RecordingEngine(), out, retry_seconds=0.05), 0.3)
    events = [line.split(" ", 2)[2] for line in log_lines()]
    assert events[:2] == ["busy source=microphone", 'listening source=microphone device="Test device"']


def test_a_stream_that_joins_mid_session_hears_no_padding_and_its_times_are_on_the_session_clock():
    final = RecognitionEvent(FINAL, "hello", MICROPHONE, 0.2, 0.5, "en")
    engine, out = RecordingEngine([final]), queue.Queue()
    worker = StreamWorker(MICROPHONE, Opener(DeviceMissing("Test device")), engine, out, retry_seconds=0.05)
    worker.start(time.monotonic() - 30.0, joined_at=30.0)  # the session began half a minute ago
    time.sleep(0.6)
    worker.stop()
    assert engine.heard().size < int(1.5 * RATE)  # only the time since it joined, never the half minute before
    lines = [item for item in drain(out) if isinstance(item, RecognitionEvent)]
    assert [(line.start, line.end) for line in lines] == [(pytest.approx(30.2), pytest.approx(30.5))]


class Tap:
    """Stands in for the session's audio file (AF2-AF3)."""

    def __init__(self):
        self.pieces = []

    def add(self, source, position, samples):
        self.pieces.append((source, position, samples.copy()))

    def heard(self) -> np.ndarray:
        return np.concatenate([samples for _, _, samples in self.pieces])

    def contiguous_from(self, first: int) -> bool:
        expected = first
        for _, position, samples in self.pieces:
            if position != expected:
                return False
            expected += samples.size
        return True


def test_the_audio_file_gets_what_the_recognizer_hears_each_piece_at_its_place_on_the_session_clock():
    engine, out, tap = RecordingEngine(), queue.Queue(), Tap()
    stream = FakeStream(device(), [voice_on_channel_1(0.1), voice_on_channel_1(0.2)])
    run(StreamWorker(MICROPHONE, Opener(stream), engine, out, tap=tap), 0.3)
    assert {source for source, _, _ in tap.pieces} == {MICROPHONE} and tap.contiguous_from(0)
    assert np.array_equal(tap.heard(), engine.heard())


def test_pc_audio_that_starts_after_a_quiet_spell_reaches_the_audio_file_whole_with_no_gap_cut_in():
    tap, quiet_seconds = Tap(), 0.4
    stream = PlayingLoopback(quiet_seconds, playing_seconds=1.0)
    run(StreamWorker(PC_AUDIO, Opener(stream), RecordingEngine(), queue.Queue(), tap=tap), 1.8)
    sound = np.flatnonzero(tap.heard())
    assert sound.size == RATE  # all of it
    assert sound[-1] - sound[0] + 1 == sound.size, "silence was cut into the sound while it played"
    assert abs(sound[0] / RATE - quiet_seconds) < 0.1  # in its place on the session's clock (AF3)
    assert tap.contiguous_from(0)


def test_a_missing_device_gives_the_audio_file_silence_for_the_stretch():
    tap = Tap()
    run(StreamWorker(MICROPHONE, Opener(DeviceMissing("Test device")), RecordingEngine(), queue.Queue(),
                     retry_seconds=0.05, tap=tap), 0.6)
    assert tap.heard().size >= int(0.5 * RATE) and not tap.heard().any() and tap.contiguous_from(0)


def test_a_stream_that_joins_mid_session_gives_the_audio_file_its_audio_from_the_time_it_joined():
    tap = Tap()
    worker = StreamWorker(MICROPHONE, Opener(DeviceMissing("Test device")), RecordingEngine(), queue.Queue(),
                          retry_seconds=0.05, tap=tap)
    worker.start(time.monotonic() - 30.0, joined_at=30.0)
    time.sleep(0.3)
    worker.stop()
    assert tap.contiguous_from(30 * RATE)
