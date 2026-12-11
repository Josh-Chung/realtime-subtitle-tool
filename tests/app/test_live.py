"""A live session from the command line, and the M3 gate's devices-untouched check."""

import copy
import sys
import time

import pytest

from realtime_subtitles.app.live import differences, echo_guard_from, plans_from, run_live
from realtime_subtitles.audio.convert import INPUT_2
from realtime_subtitles.audio.core_audio import AudioState, DeviceSettings
from realtime_subtitles.audio.devices import INPUT, LOOPBACK
from realtime_subtitles.infra.settings import load_defaults
from realtime_subtitles.pipeline.echo_guard import EchoGuardSettings
from realtime_subtitles.recognition.engine import MICROPHONE, PC_AUDIO


class FakeHost:
    def opener(self, kind, name=""):
        return (kind, name)


def test_the_settings_choose_the_streams_and_the_microphone():
    settings = copy.deepcopy(load_defaults())
    settings["microphone"].update(device="Headset Microphone (USB)", input_channel=INPUT_2)
    plans = plans_from(settings, FakeHost(), {PC_AUDIO: "pc engine", MICROPHONE: "mic engine"}.__getitem__)
    assert [(plan.source, plan.open_device, plan.make_engine(), plan.input_channel) for plan in plans] == [
        (PC_AUDIO, (LOOPBACK, ""), "pc engine", "input1"),
        (MICROPHONE, (INPUT, "Headset Microphone (USB)"), "mic engine", INPUT_2),
    ]
    settings["sources"]["pc_audio"] = False
    assert [plan.source for plan in plans_from(settings, FakeHost(), {}.__getitem__)] == [MICROPHONE]


def test_the_echo_guard_takes_the_contracts_values_or_is_off():
    settings = copy.deepcopy(load_defaults())
    assert echo_guard_from(settings) == EchoGuardSettings(0.6, 5.0, 4) == EchoGuardSettings()
    settings["echo_guard"]["enabled"] = False
    assert echo_guard_from(settings) is None


def state(volume=0.5, default="speakers", rate_bytes=b"\x01\x00\x02\x00\x80\xbb\x00\x00"):
    speakers = DeviceSettings("speakers", "Speakers (Interface)", "output", rate_bytes + bytes(10), volume, False)
    return AudioState((default, default, "mic", "mic"), (speakers,))


def test_an_unchanged_state_has_no_differences():
    assert differences(state(), state()) == []


def test_a_changed_volume_format_or_default_is_named():
    assert differences(state(), state(volume=0.7)) == ["Speakers (Interface): volume"]
    assert differences(state(), state(rate_bytes=b"\x01\x00\x02\x00\x44\xac\x00\x00")) == ["Speakers (Interface): format"]
    assert differences(state(), state(default="headphones")) == ["Windows' default devices"]


class SilentEngine:
    def accept(self, samples):
        return []

    def finish(self):
        return []


def real_devices_present() -> bool:
    if sys.platform != "win32":
        return False
    from realtime_subtitles.audio.devices import list_wasapi_devices

    kinds = {device.kind for device in list_wasapi_devices() if device.is_default}
    return {INPUT, LOOPBACK} <= kinds


@pytest.mark.skipif(not real_devices_present(), reason="needs this PC's default playback and recording devices")
def test_a_session_on_the_real_devices_leaves_them_as_it_found_them():
    seen = []
    report = run_live(3.0, load_defaults(), {PC_AUDIO: SilentEngine(), MICROPHONE: SilentEngine()}, show_text=False, out=seen.append)
    assert report.device_changes == 0, "a device changed during the test; run it again"
    assert report.changed == []
    assert "PC audio listening" in report.notices and "Microphone listening" in report.notices


# Translation in a live session (M4)

from dataclasses import replace

from realtime_subtitles.app import live
from realtime_subtitles.app.live import LiveReport, describe, show_item
from realtime_subtitles.pipeline.coordinator import NOT_TRANSLATED, TRANSLATED, Line
from realtime_subtitles.pipeline.stream_worker import LISTENING, StreamNotice
from realtime_subtitles.recognition.engine import FINAL, RecognitionEvent
from realtime_subtitles.translation.provider import ProviderReply
from realtime_subtitles.translation.quota import Usage
from realtime_subtitles.translation.translator import PAUSED, TranslationNotice


