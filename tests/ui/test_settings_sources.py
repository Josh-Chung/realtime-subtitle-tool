"""The settings window's Sources page: the two sources (DI4), the microphone by name (CA1, CA5), its input
channel (CA2), the echo advice and options (CA6), and the cleanup switch."""

import copy

import pytest
from PySide6.QtCore import QObject, Signal

from realtime_subtitles.audio.devices import INPUT, LOOPBACK, AudioDevice
from realtime_subtitles.infra.settings import load_defaults
from realtime_subtitles.recognition.engine import MICROPHONE, PC_AUDIO
from realtime_subtitles.ui.settings_sources import SourcesPage

NEXT_SESSION = "applies from the next session"

HEADSET = AudioDevice("Headset Microphone", INPUT, 1, 48000, True, 3)
INTERFACE = AudioDevice("Analogue 1 + 2 (USB Interface)", INPUT, 2, 48000, False, 5)
SPEAKERS = AudioDevice("Speakers [Loopback]", LOOPBACK, 2, 48000, True, 7)


class FakeMeter(QObject):
    """Stands in for MicLevel: records what it was asked to read."""

    reading = Signal(float, str)
    problem = Signal(str)

    def __init__(self):
        super().__init__()
        self.calls = []

    def start(self, name, channel):
        self.calls.append(("start", name, channel))

    def stop(self):
        self.calls.append(("stop",))

    def running(self):
        """What it reads now: None when stopped."""
        state = None
        for call in self.calls:
            state = call[1:] if call[0] == "start" else None
        return state


@pytest.fixture
def make(qapp):
    made = []

    def make(device="", channel="input1", devices=(HEADSET, INTERFACE, SPEAKERS)):
        settings = copy.deepcopy(load_defaults())
        settings["microphone"].update(device=device, input_channel=channel)
        listed = []
        page = SourcesPage(settings, list_devices=lambda: listed.append(True) or list(devices), meter=FakeMeter())
        changes = []
        page.changed.connect(lambda *change: changes.append(change))
        page.changes, page.listed = changes, listed
        made.append(page)
        return page

    yield make
    for page in made:
        page.close()


def items(page):
    return [(page.device_box.itemText(i), page.device_box.itemData(i)) for i in range(page.device_box.count())]


def test_both_sources_are_switches_that_take_the_tray_s_path(make):
    page = make()
    assert page.source_boxes[PC_AUDIO].isChecked() and page.source_boxes[MICROPHONE].isChecked()
    page.source_boxes[MICROPHONE].setChecked(False)
    assert page.changes == [("sources", MICROPHONE, False)]


def test_the_device_list_waits_until_the_page_is_first_shown(make, qapp):
    page = make()
    assert page.listed == []  # the app opens without asking the audio system (SE1)
    page.show()
    qapp.processEvents()
    assert page.listed == [True]
    page.refresh_button.click()
    assert page.listed == [True, True]


def test_the_list_holds_windows_default_then_each_microphone_by_name_and_no_playback_device(make):
    page = make()
    page.refresh_devices()
    assert items(page) == [("Windows default: Headset Microphone", ""), ("Headset Microphone", "Headset Microphone"),
                           ("Analogue 1 + 2 (USB Interface)", "Analogue 1 + 2 (USB Interface)")]
    assert page.device_box.currentData() == ""


def test_choosing_a_microphone_saves_its_name_never_its_number(make):
    page = make()
    page.refresh_devices()
    page.device_box.setCurrentIndex(2)
    assert page.changes == [("microphone", "device", "Analogue 1 + 2 (USB Interface)")]


def test_a_chosen_microphone_that_is_gone_stays_chosen_and_says_so(make):
    page = make(device="Old USB Mic")
    page.refresh_devices()
    assert page.device_box.currentData() == "Old USB Mic"
    assert "not connected" in page.device_box.currentText() and page.changes == []


def test_the_input_channel_is_offered_only_for_a_multi_channel_device(make):
    page = make()
    page.refresh_devices()
    assert not page.channel_box.isEnabled()  # the headset has one channel
    page.device_box.setCurrentIndex(2)
    assert page.channel_box.isEnabled() and page.channel_box.currentData() == "input1"
    page.channel_box.setCurrentIndex(page.channel_box.findData("both"))
    assert page.changes[-1] == ("microphone", "input_channel", "both")


def test_a_device_or_channel_changed_mid_session_waits_for_the_next_session(make):
    page = make(device="Analogue 1 + 2 (USB Interface)")
    page.refresh_devices()
    page.set_running(True)
    assert page.device_note.isHidden()
    page.channel_box.setCurrentIndex(page.channel_box.findData("input2"))
    assert not page.device_note.isHidden() and NEXT_SESSION in page.device_note.text()
    page.set_running(False)
    assert page.device_note.isHidden()


