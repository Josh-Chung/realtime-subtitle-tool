"""Sessions, from Start to Stop (SE1-SE3; the M3 gate's session checks)."""

import queue
import threading
import time

import numpy as np
import pytest

from realtime_subtitles.audio.devices import LOOPBACK, AudioDevice
from realtime_subtitles.pipeline.coordinator import NOT_TRANSLATED, TRANSLATED, Translation
from realtime_subtitles.pipeline.session import (
    STOP_WAIT_SECONDS, SavingEnded, Session, SessionStarted, SessionStopped, SourceSwitched, StreamPlan, on_launch,
)
from realtime_subtitles.recognition.engine import FINAL, MICROPHONE, PARTIAL, PC_AUDIO, RecognitionEvent

RATE = 16000


class QuietLoopback:
    """An open loopback device with nothing playing: the watchdog feeds silence."""

    def __init__(self):
        self.device = AudioDevice("Test speakers", LOOPBACK, 2, RATE, True, 0)
        self.closed = False

    def read_ready(self):
        return np.zeros(0, np.float32)

    def close(self):
        self.closed = True


class Devices:
    """Opens a new QuietLoopback each time, and remembers them all."""

    def __init__(self):
        self.opened = []

    def __call__(self):
        self.opened.append(QuietLoopback())
        return self.opened[-1]


class ClockEngine:
    """Hears the session's audio; its open sentence ends where the audio ends."""

    def __init__(self, source=PC_AUDIO, first_final=""):
        self.source, self.seen, self.first_final = source, 0, first_final

    def accept(self, samples):
        self.seen += samples.size
        if self.first_final:
            text, self.first_final = self.first_final, ""
            return [RecognitionEvent(FINAL, text, self.source, 0.0, self.seen / RATE, "zh")]
        return []

    def finish(self):
        return [RecognitionEvent(FINAL, "这是最后一句话", self.source, 0.0, self.seen / RATE, "zh")]


class BrokenEngine:
    def accept(self, samples):
        raise RuntimeError("model failed")

    def finish(self):
        return []


class FakeSink:
    def __init__(self):
        self.lines, self.closes = [], 0

    def write(self, line):
        assert not self.closes, "written after it was closed"
        self.lines.append(line)

    def close(self):
        self.closes += 1


class FakeAudio(FakeSink):
    """Stands in for the audio file: it also hears the streams, on the session's clock (AF2-AF3)."""

    def __init__(self):
        super().__init__()
        self.started_at, self.pieces, self.closed_at = None, [], None

    def start(self, session_start):
        self.started_at = session_start

    def add(self, source, position, samples):
        self.pieces.append((source, position, samples.size))

    def write(self, line):
        self.lines.append(line)  # the real one ignores lines; closing twice is allowed

    def close(self):
        super().close()
        self.closed_at = self.closed_at or time.monotonic()


class Switches:
    """The saving switches, read by the session at Start (SE2)."""

    def __init__(self, **on):
        self.on, self.opened = dict(on), []

    def __call__(self):
        sinks = {name: FakeAudio() if name == "audio" else FakeSink() for name, on in self.on.items() if on}
        self.opened.append(sinks)
        return sinks


def pc_session(switches, devices=None, engine=None, **options) -> Session:
    devices = devices or Devices()
    return Session([StreamPlan(PC_AUDIO, devices, lambda: engine or ClockEngine())], queue.Queue(), switches, **options)


def run(session: Session, seconds: float) -> None:
    session.start()
    time.sleep(seconds)
    session.stop()


def test_each_session_opens_new_files_and_its_times_begin_at_zero():
    switches, devices = Switches(transcript=True), Devices()
    for _ in range(2):
        run(pc_session(switches, devices), 0.6)
        time.sleep(0.4)  # between sessions: must not count in the next one's times
    first, second = (sinks["transcript"] for sinks in switches.opened)
    assert first is not second
    for sink in (first, second):
        assert [line.final.text for line in sink.lines] == ["这是最后一句话"]  # Stop closed the open sentence
        assert sink.lines[0].final.end == pytest.approx(0.6, abs=0.25)
        assert sink.closes == 1
    assert len(devices.opened) == 2 and all(device.closed for device in devices.opened)  # no device held


