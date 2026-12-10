"""A live session from the command line, and the M3 gate's devices-untouched check."""

import copy
import sys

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
    plans = plans_from(settings, FakeHost(), {PC_AUDIO: "pc engine", MICROPHONE: "mic engine"})
    assert [(plan.source, plan.open_device, plan.make_engine(), plan.input_channel) for plan in plans] == [
        (PC_AUDIO, (LOOPBACK, ""), "pc engine", "input1"),
        (MICROPHONE, (INPUT, "Headset Microphone (USB)"), "mic engine", INPUT_2),
    ]
    settings["sources"]["pc_audio"] = False
    assert [plan.source for plan in plans_from(settings, FakeHost(), {})] == [MICROPHONE]


def test_the_echo_guard_takes_the_contracts_values_or_is_off():
    settings = copy.deepcopy(load_defaults())
    assert echo_guard_from(settings) == EchoGuardSettings(0.8, 5.0, 4)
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