def a_line(number=1, text="hello there", source=MICROPHONE):
    return Line(number, RecognitionEvent(FINAL, text, source, 0.0, 1.0, ""))


def test_a_translated_line_shows_once_then_its_translation():
    report, seen = LiveReport(translating=True), []
    show_item(a_line(), report, True, seen.append)
    show_item(replace(a_line(), translation="你好", status=TRANSLATED), report, True, seen.append)
    show_item(a_line(2, "a second line"), report, True, seen.append)
    show_item(replace(a_line(2, "a second line"), status=NOT_TRANSLATED), report, True, seen.append)
    assert seen == ["[Mic] hello there", "      -> 你好", "[Mic] a second line", "      -> (not translated)"]
    assert (report.lines[MICROPHONE], report.translated, report.not_translated) == (2, 1, 1)


def test_without_a_translator_a_line_shows_once_with_no_mark():
    report, seen = LiveReport(), []
    show_item(replace(a_line(source=PC_AUDIO), status=NOT_TRANSLATED), report, True, seen.append)
    assert seen == ["[PC] hello there"] and report.lines[PC_AUDIO] == 1 and report.not_translated == 0


def test_no_text_shows_only_notices_and_counts():
    report, seen = LiveReport(translating=True), []
    show_item(a_line(), report, False, seen.append)
    show_item(replace(a_line(), translation="你好", status=TRANSLATED), report, False, seen.append)
    show_item(StreamNotice(MICROPHONE, LISTENING, "Microphone listening"), report, False, seen.append)
    show_item(TranslationNotice(PAUSED, "Translation is paused"), report, False, seen.append)
    assert seen == ["  (Microphone listening)", "  (Translation is paused)"]
    assert report.translated == 1 and report.notices == ["Microphone listening", "Translation is paused"]


def test_the_summary_counts_translations_when_translating(tmp_path):
    report = LiveReport(translating=True, translated=3, not_translated=1)
    report.lines[MICROPHONE] = 4
    assert "Translated 3 of 4 lines; 1 not translated." in describe(report, 5.0, tmp_path / "x.log")
    assert "Translated" not in describe(LiveReport(), 5.0, tmp_path / "x.log")


class EchoProvider:
    name, label = "stub", "Stub"

    def translate(self, request, timeout):
        return ProviderReply("好的", input_tokens=5, output_tokens=2)


class OneLineSession:
    """Stands in for the session: one final, handed to the translator as the coordinator would."""

    def __init__(self, plans, ui, open_sinks, translate=None, **options):
        self.ui, self.translate, self.echoes_dropped = ui, translate, 0

    def start(self):
        line = a_line()
        if self.translate is None:
            self.ui.put(replace(line, status=NOT_TRANSLATED))
            return
        self.ui.put(line)
        self.translate(line, lambda answer: self.ui.put(
            replace(line, translation=answer.text or "", status=TRANSLATED if answer.text else NOT_TRANSLATED)))

    def stop(self):
        pass


class Idle:
    def __init__(self, *args, **kwargs):
        pass

    def opener(self, kind, name=""):
        return None

    start = stop = close = restart = lambda self: None


@pytest.mark.parametrize("translating", [True, False])
def test_a_session_hands_its_finals_to_the_chosen_translator(monkeypatch, tmp_path, translating):
    for name, stand_in in (("Session", OneLineSession), ("AudioHost", Idle), ("DeviceMonitor", Idle)):
        monkeypatch.setattr(live, name, stand_in)
    monkeypatch.setattr(live, "run_on_com_thread", lambda read: AudioState((), ()))
    usage = Usage(tmp_path / "usage.json")
    seen = []
    report = run_live(0.5, load_defaults(), {}, True, seen.append,
                      provider=EchoProvider() if translating else None, usage=usage if translating else None)
    if translating:
        assert seen == ["[Mic] hello there", "      -> 好的"] and report.translated == 1
        assert usage.counts("stub")["input_tokens"] == 5
    else:
        assert seen == ["[Mic] hello there"] and report.translated == 0