def test_stop_waits_at_most_5_seconds_for_translations_then_marks_the_rest_not_translated():
    assert STOP_WAIT_SECONDS == 5.0

    def translate(line, reply):
        if line.number == 1:  # answers after a second; the open sentence's line never gets an answer
            threading.Timer(1.0, reply, [Translation(1, "The first sentence")]).start()

    switches = Switches(transcript=True)
    session = pc_session(switches, engine=ClockEngine(first_final="第一句话"), translate=translate)
    session.start()
    time.sleep(0.8)
    started = time.monotonic()
    session.stop()
    took = time.monotonic() - started
    sink = switches.opened[0]["transcript"]
    assert [(line.number, line.status) for line in sink.lines] == [(1, TRANSLATED), (2, NOT_TRANSLATED)]
    assert sink.lines[0].translation == "The first sentence"
    assert 4.5 < took < 6.5 and sink.closes == 1


def test_a_saving_switch_turned_on_mid_session_applies_from_the_next_session():
    switches = Switches(transcript=False)
    session = pc_session(switches)
    session.start()
    switches.on["transcript"] = True
    time.sleep(0.2)
    session.stop()
    run(pc_session(switches), 0.2)
    assert switches.opened[0] == {} and list(switches.opened[1]) == ["transcript"]


def test_switching_saving_off_mid_session_closes_that_file_at_once_and_the_session_goes_on():
    switches = Switches(transcript=True, audio=True)
    session = pc_session(switches, engine=ClockEngine(first_final="第一句话"))
    session.start()
    time.sleep(0.8)  # the first line is saved by now
    started = time.monotonic()
    session.saving_off("transcript")
    assert time.monotonic() - started < 0.2
    transcript, audio = switches.opened[0]["transcript"], switches.opened[0]["audio"]
    assert transcript.closes == 1 and [line.number for line in transcript.lines] == [1]
    assert audio.closes == 0  # the other file goes on
    session.stop()
    assert transcript.closes == 1  # closed once, so the file stays valid
    assert [line.number for line in audio.lines] == [1, 2] and audio.closes >= 1


def test_one_failing_stream_never_stops_the_other():
    switches = Switches(transcript=True)
    plans = [StreamPlan(PC_AUDIO, Devices(), BrokenEngine), StreamPlan(MICROPHONE, Devices(), lambda: ClockEngine(MICROPHONE))]
    ui = queue.Queue()
    session = Session(plans, ui, switches)
    run(session, 0.8)
    assert [line.final.source for line in switches.opened[0]["transcript"].lines] == [MICROPHONE]
    notices = []
    while not ui.empty():
        notices.append(ui.get())
    assert any(getattr(item, "message", "") == "PC audio stopped: recognition failed" for item in notices)


def test_with_start_at_launch_off_launching_opens_no_device():
    started = []
    on_launch(False, lambda: started.append(True))
    assert started == []
    on_launch(True, lambda: started.append(True))
    assert started == [True]


class EchoEngine(ClockEngine):
    """Both sources hear the same sentence, as with speakers on."""

    def finish(self):
        return [RecognitionEvent(FINAL, "我们今天讨论一下这个项目的进度", self.source, 0.0, self.seen / RATE, "zh")]


def test_the_session_counts_the_echoes_it_dropped():
    plans = [StreamPlan(PC_AUDIO, Devices(), lambda: EchoEngine(PC_AUDIO))]
    session = Session(plans, queue.Queue(), Switches())
    run(session, 0.3)
    assert session.echoes_dropped == 0
    plans.append(StreamPlan(MICROPHONE, Devices(), lambda: EchoEngine(MICROPHONE)))
    session = Session(plans, queue.Queue(), Switches())
    run(session, 0.3)
    assert session.echoes_dropped == 1


class PartialEngine(ClockEngine):
    """Keeps a sentence open, and has nothing left to say when it stops."""

    def accept(self, samples):
        self.seen += samples.size
        return [RecognitionEvent(PARTIAL, "我觉得", self.source, 0.0, self.seen / RATE, "zh")]

    def finish(self):
        return []


class LaterEngine(ClockEngine):
    """Its first line comes with its second chunk and starts a moment in: after the other source's sentence opened."""

    def accept(self, samples):
        self.seen += samples.size
        if self.first_final and self.seen > samples.size:
            text, self.first_final = self.first_final, ""
            return [RecognitionEvent(FINAL, text, self.source, 0.3, self.seen / RATE, "zh")]
        return []


