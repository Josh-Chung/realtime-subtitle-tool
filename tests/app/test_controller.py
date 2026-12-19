"""The app's controller: sessions off the GUI thread, in order; switches saved and applied as SE2 and DI4 say."""

import copy
import ctypes
import threading
import time

import pytest
from PySide6.QtCore import QObject, Signal

from realtime_subtitles.app.controller import Controller
from realtime_subtitles.app.model_download import ModelNotReady
from realtime_subtitles.infra.settings import load_defaults
from realtime_subtitles.output.save_folder import SAVING_MOVED, SavingNotice
from realtime_subtitles.pipeline.stream_worker import LISTENING, STOPPED, StreamNotice
from realtime_subtitles.recognition.engine import MICROPHONE, PC_AUDIO
from realtime_subtitles.translation.translator import PAUSED, TranslationNotice
from realtime_subtitles.ui import theme
from realtime_subtitles.ui.hotkeys import WM_HOTKEY, HotkeyHost
from realtime_subtitles.ui.subtitle_model import SubtitleModel
from realtime_subtitles.ui.subtitle_window import SubtitleWindow
from realtime_subtitles.ui.tray import Tray
from tests.ui.test_hotkeys import RARE


class FakeLive:
    def __init__(self, sessions, settings):
        self.sessions, self.settings, self.number = sessions, settings, len(sessions.made) + 1

    def _log(self, *what):
        self.sessions.log.append((*what, self.number))

    def start(self):
        if self.sessions.fail_with is not None:
            raise self.sessions.fail_with
        self._log("start")
        self.sessions.gui_thread_used |= threading.current_thread() is threading.main_thread()

    def stop(self):
        time.sleep(self.sessions.stop_seconds)
        self._log("stop")

    def start_source(self, source):
        self._log("start_source", source)

    def stop_source(self, source):
        self._log("stop_source", source)

    def saving_off(self, name):
        self._log("saving_off", name)

    def set_one_sentence(self, on):
        self._log("set_one_sentence", on)

    def set_provider(self, provider):
        self._log("set_provider", provider.name)
        return True


class FakeProvider:
    def __init__(self, name):
        self.name, self.label = name, name.title()


class Providers:
    """provider_for(translator settings): built from the settings, never from the real key store."""

    def __init__(self, missing=()):
        self.missing, self.asked = set(missing), []

    def __call__(self, translator):
        self.asked.append(dict(translator))
        if translator["provider"] in self.missing:
            return None, f"No {translator['provider']} key is kept."
        return FakeProvider(translator["provider"]), ""


class Sessions:
    """new_session(settings, tell): records each session and what it was asked."""

    def __init__(self):
        self.made, self.log, self.fail_with, self.stop_seconds, self.gui_thread_used = [], [], None, 0.0, False

    def __call__(self, settings, tell):
        self.made.append(FakeLive(self, settings))
        return self.made[-1]


class FakeHotkeys(QObject):
    pressed = Signal(str)

    def __init__(self, refused=()):
        super().__init__()
        self.refused, self.registered, self.unregistered = set(refused), {}, False

    def register(self, name, text):
        self.registered.pop(name, None)  # like HotkeyHost: the old combination is freed first
        if text in self.refused:
            return f"{text} is taken by another program. Pick another combination in settings."
        self.registered[name] = text
        return None

    def unregister_all(self):
        self.unregistered = True


@pytest.fixture
def app(qapp, tmp_path):
    settings = copy.deepcopy(load_defaults())
    settings["save_folder"]["path"] = str(tmp_path / "chosen")
    sessions, saved, opened, messages = Sessions(), [], [], []
    window = SubtitleWindow(SubtitleModel(), theme.load_look("dark_glass"))
    controller = Controller(settings, sessions, lambda *setting: saved.append(setting), window, Tray(), FakeHotkeys(),
                            opened.append, tmp_path / "default", provider_for=Providers(missing=("openai",)))
    controller.message.connect(messages.append)
    controller.sessions, controller.saved, controller.opened, controller.messages = sessions, saved, opened, messages
    yield controller
    controller.wait_idle()
    window.close()