def test_a_live_session_takes_its_echo_and_cleanup_options_from_the_settings(monkeypatch):
    import queue

    options = {}

    class Recorder:
        def __init__(self, plans, ui, open_sinks, translate=None, **given):
            options.update(given)

    for name, stand_in in (("Session", Recorder), ("AudioHost", Idle), ("DeviceMonitor", Idle)):
        monkeypatch.setattr(live, name, stand_in)
    settings = copy.deepcopy(load_defaults())
    settings["echo_guard"]["mute_microphone_while_pc_plays"] = True
    settings["cleanup"]["repeats_and_fillers"] = False
    live.LiveSession(settings, lambda source: None, queue.Queue())
    assert options["mute_microphone"] is True and options["clean_up"] is False


@pytest.mark.parametrize("on", [True, False])
def test_a_live_session_reads_one_sentence_per_line_at_start_and_passes_on_the_user_s_switch(monkeypatch, on):
    import queue

    options, switched = {}, []

    class Recorder:
        def __init__(self, plans, ui, open_sinks, translate=None, **given):
            options.update(given)

        def set_one_sentence(self, value):
            switched.append(value)

    for name, stand_in in (("Session", Recorder), ("AudioHost", Idle), ("DeviceMonitor", Idle)):
        monkeypatch.setattr(live, name, stand_in)
    settings = copy.deepcopy(load_defaults())
    settings["lines"]["one_sentence_per_line"] = on
    session = live.LiveSession(settings, lambda source: None, queue.Queue())
    session.set_one_sentence(not on)
    assert options["one_sentence"] is on and switched == [not on]


class PaidProvider(EchoProvider):
    name, label = "paid", "Paid"

    def translate(self, request, timeout):
        return ProviderReply("付费", input_tokens=5, output_tokens=2)


def test_the_user_s_switch_translates_the_next_line_with_the_new_provider_and_says_so(monkeypatch, tmp_path):
    import queue

    from realtime_subtitles.translation.translator import RESUMED, TranslationNotice

    for name, stand_in in (("Session", OneLineSession), ("AudioHost", Idle), ("DeviceMonitor", Idle)):
        monkeypatch.setattr(live, name, stand_in)
    ui = queue.Queue()
    session = live.LiveSession(load_defaults(), lambda source: None, ui, provider=EchoProvider(),
                               usage=Usage(tmp_path / "usage.json"))
    assert session.set_provider(PaidProvider())
    session.start()  # its one line is handed over now
    deadline = time.monotonic() + 3.0
    seen = []
    while time.monotonic() < deadline and not any(getattr(item, "status", "") == TRANSLATED for item in seen):
        try:
            seen.append(ui.get(timeout=0.05))
        except queue.Empty:
            pass
    session.stop()
    assert TranslationNotice(RESUMED, "Translation goes on with Paid.") in seen
    assert [item.translation for item in seen if getattr(item, "status", "") == TRANSLATED] == ["付费"]


def test_the_user_s_switch_is_logged_by_provider_name_only(monkeypatch, tmp_path):
    import queue

    from realtime_subtitles.infra import log

    for name, stand_in in (("Session", OneLineSession), ("AudioHost", Idle), ("DeviceMonitor", Idle)):
        monkeypatch.setattr(live, name, stand_in)
    path = log.start_log_file(tmp_path / "logs")
    try:
        live.LiveSession(load_defaults(), lambda source: None, queue.Queue(), provider=EchoProvider(),
                         usage=Usage(tmp_path / "usage.json")).set_provider(PaidProvider())
        for handler in log._logger.handlers:
            handler.flush()
        events = [line.split(" ", 2)[2] for line in path.read_text(encoding="utf-8").splitlines()]
    finally:
        log.stop_log_file()
    assert 'translation_switched provider="paid"' in events


def test_a_session_started_without_a_translator_cannot_switch_to_one(monkeypatch):
    import queue

    for name, stand_in in (("Session", OneLineSession), ("AudioHost", Idle), ("DeviceMonitor", Idle)):
        monkeypatch.setattr(live, name, stand_in)
    assert not live.LiveSession(load_defaults(), lambda source: None, queue.Queue()).set_provider(PaidProvider())