def test_the_echo_advice_and_options_are_on_the_page(make):
    page = make()
    assert "headphones" in page.headphones_note.text()
    assert not page.mute_box.isChecked() and page.cleanup_box.isChecked()  # the Settings Contract's defaults
    page.mute_box.setChecked(True)
    page.cleanup_box.setChecked(False)
    assert page.changes == [("echo_guard", "mute_microphone_while_pc_plays", True), ("cleanup", "repeats_and_fillers", False)]


def test_one_sentence_per_line_is_on_the_page_with_its_music_note(make):
    page = make()
    assert page.one_sentence_box.isChecked()  # the Settings Contract's default (row 17)
    assert "music" in page.one_sentence_note.text()
    page.one_sentence_box.setChecked(False)
    assert page.changes == [("lines", "one_sentence_per_line", False)]


def test_one_sentence_per_line_switched_mid_session_applies_at_once_not_from_the_next_session(make):
    page = make()
    page.set_running(True)
    page.one_sentence_box.setChecked(False)
    assert page.options_note.isHidden()


def test_one_sentence_per_line_switched_in_the_tray_shows_here_without_being_sent_back(make):
    page = make()
    page.reflect("lines", "one_sentence_per_line", False)
    assert not page.one_sentence_box.isChecked() and page.changes == []


def test_recognition_threads_offer_2_or_1_with_2_by_default(make):
    page = make()
    assert [page.threads_box.itemData(i) for i in range(page.threads_box.count())] == [2, 1]
    assert page.threads_box.currentData() == 2  # the Settings Contract's default (row 18)
    assert "Test my PC" in page.threads_note.text()
    page.threads_box.setCurrentIndex(page.threads_box.findData(1))
    assert page.changes == [("recognition", "threads", 1)]


def test_recognition_threads_changed_mid_session_apply_from_the_next_session(make):
    page = make()
    page.set_running(True)
    page.threads_box.setCurrentIndex(page.threads_box.findData(1))
    assert not page.options_note.isHidden() and NEXT_SESSION in page.options_note.text()


def test_threads_chosen_by_test_my_pc_show_here_without_being_sent_back(make):
    page = make()
    page.reflect("recognition", "threads", 1)
    assert page.threads_box.currentData() == 1 and page.changes == []


def test_a_source_switched_in_the_tray_shows_here_without_being_sent_back(make):
    page = make()
    page.reflect("sources", PC_AUDIO, False)
    assert not page.source_boxes[PC_AUDIO].isChecked() and page.changes == []


def test_a_failed_device_list_is_said_and_keeps_the_saved_choice(make, qapp):
    page = make(device="Headset Microphone")

    def broken():
        raise OSError("audio service unavailable")

    page._list_devices = broken
    page.refresh_devices()
    assert page.device_box.currentData() == "Headset Microphone"
    assert not page.device_problem.isHidden() and "audio service unavailable" in page.device_problem.text()


def test_a_recognition_option_changed_mid_session_waits_for_the_next_session(make):
    page = make()
    page.set_running(True)
    page.cleanup_box.setChecked(False)
    assert not page.options_note.isHidden() and NEXT_SESSION in page.options_note.text() and page.device_note.isHidden()


def test_the_level_meter_reads_the_chosen_microphone_while_the_page_shows(make, qapp):
    page = make(device="Analogue 1 + 2 (USB Interface)", channel="input2")
    assert page.meter.running() is None  # nothing is opened at launch (SE1)
    page.show()
    qapp.processEvents()
    assert page.meter.running() == ("Analogue 1 + 2 (USB Interface)", "input2")
    page.channel_box.setCurrentIndex(page.channel_box.findData("both"))
    assert page.meter.running() == ("Analogue 1 + 2 (USB Interface)", "both")
    page.hide()
    assert page.meter.running() is None


def test_the_level_meter_rests_during_a_session_and_says_so(make, qapp):
    page = make()
    page.show()
    qapp.processEvents()
    page.set_running(True)
    assert page.meter.running() is None and not page.meter_note.isHidden()
    page.set_running(False)
    assert page.meter.running() == ("", "input1") and page.meter_note.isHidden()
    page.hide()


def test_a_reading_moves_the_bar_and_names_the_hint(make, qapp):
    page = make()
    page.meter.reading.emit(-12.0, "clipping")
    assert 0.79 < page.level_bar.fill() < 0.81 and "gain down" in page.level_hint.text()


def test_a_microphone_the_meter_cannot_read_is_said(make, qapp):
    page = make()
    page.meter.problem.emit("The microphone can't be read: the device is in use")
    assert not page.meter_problem.isHidden() and "in use" in page.meter_problem.text()
    page.show()
    qapp.processEvents()
    assert page.meter_problem.isHidden()  # each start tries afresh
    page.hide()


def test_the_longest_hint_fits_on_the_page(make, qapp):
    from PySide6.QtGui import QFontMetrics

    from realtime_subtitles.ui.level_meter import hints

    page = make()
    widest = max(QFontMetrics(page.level_hint.font()).horizontalAdvance(text) for text in hints().values())
    assert widest <= page.level_hint.width()