def settle(controller, qapp):
    controller.wait_idle()
    qapp.processEvents()


def tray_label(controller):
    return controller.tray.menu.actions()[0].text()


def test_start_makes_a_session_from_the_settings_as_they_are_now_off_the_gui_thread(app, qapp):
    app.start()
    assert app.running and app.window.running and tray_label(app) == "Stop session"  # the window answers at once
    settle(app, qapp)
    assert app.sessions.log == [("start", 1)] and not app.sessions.gui_thread_used
    assert app.sessions.made[0].settings == app.settings and app.sessions.made[0].settings is not app.settings


def test_stop_ends_the_session_and_the_window_dims_at_once(app, qapp):
    app.start()
    app.stop()
    assert not app.running and not app.window.running and tray_label(app) == "Start session"
    settle(app, qapp)
    assert app.sessions.log == [("start", 1), ("stop", 1)]


def test_a_start_pressed_while_the_last_session_is_still_stopping_follows_it(app, qapp):
    app.sessions.stop_seconds = 0.5  # translations still out (SE3)
    app.start()
    app.stop()
    pressed = time.monotonic()
    app.start()
    assert time.monotonic() - pressed < 0.1  # the GUI thread never waits
    settle(app, qapp)
    assert app.sessions.log == [("start", 1), ("stop", 1), ("start", 2)]


def test_a_session_that_cannot_start_is_reported_and_the_app_is_stopped_again(app, qapp):
    app.sessions.fail_with = FileNotFoundError("the speech model is missing")
    app.start()
    settle(app, qapp)
    assert not app.running and not app.window.running and tray_label(app) == "Start session"
    assert any("could not start" in text and "speech model is missing" in text for text in app.messages)


def test_a_start_without_a_usable_speech_model_asks_for_the_download_window_with_the_files_to_fetch(app, qapp, tmp_path):
    asked = []
    app.model_needed.connect(asked.append)
    app.sessions.fail_with = ModelNotReady(tmp_path, ["joiner.bin: SHA-256 does not match its pin", "tokens.txt: missing"])
    app.start()
    settle(app, qapp)
    assert asked == [{"joiner.bin", "tokens.txt"}] and not app.running


def test_a_source_switched_off_mid_session_lets_go_at_once_and_is_remembered(app, qapp):
    app.start()
    app.set_source(MICROPHONE, False)
    app.set_source(MICROPHONE, True)
    settle(app, qapp)
    assert app.sessions.log == [("start", 1), ("stop_source", MICROPHONE, 1), ("start_source", MICROPHONE, 1)]
    assert app.saved[-2:] == [("sources", MICROPHONE, False), ("sources", MICROPHONE, True)]


def test_a_source_switched_while_stopped_is_only_remembered_for_the_next_start(app, qapp):
    app.set_source(PC_AUDIO, False)
    settle(app, qapp)
    assert app.sessions.log == [] and app.settings["sources"][PC_AUDIO] is False
    app.start()
    settle(app, qapp)
    assert app.sessions.made[0].settings["sources"][PC_AUDIO] is False


def test_audio_saving_switched_on_mid_session_waits_for_the_next_session_and_says_so(app, qapp):
    app.start()
    app.set_saving("audio", True)
    settle(app, qapp)
    assert ("audio_file", "enabled", True) in app.saved and app.settings["audio_file"]["enabled"] is True
    assert app.sessions.log == [("start", 1)]  # nothing opens mid-session
    assert any("applies from the next session" in text for text in app.messages)


def test_saving_switched_off_mid_session_closes_that_file_at_once(app, qapp):
    app.settings["transcript"]["enabled"] = True
    app.start()
    app.set_saving("transcript", False)
    settle(app, qapp)
    assert app.sessions.log == [("start", 1), ("saving_off", "transcript", 1)]
    assert ("transcript", "enabled", False) in app.saved and not app.messages


