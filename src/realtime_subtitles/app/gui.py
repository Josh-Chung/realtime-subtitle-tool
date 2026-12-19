"""The desktop app: the subtitle window, the tray, and the sessions behind them (M5).

Running the program with no command opens it. It starts stopped, holding no
device (SE1). The speech model loads on the first Start, on the session
thread, while the tray says so; every later session reuses it with fresh
decoders, and loads it again only when the recognition threads or the
line-closing silence has changed (Settings Contract rows 18 and 19). Without its speech model, the app opens the first-run download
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
from realtime_subtitles.output.lookups_file import LookupsFile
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
    """The speech model, loaded on first use, then shared by every session. Session thread only.

    Its threads and line-closing silence are fixed when it loads, so a session
    that asks for others loads it again -- after letting the old one go, since
    two at once would double the memory.
    """

    def __init__(self):
        self._engines: EngineMaker | None = None
        self._loaded: tuple[int, float] | None = None

    def ready(self, tell, threads: int, line_closing_silence: float) -> EngineMaker:
        if self._engines is None or (threads, line_closing_silence) != self._loaded:
            spec = models.load_model_spec()
            problems = models.check_files(spec, models.model_dir(spec))
            if problems:
                raise ModelNotReady(models.model_dir(spec), problems)
            self._engines = None
            tell(LOADING)
            self._engines = EngineMaker(spec.key, threads, line_closing_silence)
            self._loaded = (threads, line_closing_silence)
        return self._engines


def session_maker(ui: queue.Queue, speech: SpeechModel, default_folder: Path, usage: Usage | None):
    """new_session(settings, tell) for the controller: one LiveSession, its translator chosen now.

    Every session counts into the one usage counter the app made: each counter
    reads the counts file once and writes its whole copy back, so two would
    lose each other's counts (#7: lookups count into it too).
    """

    def new_session(settings: dict, tell) -> LiveSession:
        recognition = settings["recognition"]
        engines = speech.ready(tell, recognition["threads"], recognition["line_closing_silence"])
        provider, problem = provider_for(settings["translator"])
        if provider is None:
            tell(f"{problem} Original subtitles continue without translation.")
        return LiveSession(settings, engines, ui, open_sinks=partial(open_sinks, settings, ui.put, default_folder),
                           provider=provider, usage=usage)

    return new_session


def start_interface_language(app, settings: dict):
    """Pick the run's interface language and load its words (issue #5); Qt's own standard buttons follow through
    Qt's Chinese catalog, whose translator is returned -- None in English."""
    from PySide6.QtCore import QLibraryInfo, QTranslator

    from realtime_subtitles.infra import wording
    from realtime_subtitles.infra.display_language import pick_language, windows_display_language

    language = pick_language(settings["interface"]["language"], windows_display_language())
    wording.use(language)
    if language == wording.ENGLISH:
        return None
    translator = QTranslator(app)
    qt_catalog = {wording.SIMPLIFIED: "qtbase_zh_CN", wording.TRADITIONAL: "qtbase_zh_TW"}[language]
    if translator.load(qt_catalog, QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(translator)
    return translator


OFFER_WATCH_MS = 25  # the copy offer's watch: a click or a key press is held longer than this


class LookupLink:
    """Joins the lookup hotkey, the flow and the popup (#7): the program in front is remembered as a lookup
    begins, the popup opens by the pointer at the lookup's first state and takes the keyboard once the selection
    is read, and Esc gives the keyboard back. The copy offer leaves the keyboard with the program (in WeChat a
    copy after an offer that took it copied nothing, Josh, 2026-12-19), so the offer cannot close by losing the
    keyboard: while it waits, the link watches for Esc, a click elsewhere or another program in front. Each
    translation the popup shows goes into the lookup history (F5)."""

    def __init__(self, lookups, popup, pointer=None, foreground=None, give_focus=None, key_down=None, history=None):
        from PySide6.QtCore import QTimer
        from PySide6.QtGui import QCursor

        from realtime_subtitles.ui import foreground as front

        self._lookups, self._popup = lookups, popup
        self._pointer = pointer or QCursor.pos
        self._foreground = foreground or front.foreground_window
        self._give_focus = give_focus or front.give_focus
        self._key_down = key_down or front.key_down
        self._history = history
        self._source = 0
        self._has_keyboard = True  # no lookup yet
        self._held: set[int] = set()
        self._offer_watch = QTimer()
        self._offer_watch.setInterval(OFFER_WATCH_MS)
        self._offer_watch.timeout.connect(self.check_offer)

    def look_up(self) -> None:
        """The hotkey came: note the program in front, to give the keyboard back to, and look up its selection."""
        self._source = self._foreground()
        self._lookups.look_up(self._source)

    def show(self, state) -> None:
        """While the selection is read, by UI Automation or by copying, and while the copy offer waits, the
        program keeps the keyboard."""
        from realtime_subtitles.app.lookups import ASK_COPY, COPYING, READING, TRANSLATED

        program_keeps = (READING, ASK_COPY, COPYING)
        if state.kind == TRANSLATED and self._history is not None:
            self._history.add(state.text, state.translation)
        if state.kind == READING:
            self._popup.open_at(self._pointer())
        if state.kind in program_keeps:
            self._has_keyboard = False
        self._popup.show_state(state)
        if state.kind == ASK_COPY:
            self._held = self._pressed()  # held as the offer opens: not an answer to it
            self._offer_watch.start()
        else:
            self._offer_watch.stop()
        if not self._has_keyboard and state.kind not in program_keeps:
            self._popup.take_keyboard()
            self._has_keyboard = True

    def watching_offer(self) -> bool:
        """Whether a copy offer waits, watched for Esc, a click outside the popup or another program in front."""
        return self._offer_watch.isActive()

    def check_offer(self) -> None:
        """Esc, a click outside the popup or another program in front withdraws the waiting offer."""
        from realtime_subtitles.ui import foreground as front

        held = self._pressed()
        pressed, self._held = held - self._held, held
        in_front = self._foreground()
        clicked = bool(pressed & {front.VK_LBUTTON, front.VK_RBUTTON}) and not self._popup.covers(self._pointer())
        if front.VK_ESCAPE in pressed or clicked or in_front not in (0, self._source):
            self._offer_watch.stop()
            self._popup.withdraw()

    def _pressed(self) -> set[int]:
        from realtime_subtitles.ui import foreground as front

        return {code for code in (front.VK_LBUTTON, front.VK_RBUTTON, front.VK_ESCAPE) if self._key_down(code)}

    def give_back(self) -> None:
        """Give the keyboard back to the program the lookup came from."""
        self._give_focus(self._source)


RESTART = 75  # run_app's answer after Restart now, a code Qt never gives itself: main opens the app again


def run_app(argv: list[str] | None = None) -> int:
    """Open the app; returns when the user quits, with RESTART after Restart now."""
    from PySide6.QtWidgets import QApplication

    from realtime_subtitles.app.controller import Controller
    from realtime_subtitles.app.lookups import Lookups
    from realtime_subtitles.infra import wording
    from realtime_subtitles.infra.log import start_log_file
    from realtime_subtitles.infra.paths import data_root
    from realtime_subtitles.infra.settings import load_settings, save_setting
    from realtime_subtitles.lookup.history import LookupHistory
    from realtime_subtitles.ui import theme
    from realtime_subtitles.ui.hotkeys import HotkeyHost
    from realtime_subtitles.ui.lookup_history import LookupHistoryWindow
    from realtime_subtitles.ui.lookup_popup import LookupPopup
    from realtime_subtitles.ui.model_download_window import ModelDownloadWindow
    from realtime_subtitles.ui.qt_bridge import UiPump
    from realtime_subtitles.ui.settings_window import SettingsWindow
    from realtime_subtitles.ui.subtitle_model import SubtitleModel
    from realtime_subtitles.ui.subtitle_window import SubtitleWindow
    from realtime_subtitles.ui.switch_translator import SwitchTranslatorWindow
    from realtime_subtitles.ui.test_my_pc_window import TestMyPcWindow
    from realtime_subtitles.ui.tray import APP_NAME, Tray
    from realtime_subtitles.ui.typeface import load_bundled_fonts

    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)  # it lives in the tray
    start_log_file(data_root() / "logs")
    load_bundled_fonts()
    settings = load_settings()
    start_interface_language(app, settings)  # before any window is built: each takes its words as it is made
    shown = settings["window"]
    model = SubtitleModel(pairs=shown["line_pairs"])
    window = SubtitleWindow(model, theme.load_look(shown["theme"], shown), shown["show_source_mark"])
    tray, hotkeys, ui = Tray(), HotkeyHost(), queue.Queue()
    default_folder = resolve(load_defaults()["save_folder"]["path"])
    usage = Usage(usage_file())  # one for the whole app: sessions and lookups count into it (#7)
    controller = Controller(settings, session_maker(ui, SpeechModel(), default_folder, usage), save_setting,
                            window, tray, hotkeys, os.startfile, default_folder)
    lookups = Lookups(settings, ui.put, usage, notify=ui.put,
                      interface_is_chinese=wording.language() != wording.ENGLISH,
                      remember=controller.apply_setting,  # the copy offer's answer, kept and shown in settings
                      save_lookup=LookupsFile(default_folder, notify=ui.put).add)  # while Save lookups is on
    popup = LookupPopup(give_back=lambda: link.give_back())
    history_window = LookupHistoryWindow()
    history = LookupHistory(changed=lambda: history_window.show_lookups(history.lookups()))  # memory only (B1)
    history_window.clear_asked.connect(history.clear)
    history_window.set_saving(settings["lookups"]["save"])
    controller.setting_changed.connect(lambda section, key, value: history_window.set_saving(value)
                                       if (section, key) == ("lookups", "save") else None)
    tray.open_lookups.connect(lambda: history_window.open(history.lookups()))
    link = LookupLink(lookups, popup, history=history)
    controller.lookup_asked.connect(link.look_up)
    popup.chosen.connect(lookups.choose)
    popup.quiet_asked.connect(lambda: controller.apply_setting("lookups", "tell_pushed_out", False))
    pump = UiPump(ui, model, window, on_notice=controller.notice, on_lookup=link.show)
    settings_window = SettingsWindow(settings)
    settings_window.changed.connect(controller.apply_setting)
    settings_window.restart_asked.connect(controller.restart)
    controller.setting_changed.connect(settings_window.reflect)  # the tray's changes show in an open window
    controller.running_changed.connect(settings_window.set_running)
    controller.hotkey_problem.connect(settings_window.show_hotkey_problem)
    tray.open_settings.connect(settings_window.open)
    switch_window = SwitchTranslatorWindow(settings)
    controller.offer_switch.connect(switch_window.open)
    switch_window.chosen.connect(controller.switch_translator)  # B2: only the user's click switches
    popup.switch_asked.connect(switch_window.open)  # a lookup found translation paused (B2)
    controller.finished.connect(lookups.close)
    controller.finished.connect(popup.close)
    controller.finished.connect(history_window.close)
    controller.finished.connect(switch_window.close)
    controller.message.connect(lambda text: tray.icon.showMessage(APP_NAME, text))
    controller.finished.connect(settings_window.close)  # its level meter lets go of the microphone
    download_window = ModelDownloadWindow()
    controller.model_needed.connect(download_window.open)
    controller.finished.connect(download_window.close)  # a download in progress stops; what arrived is kept
    test_window = TestMyPcWindow(settings)
    tray.test_my_pc.connect(test_window.open)
    test_window.changed.connect(controller.apply_setting)  # its advice, applied like any change in the settings
    controller.setting_changed.connect(test_window.reflect)
    controller.running_changed.connect(test_window.set_running)
    controller.finished.connect(test_window.close)  # a running test ends with the app
    controller.finished.connect(lambda: app.exit(RESTART if controller.restarting else 0))
    pump.start()
    controller.launch()
    if plan_download().needed:  # a quick look by size; a Start checks every byte
        download_window.open()
    code = app.exec()
    pump.stop()
    return code
