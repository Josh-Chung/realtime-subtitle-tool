"""The desktop app's wiring: files only while saving is on (TF1, SE2), a clear word when the model is missing."""

import copy
import queue
import weakref
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QCoreApplication

from realtime_subtitles.app import gui, main
from realtime_subtitles.app.gui import SpeechModel, open_sinks
from realtime_subtitles.app.model_download import ModelNotReady
from realtime_subtitles.infra import wording
from realtime_subtitles.infra.display_language import FOLLOW_WINDOWS
from realtime_subtitles.infra.settings import load_defaults
from realtime_subtitles.infra.wording import ENGLISH, SIMPLIFIED, TRADITIONAL
from realtime_subtitles.recognition.engine import MICROPHONE, PC_AUDIO
from realtime_subtitles.ui import foreground as front
from tests.app.test_controller import FakeHotkeys, shown_sources
from tests.ui.test_settings_window import NoKeys, QuietMeter


@pytest.fixture
def settings(tmp_path):
    chosen = copy.deepcopy(load_defaults())
    chosen["save_folder"]["path"] = str(tmp_path / "chosen")
    (tmp_path / "chosen").mkdir()
    return chosen


def test_with_transcript_saving_off_a_session_opens_no_file(settings, tmp_path):
    assert open_sinks(settings, print, tmp_path / "default") == {}
    assert list((tmp_path / "chosen").iterdir()) == [] and not (tmp_path / "default").exists()


def test_with_transcript_saving_on_its_files_open_in_the_chosen_folder(settings, tmp_path):
    settings["transcript"].update(enabled=True, plain_text=True, srt=True)
    sinks = open_sinks(settings, print, tmp_path / "default")
    sinks["transcript"].close()
    assert list(sinks) == ["transcript"]
    assert sorted(path.suffix for path in (tmp_path / "chosen").iterdir()) == [".srt", ".txt"]


def test_with_audio_saving_on_its_file_opens_in_the_chosen_folder(settings, tmp_path):
    settings["audio_file"]["enabled"] = True
    sinks = open_sinks(settings, print, tmp_path / "default")
    sinks["audio"].close()
    assert list(sinks) == ["audio"] and [path.suffix for path in (tmp_path / "chosen").iterdir()] == [".mp3"]


def test_one_session_s_transcript_and_audio_files_share_one_name(settings, tmp_path):
    settings["transcript"].update(enabled=True, plain_text=True, srt=True)
    settings["audio_file"]["enabled"] = True
    (tmp_path / "chosen" / "earlier.txt").write_text("", encoding="utf-8")  # another file, not this session's
    sinks = open_sinks(settings, print, tmp_path / "default")
    for sink in sinks.values():
        sink.close()
    names = {path.stem for path in (tmp_path / "chosen").iterdir() if path.name != "earlier.txt"}
    assert len(names) == 1 and len(list((tmp_path / "chosen").iterdir())) == 4  # .txt, .srt and .mp3 under one name


def test_audio_saving_on_with_transcript_saving_off_opens_only_the_audio_file(settings, tmp_path):
    settings["transcript"]["enabled"] = False
    settings["audio_file"]["enabled"] = True
    sinks = open_sinks(settings, print, tmp_path / "default")
    sinks["audio"].close()
    assert list(sinks) == ["audio"]


def test_a_missing_speech_model_is_named_and_nothing_is_loaded(monkeypatch, tmp_path):
    monkeypatch.setenv("RTS_DATA_DIR", str(tmp_path))
    told = []
    with pytest.raises(ModelNotReady, match="speech model") as raised:
        SpeechModel().ready(told.append, 2, 1.2)
    assert told == [] and isinstance(raised.value, FileNotFoundError)
    assert raised.value.failing == {"encoder-480ms.onnx", "decoder-480ms.onnx", "joiner-480ms.onnx", "tokens.txt"}


class Loaded:
    """Stands in for EngineMaker: a loaded model, counted while it is alive."""

    def __init__(self, key, num_threads, line_closing_silence):
        self.num_threads, self.line_closing_silence = num_threads, line_closing_silence


def test_the_model_loads_with_the_chosen_threads_and_again_only_when_they_change(monkeypatch):
    # Settings Contract row 18: read when a session starts; the threads are fixed when the model loads.
    alive, loads = weakref.WeakSet(), []
    monkeypatch.setattr(gui.models, "check_files", lambda spec, folder: [])
    monkeypatch.setattr(gui, "EngineMaker", lambda key, num_threads, silence: loads.append((num_threads, len(alive))) or
                        alive.add(loaded := Loaded(key, num_threads, silence)) or loaded)
    told, speech = [], SpeechModel()
    first = speech.ready(told.append, 2, 1.2)
    assert first.num_threads == 2 and speech.ready(told.append, 2, 1.2) is first  # the same threads keep the loaded model
    del first
    assert speech.ready(told.append, 1, 1.2).num_threads == 1
    assert loads == [(2, 0), (1, 0)]  # the 2-thread model was let go before the 1-thread one loaded
    assert len(told) == 2  # "loading" said for each load