def one_sentence_item(controller):
    return next(item for item in controller.tray.menu.actions() if item.text() == "One sentence per line")


def test_one_sentence_per_line_switched_mid_session_reaches_the_session_at_once_and_is_remembered(app, qapp):
    app.start()
    app.set_one_sentence(False)
    settle(app, qapp)
    assert app.sessions.log == [("start", 1), ("set_one_sentence", False, 1)]
    assert ("lines", "one_sentence_per_line", False) in app.saved and not app.messages  # no "next session" here
    assert not one_sentence_item(app).isChecked()


def test_one_sentence_per_line_switched_while_stopped_is_remembered_for_the_next_start(app, qapp):
    app.set_one_sentence(False)
    settle(app, qapp)
    assert app.sessions.log == [] and app.settings["lines"]["one_sentence_per_line"] is False
    app.start()
    settle(app, qapp)
    assert app.sessions.made[0].settings["lines"]["one_sentence_per_line"] is False


def test_one_sentence_per_line_takes_the_same_path_from_the_tray_and_from_settings(app, qapp):
    app.start()
    app.tray.one_sentence_toggled.emit(False)
    app.apply_setting("lines", "one_sentence_per_line", True)
    settle(app, qapp)
    assert app.sessions.log == [("start", 1), ("set_one_sentence", False, 1), ("set_one_sentence", True, 1)]
    assert one_sentence_item(app).isChecked()


def test_lock_reaches_the_window_and_is_remembered(app, qapp):
    app.set_locked(True)
    assert app.window.locked and ("window", "locked", True) in app.saved


def test_a_settled_window_position_is_remembered_per_monitor_setup(app, qapp):
    app.window.placement_changed.emit("1920x1032@0,0*1.25", [10, 20, 700, 200])
    assert ("window_positions", "1920x1032@0,0*1.25", [10, 20, 700, 200]) in app.saved
    assert app.settings["window_positions"]["1920x1032@0,0*1.25"] == [10, 20, 700, 200]


def test_launch_takes_the_hotkeys_and_starts_no_session_unless_asked(app, qapp):
    app.hotkeys.refused = {"Ctrl+Alt+H"}
    problems = []
    app.hotkey_problem.connect(lambda *problem: problems.append(problem))
    app.launch()
    settle(app, qapp)
    assert app.hotkeys.registered == {"start_stop_session": "Ctrl+Alt+S", "toggle_microphone": "Ctrl+Alt+M",
                                      "lookup": "Ctrl+Alt+T"}
    assert any("Ctrl+Alt+H" in text for text in app.messages)  # the user picks another
    assert [name for name, text in problems if text] == ["show_hide_window"]  # shown beside its field too
    assert app.window.isVisible() and app.sessions.log == []  # SE1: opens stopped
    app.tray.icon.hide()


def test_launch_with_start_at_launch_on_starts_a_session(app, qapp):
    app.settings["session"]["start_at_launch"] = True
    app.launch()
    settle(app, qapp)
    assert app.sessions.log == [("start", 1)]
    app.tray.icon.hide()


def test_the_hotkeys_start_and_stop_the_session_and_show_and_hide_the_window(app, qapp):
    app.window.show()
    app.hotkeys.pressed.emit("start_stop_session")
    assert app.running
    app.hotkeys.pressed.emit("start_stop_session")
    assert not app.running
    app.hotkeys.pressed.emit("show_hide_window")
    assert not app.window.isVisible()
    app.hotkeys.pressed.emit("show_hide_window")
    assert app.window.isVisible()


def shown_item(controller):
    return next(item for item in controller.tray.menu.actions() if item.text() == "Show subtitle window")