def test_a_source_switched_off_mid_session_lets_go_of_its_device_at_once_and_the_other_goes_on():
    switches, pc_devices, mic_devices = Switches(transcript=True), Devices(), Devices()
    plans = [StreamPlan(PC_AUDIO, pc_devices, lambda: ClockEngine(PC_AUDIO)),
             StreamPlan(MICROPHONE, mic_devices, lambda: ClockEngine(MICROPHONE))]
    session = Session(plans, queue.Queue(), switches)
    session.start()
    time.sleep(0.6)
    session.stop_source(MICROPHONE)
    assert mic_devices.opened[0].closed and not pc_devices.opened[0].closed
    assert session.sources == [PC_AUDIO]
    time.sleep(0.3)
    session.stop()
    sink = switches.opened[0]["transcript"]
    assert sorted(line.final.source for line in sink.lines) == [MICROPHONE, PC_AUDIO]  # each closed sentence kept
    assert sink.closes == 1  # one session, one file


def test_a_source_switched_off_with_a_sentence_open_never_holds_the_other_sources_lines():
    switches = Switches(transcript=True)
    plans = [StreamPlan(PC_AUDIO, Devices(), lambda: PartialEngine(PC_AUDIO)),
             StreamPlan(MICROPHONE, Devices(), lambda: LaterEngine(MICROPHONE, first_final="第一句话"))]
    session = Session(plans, queue.Queue(), switches)
    session.start()
    time.sleep(1.4)  # the microphone's line (second chunk) waits for PC audio's sentence (open since its first)
    sink = switches.opened[0]["transcript"]
    assert sink.lines == []
    session.stop_source(PC_AUDIO)
    time.sleep(0.2)
    assert [line.final.text for line in sink.lines] == ["第一句话"]
    session.stop()


def test_a_source_switched_on_mid_session_joins_the_session_clock():
    switches, mic_devices = Switches(transcript=True), Devices()
    session = pc_session(switches, echo_guard=None)  # both fake engines end on the same sentence
    session.start()
    time.sleep(0.6)
    session.start_source(StreamPlan(MICROPHONE, mic_devices, lambda: ClockEngine(MICROPHONE)))
    assert session.sources == [PC_AUDIO, MICROPHONE] and len(mic_devices.opened) <= 1
    time.sleep(0.6)
    session.stop()
    lines = {line.final.source: line.final for line in switches.opened[0]["transcript"].lines}
    assert lines[MICROPHONE].end == pytest.approx(1.2, abs=0.3)  # on the session's clock, not its own
    assert lines[MICROPHONE].end - lines[MICROPHONE].start < 0.9  # it heard only the time since it joined
    assert mic_devices.opened[0].closed


def test_switching_on_a_source_already_on_changes_nothing():
    switches, devices = Switches(), Devices()
    session = pc_session(switches, devices)
    session.start()
    session.start_source(StreamPlan(PC_AUDIO, devices, ClockEngine))
    time.sleep(0.2)
    session.stop()
    assert len(devices.opened) == 1


class TwoSentenceEngine(ClockEngine):
    """Its one line, closed at Stop, holds two sentences."""

    def finish(self):
        return [RecognitionEvent(FINAL, "第一句。第二句。", self.source, 0.0, self.seen / RATE, "zh")]


@pytest.mark.parametrize("at_start, switched, expected", [
    (True, None, ["第一句。", "第二句。"]),
    (False, None, ["第一句。第二句。"]),
    (True, False, ["第一句。第二句。"]),  # switched during the session, before its line began
    (False, True, ["第一句。", "第二句。"]),
])
def test_one_sentence_per_line_is_read_at_start_and_a_switch_reaches_the_running_session(at_start, switched, expected):
    switches = Switches(transcript=True)
    session = pc_session(switches, engine=TwoSentenceEngine(), one_sentence=at_start)
    session.start()
    if switched is not None:
        session.set_one_sentence(switched)
    time.sleep(0.3)
    session.stop()
    assert [line.final.text for line in switches.opened[0]["transcript"].lines] == expected


def test_a_source_switched_on_mid_session_follows_the_switch_as_it_is_now():
    switches = Switches(transcript=True)
    session = pc_session(switches, echo_guard=None, one_sentence=True)
    session.start()
    session.set_one_sentence(False)
    session.start_source(StreamPlan(MICROPHONE, Devices(), lambda: TwoSentenceEngine(MICROPHONE)))
    time.sleep(0.3)
    session.stop()
    lines = [line.final.text for line in switches.opened[0]["transcript"].lines if line.final.source == MICROPHONE]
    assert lines == ["第一句。第二句。"]


