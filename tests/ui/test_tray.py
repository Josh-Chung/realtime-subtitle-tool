"""The tray menu: every DI4 item, each telling the app, each showing the current state."""

import numpy as np
import pytest
from PySide6.QtWidgets import QSystemTrayIcon

from realtime_subtitles.recognition.engine import MICROPHONE, PC_AUDIO
from realtime_subtitles.ui.tray import Tray
from tests.ui.test_subtitle_window import grey

ITEMS = ["Start session", "Switch translator...", "PC audio", "Microphone", "One sentence per line", "Show subtitle window",
         "Lock window", "Reset position", "Save transcript",
         "Save audio (MP3)", "Save lookups", "Open save folder", "Lookups...", "Settings...", "Test my PC", "Quit"]


def labels(tray):
    return [action.text() for action in tray.menu.actions() if not action.isSeparator()]


def action(tray, text):
    return next(item for item in tray.menu.actions() if item.text() == text)


@pytest.fixture
def tray(qapp):
    made = Tray()
    made.set_state(running=False, sources={PC_AUDIO: True, MICROPHONE: True}, locked=False, transcript=False, audio=False,
                   one_sentence=True, lookups=False, shown=True)
    return made


def test_the_menu_holds_every_item_in_order(tray):
    assert labels(tray) == ITEMS


def test_the_menu_shows_the_current_state(tray):
    tray.set_state(running=True, sources={PC_AUDIO: True, MICROPHONE: False}, locked=True, transcript=True, audio=False,
                   one_sentence=False, lookups=True, shown=False)
    assert labels(tray)[0] == "Stop session"
    checked = {item.text(): item.isChecked() for item in tray.menu.actions() if item.isCheckable()}
    assert checked == {"PC audio": True, "Microphone": False, "One sentence per line": False,
                       "Show subtitle window": False, "Lock window": True,
                       "Save transcript": True, "Save audio (MP3)": False, "Save lookups": True}


@pytest.mark.parametrize("text", ["PC audio", "Microphone"])
def test_a_source_s_item_shows_on_from_off_without_color(tray, qapp, text):
    """The M5 gate on source switches, H5: in a greyscale copy, an item that is on has a check mark, one off has none."""
    tray.menu.ensurePolished()
    tray.menu.resize(tray.menu.sizeHint())
    place = tray.menu.actionGeometry(action(tray, text))
    pictures = {}
    for on in (True, False):
        action(tray, text).setChecked(on)
        pictures[on] = grey(tray.menu.grab(place).toImage())
    changed = np.abs(pictures[True] - pictures[False]) > 255 // 3  # a third of the grey range: ink, not a tint
    rows, columns = np.nonzero(changed)
    assert len(rows) >= 20, len(rows)  # a mark's worth of pixels
    assert columns.max() < changed.shape[1] / 3  # in the column before the words


def test_showing_the_state_tells_the_app_nothing(tray):
    heard = []
    for signal in (tray.source_toggled, tray.one_sentence_toggled, tray.window_shown_toggled, tray.lock_toggled, tray.transcript_toggled,
                   tray.audio_toggled, tray.lookups_saving_toggled):
        signal.connect(lambda *args: heard.append(args))
    tray.set_state(running=True, sources={PC_AUDIO: False, MICROPHONE: False}, locked=True, transcript=True, audio=True,
                   one_sentence=False, lookups=True, shown=False)
    assert heard == []


def test_each_item_tells_the_app(tray):
    heard = []
    tray.start_stop.connect(lambda: heard.append("start_stop"))
    tray.source_toggled.connect(lambda source, on: heard.append((source, on)))
    tray.one_sentence_toggled.connect(lambda on: heard.append(("one_sentence", on)))
    tray.window_shown_toggled.connect(lambda on: heard.append(("shown", on)))
    tray.lock_toggled.connect(lambda on: heard.append(("lock", on)))
    tray.reset_position.connect(lambda: heard.append("reset"))
    tray.transcript_toggled.connect(lambda on: heard.append(("transcript", on)))
    tray.audio_toggled.connect(lambda on: heard.append(("audio", on)))
    tray.lookups_saving_toggled.connect(lambda on: heard.append(("save lookups", on)))
    tray.open_save_folder.connect(lambda: heard.append("folder"))
    tray.open_lookups.connect(lambda: heard.append("lookups"))
    tray.open_settings.connect(lambda: heard.append("settings"))
    tray.test_my_pc.connect(lambda: heard.append("test"))
    tray.quit.connect(lambda: heard.append("quit"))
    for text in ITEMS:
        action(tray, text).trigger()
    assert heard == ["start_stop", (PC_AUDIO, False), (MICROPHONE, False), ("one_sentence", False), ("shown", False), ("lock", True), "reset",
                     ("transcript", True), ("audio", True), ("save lookups", True), "folder", "lookups", "settings", "test", "quit"]


def test_clicking_the_icon_brings_the_window_back(tray):
    heard = []
    tray.show_window.connect(lambda: heard.append("show"))
    tray.icon.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
    assert heard == ["show"]


def test_the_icon_is_drawn_and_named(tray):
    assert not tray.icon.icon().isNull() and tray.icon.toolTip() == "Realtime Subtitles"
    assert tray.icon.contextMenu() is tray.menu