def test_show_subtitle_window_in_the_tray_hides_and_shows_it_and_is_remembered(app, qapp):
    app.window.show()
    app.tray.window_shown_toggled.emit(False)
    assert not app.window.isVisible() and not shown_item(app).isChecked()
    assert app.settings["window"]["shown"] is False and ("window", "shown", False) in app.saved
    app.tray.window_shown_toggled.emit(True)
    assert app.window.isVisible() and shown_item(app).isChecked() and ("window", "shown", True) in app.saved


def test_the_hotkey_and_the_tray_icon_keep_the_tray_and_the_saved_state_in_step(app, qapp):
    app.window.show()
    app.hotkeys.pressed.emit("show_hide_window")
    assert not app.window.isVisible() and not shown_item(app).isChecked() and ("window", "shown", False) in app.saved
    app.tray.show_window.emit()  # a click on the tray icon
    assert app.window.isVisible() and shown_item(app).isChecked() and ("window", "shown", True) in app.saved
    count = len(app.saved)
    app.tray.show_window.emit()  # already shown: nothing to keep
    assert len(app.saved) == count


def test_the_app_starts_with_the_window_as_it_was_left(app, qapp):
    app.settings["window"]["shown"] = False
    app.launch()
    settle(app, qapp)
    assert not app.window.isVisible() and not shown_item(app).isChecked()
    app.tray.icon.hide()


def test_starting_a_session_shows_a_hidden_window(app, qapp):
    app.settings["window"]["shown"] = False
    app.launch()
    app.tray.start_stop.emit()
    assert app.running and app.window.isVisible() and shown_item(app).isChecked()
    assert ("window", "shown", True) in app.saved
    app.tray.icon.hide()


def test_the_tray_drives_the_same_controls(app, qapp):
    app.tray.start_stop.emit()
    assert app.running
    app.tray.lock_toggled.emit(True)
    assert app.window.locked
    app.tray.audio_toggled.emit(True)
    assert app.settings["audio_file"]["enabled"] is True
    app.tray.start_stop.emit()
    assert not app.running


def test_notices_that_need_words_reach_the_user_and_routine_ones_do_not(app):
    app.notice(StreamNotice(PC_AUDIO, LISTENING, "PC audio listening"))
    app.notice(StreamNotice(MICROPHONE, STOPPED, "Microphone stopped: recognition failed"))
    app.notice(TranslationNotice(PAUSED, "Free translation limit reached."))
    app.notice(SavingNotice(SAVING_MOVED, "The save folder was lost; saving goes on in Documents."))
    assert app.messages == ["Microphone stopped: recognition failed",
                            "Free translation limit reached. Click here to switch to a paid translator.",
                            "The save folder was lost; saving goes on in Documents."]


def test_open_save_folder_opens_the_chosen_folder_or_else_the_default_one(app, tmp_path):
    app.open_save_folder()
    assert app.opened == [tmp_path / "default"] and (tmp_path / "default").is_dir()
    assert not (tmp_path / "chosen").exists()  # a chosen folder that is gone is never made again (SF3)
    (tmp_path / "chosen").mkdir()
    app.open_save_folder()
    assert app.opened[-1] == tmp_path / "chosen"


def test_quit_stops_the_session_lets_go_of_the_hotkeys_then_finishes(app, qapp):
    finished = []
    app.finished.connect(lambda: finished.append(True))
    app.start()
    app.quit()
    settle(app, qapp)
    assert app.sessions.log == [("start", 1), ("stop", 1)] and app.hotkeys.unregistered and finished == [True]


def test_restart_now_takes_the_quit_path_and_marks_the_app_to_open_again(app, qapp):
    finished = []
    app.finished.connect(lambda: finished.append(True))
    assert not app.restarting
    app.start()
    app.restart()
    settle(app, qapp)
    assert app.sessions.log == [("start", 1), ("stop", 1)] and app.hotkeys.unregistered and finished == [True]
    assert app.restarting


def test_a_language_chosen_in_settings_is_saved(app, qapp):
    app.apply_setting("interface", "language", "zh_Hant")
    assert ("interface", "language", "zh_Hant") in app.saved and app.settings["interface"]["language"] == "zh_Hant"