def items_of(ui: queue.Queue) -> list:
    items = []
    while not ui.empty():
        items.append(ui.get())
    return items


def test_the_window_hears_a_session_begin_before_anything_of_it_and_end_after_everything():
    ui = queue.Queue()
    session = Session([StreamPlan(PC_AUDIO, Devices(), ClockEngine)], ui, Switches(transcript=True, audio=False))
    run(session, 0.3)
    items = items_of(ui)
    assert items[0] == SessionStarted(saving=("transcript",), sources=(PC_AUDIO,))
    assert items[-1] == SessionStopped() and items.count(SessionStopped()) == 1
    lines = [item.final.text for item in items[1:-1] if hasattr(item, "final")]
    assert lines == ["这是最后一句话"]  # Stop's final comes before the end


def test_the_window_hears_which_sources_listen_at_start_and_each_switch_while_the_session_runs():
    """The "off" marks (issue #1): each switch that changes something, in the session's span, and no other."""
    ui = queue.Queue()
    session = Session([StreamPlan(PC_AUDIO, Devices(), lambda: ClockEngine(PC_AUDIO))], ui, Switches())
    session.start()
    microphone = StreamPlan(MICROPHONE, Devices(), lambda: ClockEngine(MICROPHONE))
    session.start_source(microphone)
    session.start_source(microphone)  # already on
    session.stop_source(MICROPHONE)
    session.stop_source(MICROPHONE)  # already off
    session.stop()
    session.stop_source(PC_AUDIO)  # after Stop
    items = items_of(ui)
    assert items[0] == SessionStarted(saving=(), sources=(PC_AUDIO,))
    switched = [item for item in items if isinstance(item, SourceSwitched)]
    assert switched == [SourceSwitched(MICROPHONE, True), SourceSwitched(MICROPHONE, False)]
    assert items[-1] == SessionStopped()

def test_the_window_hears_that_a_file_switched_off_is_closed():
    ui, switches = queue.Queue(), Switches(transcript=True, audio=True)
    session = Session([StreamPlan(PC_AUDIO, Devices(), ClockEngine)], ui, switches)
    session.start()
    session.saving_off("audio")
    assert switches.opened[0]["audio"].closes == 1
    session.stop()
    items = items_of(ui)
    assert items.count(SavingEnded("audio")) == 1 and items.index(SavingEnded("audio")) < items.index(SessionStopped())


def test_the_session_hands_the_mute_option_to_its_coordinator(monkeypatch):
    from realtime_subtitles.pipeline import session as session_module

    seen, real = {}, session_module.Coordinator

    def recording(*args, **kwargs):
        seen.update(kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr(session_module, "Coordinator", recording)
    session = pc_session(Switches(), mute_microphone=True)
    session.start()
    session.stop()
    assert seen["mute_microphone"] is True


def test_the_audio_file_starts_on_the_session_clock_and_every_stream_hands_it_its_audio():
    switches = Switches(audio=True)
    session = pc_session(switches, echo_guard=None)
    before = time.monotonic()
    session.start()
    time.sleep(0.4)
    session.start_source(StreamPlan(MICROPHONE, Devices(), lambda: ClockEngine(MICROPHONE)))
    time.sleep(0.4)
    session.stop()
    audio = switches.opened[0]["audio"]
    assert before <= audio.started_at <= time.monotonic()
    pc = [position for source, position, _ in audio.pieces if source == PC_AUDIO]
    mic = [position for source, position, _ in audio.pieces if source == MICROPHONE]
    assert pc[0] == 0 and mic and mic[0] >= int(0.3 * RATE)  # the microphone joined at about 0.4 s


def test_stop_closes_the_audio_file_once_the_streams_stop_not_after_the_wait_for_translations():
    switches = Switches(audio=True)
    session = pc_session(switches, translate=lambda line, reply: None)  # no translation ever answers
    session.start()
    time.sleep(0.6)
    stopping = time.monotonic()
    session.stop()  # waits 5 s for the translations
    audio = switches.opened[0]["audio"]
    assert audio.closed_at - stopping < 1.0  # so the file's length is the session's, not 5 s more
