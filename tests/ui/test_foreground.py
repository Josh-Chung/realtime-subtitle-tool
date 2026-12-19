from realtime_subtitles.ui import foreground


def test_the_style_that_leaves_the_program_in_front_is_added_and_removed_alone():
    """WinUser.h, Windows SDK 10.0.26100.0: GWL_EXSTYLE (-20), WS_EX_NOACTIVATE 0x08000000."""
    assert (foreground.GWL_EXSTYLE, foreground.WS_EX_NOACTIVATE) == (-20, 0x08000000)
    tool_window_on_top = 0x00000080 | 0x00000008  # WS_EX_TOOLWINDOW | WS_EX_TOPMOST: kept as they are
    assert foreground.no_activate_style(tool_window_on_top, True) == tool_window_on_top | 0x08000000
    assert foreground.no_activate_style(tool_window_on_top | 0x08000000, False) == tool_window_on_top
    assert foreground.no_activate_style(tool_window_on_top, False) == tool_window_on_top