def test_a_theme_chosen_in_settings_reaches_the_live_window_without_a_restart(app, qapp):
    app.apply_setting("window", "theme", "light_glass")
    assert app.window.look.theme == "light_glass" and ("window", "theme", "light_glass") in app.saved


def test_a_user_color_and_font_size_reach_the_live_window_on_top_of_the_theme(app, qapp):
    app.apply_setting("window", "original_color", "#123456")
    app.apply_setting("window", "font_size", 30)
    assert app.window.look.original == "#123456" and app.window.look.size_original == 30
    app.apply_setting("window", "original_color", None)  # back to the theme's own
    assert app.window.look.original == theme.load_look("dark_glass").original


def test_more_line_pairs_show_at_once_and_the_window_grows_upward_to_fit(app, qapp):
    app.window.setGeometry(100, 300, 800, 200)
    app.apply_setting("window", "line_pairs", 5)
    geometry = app.window.geometry()
    assert app.window.model.pairs == 5 and geometry.height() == app.window.natural_height()
    assert geometry.y() + geometry.height() == 500 and geometry.width() == 800  # the bottom edge stays put


def test_hiding_source_marks_in_settings_reaches_the_window(app, qapp):
    app.apply_setting("window", "show_source_mark", False)
    assert app.window.show_source_marks is False


def test_switches_in_settings_take_the_same_path_as_the_tray(app, qapp):
    app.start()
    app.apply_setting("sources", MICROPHONE, False)
    app.apply_setting("audio_file", "enabled", True)
    app.apply_setting("window", "locked", True)
    settle(app, qapp)
    assert ("stop_source", MICROPHONE, 1) in app.sessions.log and app.window.locked
    assert any("applies from the next session" in text for text in app.messages)


def test_other_settings_are_saved_for_the_next_start_and_leave_the_session_alone(app, qapp):
    app.start()
    app.apply_setting("microphone", "input_channel", "both")
    app.apply_setting("save_folder", "path", "D:/elsewhere")
    settle(app, qapp)
    assert app.sessions.log == [("start", 1)] and ("microphone", "input_channel", "both") in app.saved
    app.stop()
    app.start()
    settle(app, qapp)
    assert app.sessions.made[1].settings["save_folder"]["path"] == "D:/elsewhere"


def save_lookups_item(controller):
    return next(item for item in controller.tray.menu.actions() if item.text() == "Save lookups")


@pytest.mark.parametrize("running", [False, True])
def test_save_lookups_from_the_tray_is_remembered_and_applies_from_the_next_lookup(app, qapp, running):
    if running:
        app.start()
    app.tray.lookups_saving_toggled.emit(True)
    settle(app, qapp)
    assert app.settings["lookups"]["save"] is True and ("lookups", "save", True) in app.saved
    assert save_lookups_item(app).isChecked()
    assert app.messages == [] and app.sessions.log == ([("start", 1)] if running else [])  # no session's business
    app.tray.lookups_saving_toggled.emit(False)
    assert app.settings["lookups"]["save"] is False and not save_lookups_item(app).isChecked()


def test_save_lookups_switched_in_settings_shows_in_the_tray(app):
    app.apply_setting("lookups", "save", True)
    assert save_lookups_item(app).isChecked() and ("lookups", "save", True) in app.saved


def test_every_saved_change_is_told_so_an_open_settings_window_can_follow_the_tray(app):
    told = []
    app.setting_changed.connect(lambda *change: told.append(change))
    app.tray.lock_toggled.emit(True)
    app.apply_setting("window", "line_pairs", 4)
    assert told == [("window", "locked", True), ("window", "line_pairs", 4)]


