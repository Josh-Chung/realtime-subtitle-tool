"""The settings window's Sources page: the two sources, the microphone and its input channel, and the echo options.

A source switched here acts as it does from the tray (DI4). The microphone
is chosen by name, never by number (CA1); a chosen one that is unplugged
stays chosen and says so, never swapped for another (CA5). The input channel
is offered for a multi-channel device only (CA2). The device list is read
when the page is first shown and on Refresh -- never at launch (SE1).
The device, the channel and the recognition options (the threads among
them, Settings Contract row 18) are read at Start, so a
change made during a session says it applies from the next session -- all
but one sentence per line, which a running session takes at the end of the
line in progress (Settings Contract row 17).
The level meter reads the chosen microphone while the page shows and no
session runs (ui/level_meter.py says why), so the gain knob can be set (CA2).
"""

from typing import Callable

from PySide6.QtWidgets import QCheckBox, QLabel, QPushButton

from realtime_subtitles.audio.convert import BOTH, INPUT_1, INPUT_2
from realtime_subtitles.audio.devices import INPUT, AudioDevice, find_device, list_wasapi_devices
from realtime_subtitles.infra.wording import t
from realtime_subtitles.recognition.engine import MICROPHONE, PC_AUDIO
from realtime_subtitles.ui.level_meter import HINTS, LevelBar, MicLevel
from realtime_subtitles.ui.settings_parts import Choice, HelpText, Page, WarningText, measure

NEXT_SESSION = "applies from the next session"
WAITS = f"This {NEXT_SESSION}: the running session keeps what it opened with."
SOURCES = {PC_AUDIO: "PC audio: everything the PC plays", MICROPHONE: "Microphone"}
CHANNELS = {INPUT_1: "Input 1", INPUT_2: "Input 2", BOTH: "Both, mixed"}
WINDOWS_DEFAULT = "Windows default"
NOT_CONNECTED = "{} (not connected)"
SOURCES_NOTE = "Either source can be switched off or on during a session; the other keeps running."
CHANNEL_NOTE = ("On an audio interface, pick the input your microphone is plugged into: mixing both halves the "
                "voice and adds the other input's noise.")
HEADPHONES_NOTE = ("With speakers, the microphone hears the PC audio again, so a line can show twice. The tool drops "
                   "most such echoes; headphones avoid them.")
LEVEL_PROMPT = "Speak to see your level."
METER_RESTS = "The level meter rests during a session and returns when it stops."
MUTE_NOTE = "Off by default: it would also hide you talking over a video."
CLEANUP_NOTE = "From both sources, before a line is shown, translated or saved."
ONE_SENTENCE_NOTE = ("Each line holds one sentence, and a long one is cut at a comma, so its translation comes sooner. "
                     "Better off for music: song lyrics get cut mid-phrase. A change applies at the end of the line in progress.")
THREADS = {2: "2 (the default)", 1: "1, for a slower PC"}
THREADS_NOTE = ("The processor threads speech recognition uses, shared by both sources. "
                "Test my PC finds out whether this PC needs 1.")
OPTIONS = (("microphone", "device"), ("microphone", "input_channel"),
           ("echo_guard", "mute_microphone_while_pc_plays"), ("cleanup", "repeats_and_fillers"), ("recognition", "threads"))