def test_the_model_loads_with_the_line_closing_silence_asked_and_again_only_when_it_changes(monkeypatch):
    # Settings Contract row 19: the app sets the silence itself, so a library update cannot change it (RE4).
    loads = []
    monkeypatch.setattr(gui.models, "check_files", lambda spec, folder: [])
    monkeypatch.setattr(gui, "EngineMaker", lambda key, num_threads, silence: loads.append(silence) or
                        Loaded(key, num_threads, silence))
    speech = SpeechModel()
    first = speech.ready(lambda text: None, 2, 1.2)
    assert first.line_closing_silence == 1.2 and speech.ready(lambda text: None, 2, 1.2) is first
    assert speech.ready(lambda text: None, 2, 0.9).line_closing_silence == 0.9
    assert loads == [1.2, 0.9]


def test_a_session_loads_the_model_with_the_threads_and_line_closing_silence_in_its_settings(settings, monkeypatch,
                                                                                              tmp_path):
    monkeypatch.setattr(gui, "LiveSession", lambda *args, **kwargs: None)
    monkeypatch.setattr(gui, "provider_for", lambda translator: (None, "No key."))
    asked = []

    class Ready:
        def ready(self, tell, threads, line_closing_silence):
            asked.append((threads, line_closing_silence))

    assert settings["recognition"]["line_closing_silence"] == 1.2  # Settings Contract row 19 (Josh, 2026-12-13)
    settings["recognition"]["threads"] = 1
    gui.session_maker(queue.Queue(), Ready(), tmp_path, None)(settings, lambda text: None)
    assert asked == [(1, 1.2)]


def test_every_session_counts_into_the_one_usage_counter_the_app_made(settings, monkeypatch, tmp_path):
    """Each counter reads the counts file once and later writes its whole copy back, so two would lose counts."""
    given = []
    monkeypatch.setattr(gui, "LiveSession", lambda *args, **kwargs: given.append(kwargs["usage"]))
    monkeypatch.setattr(gui, "provider_for", lambda translator: (object(), ""))

    class Ready:
        def ready(self, tell, threads, line_closing_silence):
            return None

    usage = object()
    new_session = gui.session_maker(queue.Queue(), Ready(), tmp_path, usage)
    new_session(settings, lambda text: None)
    new_session(settings, lambda text: None)
    assert given == [usage, usage]


class FakePopup:
    def __init__(self):
        self.calls = []
        self.over = False  # whether the pointer is over the popup

    def open_at(self, pointer):
        self.calls.append(("open at", pointer))

    def show_state(self, state):
        self.calls.append(("show", state.kind))

    def take_keyboard(self):
        self.calls.append(("keyboard",))

    def withdraw(self):
        self.calls.append(("withdraw",))

    def covers(self, point):
        return self.over


class FakeFlow:
    def __init__(self):
        self.windows = []

    def look_up(self, window):
        self.windows.append(window)


def test_a_lookup_remembers_the_program_in_front_and_opens_its_popup_by_the_pointer_once(qapp):
    """The popup takes the keyboard only once the selection is read, so the reading never finds the popup itself."""
    from realtime_subtitles.app.lookups import READING, TRANSLATED, TRANSLATING, LookupState

    popup, flow, given = FakePopup(), FakeFlow(), []
    link = gui.LookupLink(flow, popup, pointer=lambda: "the pointer", foreground=lambda: 4242, give_focus=given.append)
    link.look_up()
    for kind in (READING, TRANSLATING, TRANSLATED):
        link.show(LookupState(1, kind, "look this up"))

    assert flow.windows == [4242]  # the flow copies only from the program that was in front
    assert popup.calls == [("open at", "the pointer"), ("show", READING), ("show", TRANSLATING), ("keyboard",),
                           ("show", TRANSLATED)]
    link.give_back()
    assert given == [4242]


def test_the_loaded_model_closes_lines_after_the_silence_the_app_asks_for():
    # A value other than sherpa-onnx's own 1.2 s shows the app's number is the one in force.
    spec = gui.models.load_model_spec()
    if gui.models.check_files(spec, gui.models.model_dir(spec)):
        pytest.skip("the chosen model is not in the data folder")
    engines = SpeechModel().ready(lambda text: None, 1, 0.9)
    assert round(engines.recognizer.config.endpoint_config.rule2.min_trailing_silence, 3) == 0.9


def test_the_program_with_no_command_opens_the_app(monkeypatch):
    opened = []
    monkeypatch.setattr(gui, "run_app", lambda: opened.append(True) or 0)
    assert main.main([]) == 0 and opened == [True]


