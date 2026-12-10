"""Two global hotkeys, configurable; a combination Windows refuses is reported (DI4)."""

import ctypes

import pytest

from realtime_subtitles.ui.hotkeys import MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, WM_HOTKEY, HotkeyHost, from_qt, parse

RARE = "Ctrl+Alt+Shift+F11"  # unlikely to be held by any other program on a test PC


@pytest.mark.parametrize("text, wanted", [
    ("Ctrl+Alt+S", (MOD_CONTROL | MOD_ALT, ord("S"))),
    ("ctrl + shift + 5", (MOD_CONTROL | MOD_SHIFT, ord("5"))),
    ("Win+F9", (MOD_WIN, 0x78)),
    ("Alt+Space", (MOD_ALT, 0x20)),
])
def test_a_combination_is_read_as_windows_modifiers_and_key(text, wanted):
    assert parse(text) == wanted


@pytest.mark.parametrize("text", ["S", "Shift+S", "Ctrl+Alt", "Ctrl+Alt+S+T", "Ctrl+Alt+Ä", "", "Hyper+S"])
def test_a_combination_that_would_steal_typing_or_cannot_be_read_is_refused(text):
    assert parse(text) is None


def test_a_registered_hotkey_reports_its_name_when_pressed(qapp):
    host, heard = HotkeyHost(), []
    host.pressed.connect(heard.append)
    assert host.register("show_hide_window", RARE) is None
    ctypes.windll.user32.PostMessageW(int(host.winId()), WM_HOTKEY, host.hotkey_id("show_hide_window"), 0)
    qapp.processEvents()
    host.unregister_all()
    assert heard == ["show_hide_window"]


def test_a_combination_already_taken_is_reported_and_the_user_picks_another(qapp):
    owner, second = HotkeyHost(), HotkeyHost()
    try:
        assert owner.register("start_stop_session", RARE) is None
        problem = second.register("start_stop_session", RARE)
        assert problem is not None and RARE in problem and "another" in problem
    finally:
        owner.unregister_all()
        second.unregister_all()


def test_a_combination_that_cannot_be_read_is_reported_without_asking_windows(qapp):
    problem = HotkeyHost().register("start_stop_session", "Shift+S")
    assert problem is not None and "Shift+S" in problem


def test_changing_a_hotkey_frees_the_old_combination(qapp):
    host, other = HotkeyHost(), HotkeyHost()
    try:
        assert host.register("show_hide_window", RARE) is None
        assert host.register("show_hide_window", "Ctrl+Alt+Shift+F12") is None
        assert other.register("start_stop_session", RARE) is None  # free again
    finally:
        host.unregister_all()
        other.unregister_all()


@pytest.mark.parametrize("qt, ours", [
    ("Ctrl+Alt+S", "Ctrl+Alt+S"), ("Meta+F9", "Win+F9"), ("Ctrl+Alt+PgUp", "Ctrl+Alt+PageUp"),
    ("Ctrl+Alt+PgDown", "Ctrl+Alt+PageDown"), ("Ctrl+Ins", "Ctrl+Insert"), ("Ctrl+Alt+Del", "Ctrl+Alt+Delete"),
    ("Ctrl+Shift+Space", "Ctrl+Shift+Space"),
])
def test_a_combination_recorded_by_qt_is_written_the_way_the_hotkeys_read_it(qt, ours):
    assert from_qt(qt) == ours and parse(ours) is not None
