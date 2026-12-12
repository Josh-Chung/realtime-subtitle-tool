"""The desktop app: the subtitle window, the tray, and the sessions behind them (M5).

Running the program with no command opens it. It starts stopped, holding no
device (SE1). The speech model loads on the first Start, on the session
thread, while the tray says so; every later session reuses it with fresh
decoders. Without its speech model, the app opens the first-run download
window at launch, and again at any Start (PK3). Settings are the user's own
file over the defaults, and every change is saved at once. Files open at Start only while their saving switch
is on (TF1, AF1, SE2), and one session's files share one name (SF1).
"""

import os
import queue
import sys
from datetime import datetime
from functools import cache, partial
from pathlib import Path

from realtime_subtitles.app.live import LiveSession
from realtime_subtitles.app.model_download import ModelNotReady, plan_download
from realtime_subtitles.app.translate import provider_for, usage_file
from realtime_subtitles.infra.settings import load_defaults
from realtime_subtitles.output.audio_file import AUDIO, AudioFile
from realtime_subtitles.output.save_folder import resolve, session_name
from realtime_subtitles.output.transcript import TranscriptFiles
from realtime_subtitles.recognition import models
from realtime_subtitles.recognition.sherpa_engine import EngineMaker
from realtime_subtitles.translation.quota import Usage

LOADING = "Loading the speech model; subtitles begin in a few seconds."


def open_sinks(settings: dict, notify, default_folder: Path) -> dict:
    """The files the saving switches ask for, opened now, at Start (SE2); none while saving is off (TF1, AF1)."""
    transcript, sinks = settings["transcript"], {}
    if not (transcript["enabled"] and (transcript["plain_text"] or transcript["srt"])) and not settings["audio_file"]["enabled"]:
        return sinks
    chosen, started = resolve(settings["save_folder"]["path"]), datetime.now()
    name = cache(session_name)  # asked once per folder and time, so the session's files share the answer
    if transcript["enabled"] and (transcript["plain_text"] or transcript["srt"]):
        sinks["transcript"] = TranscriptFiles(chosen, default_folder, started, transcript["plain_text"], transcript["srt"],
                                              notify=notify, name=name)
    if settings["audio_file"]["enabled"]:
        sinks[AUDIO] = AudioFile(chosen, default_folder, started, notify=notify, name=name)
    return sinks


class SpeechModel:
    """The speech model, loaded once on first use, then shared by every session. Session thread only."""

    def __init__(self):
        self._engines: EngineMaker | None = None

    def ready(self, tell) -> EngineMaker:
        if self._engines is None:
            spec = models.load_model_spec()
            problems = models.check_files(spec, models.model_dir(spec))
            if problems:
                raise ModelNotReady(models.model_dir(spec), problems)
            tell(LOADING)
            self._engines = EngineMaker(spec.key)
        return self._engines


def session_maker(ui: queue.Queue, speech: SpeechModel, default_folder: Path):
    """new_session(settings, tell) for the controller: one LiveSession, its translator chosen now."""

    def new_session(settings: dict, tell) -> LiveSession:
        engines = speech.ready(tell)
        provider, problem = provider_for(settings["translator"])
        if provider is None:
            tell(f"{problem} Original subtitles continue without translation.")
        return LiveSession(settings, engines, ui, open_sinks=partial(open_sinks, settings, ui.put, default_folder),
                           provider=provider, usage=Usage(usage_file()) if provider else None)

    return new_session


def run_app(argv: list[str] | None = None) -> int:
    """Open the app; returns when the user quits."""
    from PySide6.QtWidgets import QApplication

    from realtime_subtitles.app.controller import Controller
    from realtime_subtitles.infra.log import start_log_file
    from realtime_subtitles.infra.paths import data_root
    from realtime_subtitles.infra.settings import load_settings, save_setting
    from realtime_subtitles.ui import theme
    from realtime_subtitles.ui.hotkeys import HotkeyHost
    from realtime_subtitles.ui.model_download_window import ModelDownloadWindow
    from realtime_subtitles.ui.qt_bridge import UiPump
    from realtime_subtitles.ui.settings_window import SettingsWindow
    from realtime_subtitles.ui.subtitle_model import SubtitleModel
    from realtime_subtitles.ui.subtitle_window import SubtitleWindow
    from realtime_subtitles.ui.switch_translator import SwitchTranslatorWindow
    from realtime_subtitles.ui.tray import APP_NAME, Tray
    from realtime_subtitles.ui.typeface import load_bundled_fonts

    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)  # it lives in the tray
    start_log_file(data_root() / "logs")
    load_bundled_fonts()
    settings = load_settings()
    shown = settings["window"]
    model = SubtitleModel(pairs=shown["line_pairs"])
    window = SubtitleWindow(model, theme.load_look(shown["theme"], shown), shown["show_source_mark"])
    tray, hotkeys, ui = Tray(), HotkeyHost(), queue.Queue()
    default_folder = resolve(load_defaults()["save_folder"]["path"])
    controller = Controller(settings, session_maker(ui, SpeechModel(), default_folder), save_setting,
                            window, tray, hotkeys, os.startfile, default_folder)
    pump = UiPump(ui, model, window, on_notice=controller.notice)
    settings_window = SettingsWindow(settings)
    settings_window.changed.connect(controller.apply_setting)
    controller.setting_changed.connect(settings_window.reflect)  # the tray's changes show in an open window
    controller.running_changed.connect(settings_window.set_running)
    controller.hotkey_problem.connect(settings_window.show_hotkey_problem)
    tray.open_settings.connect(settings_window.open)
    switch_window = SwitchTranslatorWindow(settings)
    controller.offer_switch.connect(switch_window.open)
    switch_window.chosen.connect(controller.switch_translator)  # B2: only the user's click switches
    controller.finished.connect(switch_window.close)
    controller.message.connect(lambda text: tray.icon.showMessage(APP_NAME, text))
    controller.finished.connect(settings_window.close)  # its level meter lets go of the microphone
    download_window = ModelDownloadWindow()
    controller.model_needed.connect(download_window.open)
    controller.finished.connect(download_window.close)  # a download in progress stops; what arrived is kept
    controller.finished.connect(app.quit)
    pump.start()
    controller.launch()
    if plan_download().needed:  # a quick look by size; a Start checks every byte
        download_window.open()
    code = app.exec()
    pump.stop()
    return code
