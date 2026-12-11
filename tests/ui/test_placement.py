"""Where the subtitle window goes: remembered per monitor setup, back on the main screen when lost (DI1)."""

from realtime_subtitles.ui.placement import Screen, default_rect, place, setup_key

MAIN = Screen(0, 0, 1920, 1032, 1.25, True)  # available area: the taskbar is left out
SIDE = Screen(-1600, 100, 1600, 900, 1.0, False)
MARGIN = 32


def test_reset_puts_the_window_at_the_bottom_center_of_the_main_screen():
    assert default_rect([SIDE, MAIN], 1152, 200, MARGIN) == (384, 800, 1152, 200)


def test_a_window_wider_than_the_main_screen_is_narrowed_to_fit():
    assert default_rect([MAIN], 2500, 200, MARGIN) == (0, 800, 1920, 200)


def test_a_saved_position_for_this_monitor_setup_is_used():
    key = setup_key([MAIN, SIDE])
    assert place({key: [-1400, 700, 1000, 180]}, [MAIN, SIDE], 1152, 200, MARGIN) == (-1400, 700, 1000, 180)


def test_the_setup_key_ignores_the_order_screens_are_listed_in():
    assert setup_key([MAIN, SIDE]) == setup_key([SIDE, MAIN])


def test_another_monitor_setup_or_display_scale_has_its_own_position():
    rescaled = Screen(0, 0, 1920, 1032, 1.5, True)
    assert len({setup_key([MAIN, SIDE]), setup_key([MAIN]), setup_key([rescaled, SIDE])}) == 3


def test_with_the_side_monitor_unplugged_the_window_comes_back_to_the_main_screen():
    with_side = setup_key([MAIN, SIDE])
    saved = {with_side: [-1400, 700, 1000, 180]}
    assert place(saved, [MAIN], 1152, 200, MARGIN) == default_rect([MAIN], 1152, 200, MARGIN)


def test_a_saved_position_on_no_connected_screen_moves_onto_the_main_screen():
    key = setup_key([MAIN, SIDE])
    saved = {key: [5000, 3000, 1000, 180]}  # this setup, but nowhere on it
    assert place(saved, [MAIN, SIDE], 1152, 200, MARGIN) == default_rect([MAIN, SIDE], 1152, 200, MARGIN)


def test_a_damaged_saved_position_is_ignored():
    key = setup_key([MAIN])
    for damaged in (["a", "b"], [1, 2, 3], "100,200", [0, 0, -5, 100]):
        assert place({key: damaged}, [MAIN], 1152, 200, MARGIN) == default_rect([MAIN], 1152, 200, MARGIN)