class SourcesPage(Page):
    @property
    def title(self) -> str:
        return t("Sources")

    def __init__(self, settings: dict, list_devices: Callable[[], list[AudioDevice]] = list_wasapi_devices, meter=None):
        super().__init__()
        self._values = {section: dict(settings[section]) for section in ("sources", "microphone", "echo_guard", "cleanup", "lines",
                                                                       "recognition")}
        self._list_devices = list_devices
        self._devices: list[AudioDevice] | None = None  # None until the page is first shown
        self._running = False
        self._started: tuple = ()
        self.meter = meter if meter is not None else MicLevel()

        self.group("Sources")
        self.source_boxes = {source: QCheckBox(label) for source, label in SOURCES.items()}
        for box in self.source_boxes.values():
            self.full_row(box)
        self.full_row(HelpText(SOURCES_NOTE))

        self.group("Microphone")
        self.device_box, self.refresh_button = Choice(), QPushButton("Refresh")
        self.row("Device", self.device_box, self.refresh_button)
        self.device_problem = WarningText()
        self.full_row(self.device_problem)
        self.channel_box = Choice()
        for channel, label in CHANNELS.items():
            self.channel_box.addItem(label, channel)
        self.row("Input", self.channel_box)
        self.full_row(HelpText(CHANNEL_NOTE))
        self.level_bar, self.level_hint = LevelBar(), QLabel(LEVEL_PROMPT)
        self.level_hint.setFixedWidth(measure())  # its own line: the longest hint never runs off the edge
        self.row("Level", self.level_bar)
        self.full_row(self.level_hint)
        self.meter_problem, self.meter_note = WarningText(), HelpText()
        self.full_row(self.meter_problem)
        self.full_row(self.meter_note)
        self.device_note = HelpText()
        self.full_row(self.device_note)
        self.headphones_note = HelpText(HEADPHONES_NOTE)
        self.full_row(self.headphones_note)

        self.group("Recognition")
        self.one_sentence_box = QCheckBox("One sentence per line")
        self.full_row(self.one_sentence_box)
        self.one_sentence_note = HelpText(ONE_SENTENCE_NOTE)
        self.full_row(self.one_sentence_note)
        self.mute_box = QCheckBox("Mute the microphone while PC audio plays")
        self.full_row(self.mute_box)
        self.full_row(HelpText(MUTE_NOTE))
        self.cleanup_box = QCheckBox("Remove stumbled repeats and filler sounds")
        self.full_row(self.cleanup_box)
        self.full_row(HelpText(CLEANUP_NOTE))
        self.threads_box = Choice()
        for threads, label in THREADS.items():
            self.threads_box.addItem(label, threads)
        self.row("Threads", self.threads_box)
        self.threads_note = HelpText(THREADS_NOTE)
        self.full_row(self.threads_note)
        self.options_note = HelpText()
        self.full_row(self.options_note)

        self._show()
        for source, box in self.source_boxes.items():
            box.toggled.connect(lambda on, source=source: self._set("sources", source, on))
        self.device_box.currentIndexChanged.connect(lambda index: self._set("microphone", "device", self.device_box.itemData(index)))
        self.channel_box.currentIndexChanged.connect(
            lambda index: self._set("microphone", "input_channel", self.channel_box.itemData(index)))
        self.refresh_button.clicked.connect(self.refresh_devices)
        self.mute_box.toggled.connect(lambda on: self._set("echo_guard", "mute_microphone_while_pc_plays", on))
        self.cleanup_box.toggled.connect(lambda on: self._set("cleanup", "repeats_and_fillers", on))
        self.one_sentence_box.toggled.connect(lambda on: self._set("lines", "one_sentence_per_line", on))
        self.threads_box.currentIndexChanged.connect(
            lambda index: self._set("recognition", "threads", self.threads_box.itemData(index)))
        self.meter.reading.connect(self._reading)
        self.meter.problem.connect(lambda text: self.meter_problem.say([text]))

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._devices is None:
            self.refresh_devices()
        self._run_meter()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.meter.stop()

    def _run_meter(self) -> None:
        """Read the chosen microphone while the page shows and no session runs; otherwise let it go."""
        if self.isVisible() and not self._running:
            self.meter_problem.say([])
            self.meter.start(self._values["microphone"]["device"], self._values["microphone"]["input_channel"])
        else:
            self.meter.stop()

    def _reading(self, level: float, hint: str) -> None:
        self.level_bar.set_level(level)
        self.level_hint.setText(HINTS[hint])

    def refresh_devices(self) -> None:
        """Ask Windows for the devices now; a failure is said, and the saved choice stays."""
        try:
            self._devices = list(self._list_devices())
            self.device_problem.say([])
        except Exception as error:  # the audio system can refuse in many ways; the page must still open
            self._devices = []
            self.device_problem.say([f"The device list could not be read: {error}"])
        self._show()

    def _set(self, section: str, key: str, value) -> None:
        self._values[section][key] = value
        self._show()
        if section == "microphone":
            self._run_meter()
        self.changed.emit(section, key, value)

    def reflect(self, section: str, key: str, value) -> None:
        if section in self._values:
            moved = self._values[section].get(key) != value
            self._values[section][key] = value
            self._show()
            if moved and section == "microphone":
                self._run_meter()

    def set_running(self, running: bool) -> None:
        self._running = running
        self._started = self._options()
        self._show()
        self.meter_note.say(METER_RESTS if running else "")
        self._run_meter()

    def _options(self) -> tuple:
        return tuple(self._values[section][key] for section, key in OPTIONS)

    def _show(self) -> None:
        """Every control shows the settings as they are now, without saying anything back."""
        controls = (*self.source_boxes.values(), self.device_box, self.channel_box, self.mute_box, self.cleanup_box,
                    self.one_sentence_box, self.threads_box)
        for control in controls:
            control.blockSignals(True)
        for source, box in self.source_boxes.items():
            box.setChecked(bool(self._values["sources"][source]))
        chosen = self._values["microphone"]["device"]
        self._fill_devices(chosen)
        self.channel_box.setCurrentIndex(max(0, self.channel_box.findData(self._values["microphone"]["input_channel"])))
        device = find_device(self._devices, INPUT, chosen) if self._devices else None
        self.channel_box.setEnabled(device is None or device.channels > 1)
        self.mute_box.setChecked(bool(self._values["echo_guard"]["mute_microphone_while_pc_plays"]))
        self.cleanup_box.setChecked(bool(self._values["cleanup"]["repeats_and_fillers"]))
        self.one_sentence_box.setChecked(bool(self._values["lines"]["one_sentence_per_line"]))
        self.threads_box.setCurrentIndex(max(0, self.threads_box.findData(self._values["recognition"]["threads"])))
        for control in controls:
            control.blockSignals(False)
        now, started = self._options(), self._started
        self.device_note.say(WAITS if self._running and now[:2] != started[:2] else "")
        self.options_note.say(WAITS if self._running and now[2:] != started[2:] else "")

    def _fill_devices(self, chosen: str) -> None:
        inputs = [device for device in self._devices or [] if device.kind == INPUT]
        default = next((device for device in inputs if device.is_default), None)
        self.device_box.clear()
        self.device_box.addItem(f"{WINDOWS_DEFAULT}: {default.display_name}" if default else WINDOWS_DEFAULT, "")
        for device in inputs:
            self.device_box.addItem(device.display_name, device.display_name)
        if chosen and self.device_box.findData(chosen) < 0:
            self.device_box.addItem(NOT_CONNECTED.format(chosen) if self._devices is not None else chosen, chosen)
        self.device_box.setCurrentIndex(self.device_box.findData(chosen))