class RunningApp:
    """Stands in for the one QApplication a process may hold: its exec() runs the test's steps, not the event loop."""

    def __init__(self, qapp, steps):
        self._qapp, self.exec = qapp, steps

    def __call__(self, argv):
        return self

    def __getattr__(self, name):
        return getattr(self._qapp, name)


def test_a_source_flipped_anywhere_shows_alike_on_the_window_in_the_tray_and_in_settings(qapp, monkeypatch, tmp_path):
    """The M5 gate on source switches, through run_app itself: only its wiring lets Settings follow the others."""
    from realtime_subtitles.app import controller as controllers
    from realtime_subtitles.infra.log import stop_log_file
    from realtime_subtitles.ui import (hotkeys, lookup_history, lookup_popup, model_download_window, settings_window,  # noqa: F401
                                       subtitle_window, switch_translator, test_my_pc_window)  # loaded before the stand-in

    made = {}
    build, build_settings = controllers.Controller, settings_window.SettingsWindow

    def keep(name, thing):
        made[name] = thing
        return thing

    def steps():
        controller, settings = made["controller"], made["settings"]
        boxes = next(page for page in settings.pages if page.title == "Sources").source_boxes
        wanted = {PC_AUDIO: True, MICROPHONE: True}

        def flipped(source, flip):
            flip()
            wanted[source] = not wanted[source]
            assert [*shown_sources(controller), {name: box.isChecked() for name, box in boxes.items()}] == [wanted] * 3

        for source in (PC_AUDIO, MICROPHONE):
            flipped(source, controller.window.source_buttons[source].click)
            flipped(source, controller.tray._sources[source].trigger)
            flipped(source, boxes[source].click)
        flipped(MICROPHONE, lambda: controller.hotkeys.pressed.emit("toggle_microphone"))
        controller.quit()
        controller.wait_idle()
        controller.tray.icon.hide()
        return 0

    monkeypatch.setenv("APPDATA", str(tmp_path / "settings"))  # the user's own settings are never read or written
    monkeypatch.setenv("RTS_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr("PySide6.QtWidgets.QApplication", RunningApp(qapp, steps))
    monkeypatch.setattr(controllers, "Controller", lambda *args: keep("controller", build(*args)))
    monkeypatch.setattr(settings_window, "SettingsWindow", lambda settings: keep("settings", build_settings(
        settings, list_devices=lambda: [], meter=QuietMeter(), keys=NoKeys())))
    monkeypatch.setattr(hotkeys, "HotkeyHost", FakeHotkeys)
    monkeypatch.setattr(gui, "start_interface_language", lambda app, settings: None)
    monkeypatch.setattr(gui, "plan_download", lambda: SimpleNamespace(needed=False))
    try:
        assert gui.run_app([]) == 0
        qapp.processEvents()
    finally:
        stop_log_file()


def test_a_session_s_translator_is_the_chosen_provider_with_its_model_region_and_base_url(settings, monkeypatch, tmp_path):
    asked = []
    from realtime_subtitles.app import translate

    monkeypatch.setattr(translate, "chosen_provider", lambda *choice: asked.append(choice) or (None, "No key."))
    monkeypatch.setattr(gui, "LiveSession", lambda *args, **kwargs: None)

    class Ready:
        def ready(self, tell, threads, line_closing_silence):
            return None

    settings["translator"].update(provider="custom", models={"custom": "local-model", "openai": "another-model"},
                                  base_url="http://localhost:11434/v1", region="")
    told = []
    gui.session_maker(queue.Queue(), Ready(), tmp_path, None)(settings, told.append)
    assert asked == [("custom", "local-model", "", "http://localhost:11434/v1")]
    assert told == ["No key. Original subtitles continue without translation."]


def test_the_defaults_name_no_model_region_or_base_url_so_each_preset_s_own_is_used():
    translator = load_defaults()["translator"]
    assert (translator["models"], translator["region"], translator["base_url"]) == ({}, "", "")


@pytest.mark.parametrize("language, save", [(SIMPLIFIED, "保存"), (TRADITIONAL, "儲存")])
def test_the_app_starts_in_the_language_settings_pick_and_qt_s_own_buttons_follow(qapp, language, save):
    """Issue #5: our words from the catalogs, Qt's standard buttons from Qt's own Chinese catalog."""
    settings = copy.deepcopy(load_defaults())
    settings["interface"]["language"] = language
    translator = gui.start_interface_language(qapp, settings)
    try:
        assert wording.language() == language
        assert QCoreApplication.translate("QPlatformTheme", "Save") == save
    finally:
        qapp.removeTranslator(translator)


def test_in_english_no_catalog_and_no_qt_translator_is_loaded(qapp):
    settings = copy.deepcopy(load_defaults())
    settings["interface"]["language"] = ENGLISH
    assert gui.start_interface_language(qapp, settings) is None
    assert wording.language() == ENGLISH and QCoreApplication.translate("QPlatformTheme", "Save") == "Save"


def test_by_default_the_interface_follows_windows():
    assert load_defaults()["interface"]["language"] == FOLLOW_WINDOWS


def test_through_the_copy_offer_and_the_copy_the_program_keeps_the_keyboard(qapp):
    """In WeChat a copy after an offer that took the keyboard copied nothing, while Yes, never asked, worked
    (Josh, 2026-12-19)."""
    from realtime_subtitles.app.lookups import ASK_COPY, COPYING, READING, TRANSLATED, TRANSLATING, LookupState

    popup = FakePopup()
    link = gui.LookupLink(FakeFlow(), popup, pointer=lambda: "the pointer", foreground=lambda: 4242,
                          give_focus=lambda window: None)
    link.look_up()
    for kind in (READING, ASK_COPY, COPYING, TRANSLATING, TRANSLATED):
        link.show(LookupState(1, kind))

    assert popup.calls == [("open at", "the pointer"), ("show", READING), ("show", ASK_COPY), ("show", COPYING),
                           ("show", TRANSLATING), ("keyboard",), ("show", TRANSLATED)]


def offer_link(front: list, held: set, popup=None):
    """A link whose lookup, from window 4242, waits at the copy offer."""
    from realtime_subtitles.app.lookups import ASK_COPY, READING, LookupState

    link = gui.LookupLink(FakeFlow(), popup or FakePopup(), pointer=lambda: "the pointer", foreground=lambda: front[0],
                          give_focus=lambda window: None, key_down=lambda code: code in held)
    link.look_up()
    link.show(LookupState(1, READING))
    link.show(LookupState(1, ASK_COPY))
    return link


@pytest.mark.parametrize("front_now, pressed, over, withdrawn", [
    (4242, set(), False, False),  # the program still in front, nothing pressed
    (0, set(), False, False),  # Windows between two windows: none in front
    (777, set(), False, True),  # another program came to the front
    (4242, {front.VK_LBUTTON}, False, True),  # a click elsewhere
    (4242, {front.VK_RBUTTON}, False, True),
    (4242, {front.VK_LBUTTON}, True, False),  # a click on the popup: its own buttons
    (4242, {front.VK_ESCAPE}, True, True),  # Esc, wherever the pointer is
])
def test_while_the_offer_waits_esc_a_click_elsewhere_or_another_program_withdraws_it(qapp, front_now, pressed,
                                                                                   over, withdrawn):
    """The offer holds no keyboard, so it cannot close by losing it, as the popup does elsewhere: the link
    watches for what would have taken it."""
    popup, at_front, held = FakePopup(), [4242], set()
    link = offer_link(at_front, held, popup)
    assert link.watching_offer()
    popup.over = over
    at_front[0] = front_now
    held.update(pressed)
    link.check_offer()
    assert (("withdraw",) in popup.calls) == withdrawn and link.watching_offer() == (not withdrawn)


def test_a_button_or_key_already_held_as_the_offer_opens_does_not_withdraw_it(qapp):
    popup, held = FakePopup(), {front.VK_LBUTTON, front.VK_ESCAPE}
    link = offer_link([4242], held, popup)
    link.check_offer()
    assert ("withdraw",) not in popup.calls
    held.clear()
    link.check_offer()
    held.add(front.VK_ESCAPE)  # pressed again: now it counts
    link.check_offer()
    assert ("withdraw",) in popup.calls


class FakeHistory:
    def __init__(self):
        self.added = []

    def add(self, text, translation):
        self.added.append((text, translation))


def test_each_translation_the_popup_shows_goes_into_the_history(qapp):
    """Only what was shown: a lookup a newer one replaced never reaches the popup, and neither does it the
    history (F5)."""
    from realtime_subtitles.app.lookups import NOT_TRANSLATED, READING, TRANSLATED, TRANSLATING, LookupState

    history = FakeHistory()
    link = gui.LookupLink(FakeFlow(), FakePopup(), pointer=lambda: "the pointer", foreground=lambda: 4242,
                          give_focus=lambda window: None, history=history)
    link.look_up()
    for state in (LookupState(1, READING), LookupState(1, TRANSLATING, "look this up"),
                  LookupState(1, TRANSLATED, "look this up", "查一下"), LookupState(2, NOT_TRANSLATED, "failed")):
        link.show(state)
    assert history.added == [("look this up", "查一下")]


def test_once_the_offer_is_answered_the_watch_stops(qapp):
    from realtime_subtitles.app.lookups import COPYING, LookupState

    link = offer_link([4242], set())
    link.show(LookupState(1, COPYING))
    assert not link.watching_offer()