def test_a_new_hotkey_is_taken_and_a_refused_one_keeps_the_old_combination(app):
    problems = []
    app.apply_hotkeys()
    app.hotkey_problem.connect(lambda *problem: problems.append(problem))
    app.apply_setting("hotkeys", "show_hide_window", "Ctrl+Alt+J")
    assert app.hotkeys.registered["show_hide_window"] == "Ctrl+Alt+J" and problems == [("show_hide_window", "")]
    app.hotkeys.refused = {"Ctrl+Alt+K"}
    app.apply_setting("hotkeys", "show_hide_window", "Ctrl+Alt+K")
    assert app.hotkeys.registered["show_hide_window"] == "Ctrl+Alt+J"  # still works
    assert app.settings["hotkeys"]["show_hide_window"] == "Ctrl+Alt+J" and ("hotkeys", "show_hide_window", "Ctrl+Alt+K") not in app.saved
    assert problems[-1][0] == "show_hide_window" and "Ctrl+Alt+K" in problems[-1][1]


def test_a_session_starting_stopping_or_failing_to_start_is_announced(app, qapp):
    told = []
    app.running_changed.connect(told.append)
    app.start()
    app.stop()
    app.sessions.fail_with = OSError("no audio")
    app.start()
    settle(app, qapp)
    assert told == [True, False, True, False]


# --- B2: when the free limit pauses translation, a paid provider only on the user's click -----------

from realtime_subtitles.translation.translator import RESUMED  # noqa: E402

PAUSED_TEXT = "Free translation limit reached for this month. Translation is paused until about 2027-01-01."


def switch_item(controller):
    return next(action for action in controller.tray.menu.actions() if action.text() == "Switch translator...")


def test_a_pause_offers_the_switch_in_the_tray_and_its_notice_and_switches_nothing_by_itself(app, qapp):
    offered = []
    app.offer_switch.connect(lambda: offered.append(True))
    assert not switch_item(app).isVisible()
    app.notice(TranslationNotice(PAUSED, PAUSED_TEXT))
    assert switch_item(app).isVisible() and app.messages[-1].startswith(PAUSED_TEXT) and "Click" in app.messages[-1]
    assert app.settings["translator"]["provider"] == "microsoft" and app.saved == [] and offered == []  # B2
    app.tray.message_clicked.emit()  # the user clicks the notice
    switch_item(app).trigger()  # or the tray's item
    assert offered == [True, True]


def test_clicking_a_later_notice_about_something_else_offers_nothing(app, qapp):
    offered = []
    app.offer_switch.connect(lambda: offered.append(True))
    app.notice(TranslationNotice(PAUSED, PAUSED_TEXT))
    app.notice(SavingNotice(SAVING_MOVED, "The save folder was lost; saving goes on in Documents."))
    app.tray.message_clicked.emit()
    assert offered == []


def test_free_translation_resuming_takes_the_offer_away(app, qapp):
    app.notice(TranslationNotice(PAUSED, PAUSED_TEXT))
    app.notice(TranslationNotice(RESUMED, "Free translation is available again."))
    assert not switch_item(app).isVisible()


def test_the_user_s_switch_is_kept_and_reaches_the_running_session_at_once(app, qapp):
    app.start()
    app.notice(TranslationNotice(PAUSED, PAUSED_TEXT))
    app.switch_translator("deepseek")
    settle(app, qapp)
    assert ("translator", "provider", "deepseek") in app.saved and app.settings["translator"]["provider"] == "deepseek"
    assert ("set_provider", "deepseek", 1) in app.sessions.log and not switch_item(app).isVisible()


def test_the_switch_builds_the_provider_with_its_own_model(app, qapp):
    app.settings["translator"]["models"] = {"deepseek": "a-model"}
    app.switch_translator("deepseek")
    asked = app._provider_for.asked[-1]
    assert asked["provider"] == "deepseek" and asked["models"] == {"deepseek": "a-model"}


def test_a_provider_that_cannot_be_built_changes_nothing_and_says_why(app, qapp):
    app.start()
    app.switch_translator("openai")  # no key kept
    settle(app, qapp)
    assert app.saved == [] and app.settings["translator"]["provider"] == "microsoft"
    assert app.messages[-1] == "No openai key is kept." and not any(entry[0] == "set_provider" for entry in app.sessions.log)


def test_switching_while_stopped_applies_from_the_next_session(app, qapp):
    app.switch_translator("deepseek")
    assert app.saved == [("translator", "provider", "deepseek")] and "next session" in app.messages[-1]


def test_the_lookup_hotkey_asks_for_a_lookup_with_or_without_a_session(app, qapp):
    """Issue #7: Ctrl+Alt+T looks up the selection; lookups need no session."""
    asked = []
    app.lookup_asked.connect(lambda: asked.append(True))
    app.hotkeys.pressed.emit("lookup")
    assert asked == [True] and app.sessions.log == []


def test_the_microphone_hotkey_switches_the_microphone_as_a_click_on_mic_does(app, qapp):
    """Issue #1: Ctrl+Alt+M works with the window locked or hidden; stopped, it sets the next session's microphone."""
    app.start()
    app.hotkeys.pressed.emit("toggle_microphone")
    app.hotkeys.pressed.emit("toggle_microphone")
    settle(app, qapp)
    assert app.sessions.log == [("start", 1), ("stop_source", MICROPHONE, 1), ("start_source", MICROPHONE, 1)]
    app.stop()
    app.hotkeys.pressed.emit("toggle_microphone")
    settle(app, qapp)
    assert app.settings["sources"][MICROPHONE] is False and app.sessions.log[-1] == ("stop", 1)
    assert app.saved[-1] == ("sources", MICROPHONE, False)


@pytest.mark.parametrize("away", ["locked", "hidden"])
def test_the_microphone_hotkey_works_while_the_window_s_buttons_cannot_be_reached(app, qapp, away):
    """The M5 gate on source switches: Windows' own hotkey message, at the real hotkey window, with no button to click."""
    app.launch()
    app.start()
    if away == "hidden":
        app.hotkeys.pressed.emit("show_hide_window")
    else:
        app.tray.lock_toggled.emit(True)
    assert app.window.isVisible() == (away == "locked")
    assert not any(button.isVisible() for button in app.window.source_buttons.values())
    host = HotkeyHost()
    host.pressed.connect(app.hotkeys.pressed)
    try:
        assert host.register("toggle_microphone", RARE) is None
        ctypes.windll.user32.PostMessageW(int(host.winId()), WM_HOTKEY, host.hotkey_id("toggle_microphone"), 0)
        qapp.processEvents()
    finally:
        host.unregister_all()
    settle(app, qapp)
    assert app.settings["sources"][MICROPHONE] is False and app.sessions.log[-1] == ("stop_source", MICROPHONE, 1)
    app.tray.icon.hide()


def shown_sources(controller) -> list[dict]:
    """Each source's state as the window's buttons and the tray's check marks show it."""
    window = {source: button.isChecked() for source, button in controller.window.source_buttons.items()}
    tray = {source: action.isChecked() for source, action in controller.tray._sources.items()}
    return [window, tray]


def test_the_window_buttons_the_hotkey_and_the_tray_always_show_one_state(app, qapp):
    """Issue #1: every switch goes through set_source, and each of them shows its result."""
    app.launch()
    settle(app, qapp)
    assert shown_sources(app) == [{PC_AUDIO: True, MICROPHONE: True}] * 2
    app.window.source_buttons[MICROPHONE].click()
    assert app.settings["sources"][MICROPHONE] is False
    assert shown_sources(app) == [{PC_AUDIO: True, MICROPHONE: False}] * 2
    app.hotkeys.pressed.emit("toggle_microphone")
    assert shown_sources(app) == [{PC_AUDIO: True, MICROPHONE: True}] * 2
    app.tray.source_toggled.emit(PC_AUDIO, False)
    assert shown_sources(app) == [{PC_AUDIO: False, MICROPHONE: True}] * 2
    app.tray.icon.hide()
