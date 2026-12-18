"""The subtitle window: always on top, click-through when locked, painted from the model in the live Look (DI1-DI3, V1)."""

from dataclasses import replace

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QColor, QEnterEvent, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionButton

from realtime_subtitles.pipeline.coordinator import NOT_TRANSLATED, TRANSLATED, Line
from realtime_subtitles.pipeline.stream_worker import FALLING_BEHIND, StreamNotice
from realtime_subtitles.recognition.engine import FINAL, MICROPHONE, PARTIAL, PC_AUDIO, RecognitionEvent
from realtime_subtitles.ui import theme, tokens
from realtime_subtitles.ui.subtitle_model import SubtitleModel
from realtime_subtitles.ui.placement import setup_key
from realtime_subtitles.ui.subtitle_window import PLACEMENT_SETTLE_MS, SubtitleWindow, screens_now
from realtime_subtitles.ui.typeface import load_bundled_fonts
from realtime_subtitles.ui.win32_flags import is_click_through, is_topmost


def line(number, text, source=PC_AUDIO, **changes):
    return replace(Line(number, RecognitionEvent(FINAL, text, source, number * 3.0, number * 3.0 + 2.0, "")), **changes)


def busy_model():
    """Every kind of row and a status mark."""
    model = SubtitleModel(pairs=5)
    model.set_saving(transcript=True, audio=True)
    model.handle(line(1, "这个 PR 我等下 review", MICROPHONE, translation="I'll review this PR in a moment.", status=TRANSLATED))
    model.handle(line(2, "So the main idea is to start small.", status=NOT_TRANSLATED))
    model.handle(line(3, "and the first step"))  # translation still out: "..."
    model.handle(line(4, "is to write one test.", translation="第一步是写一个测试。", status=TRANSLATED))  # the newest pair
    model.handle(RecognitionEvent(PARTIAL, "then we watch it fail", PC_AUDIO, 15.0, 16.0, ""))
    model.handle(StreamNotice(PC_AUDIO, FALLING_BEHIND, "PC audio is falling behind"))
    return model


@pytest.fixture
def window(qapp):
    load_bundled_fonts()
    shown = SubtitleWindow(busy_model(), theme.load_look("dark_glass"))
    shown.setGeometry(120, 120, 900, 520)
    shown.set_running(True)  # a session is on: nothing dimmed
    shown.show()
    qapp.processEvents()
    yield shown
    shown.close()
    qapp.processEvents()


def picture(window, qapp):
    qapp.processEvents()
    return window.grab().toImage()


def panel_pixel(image):
    return image.pixelColor(image.width() // 100, image.height() // 2)  # inside the padding, clear of text


def close_to(color, hex_value, alpha=None, slack=3):
    wanted = [int(hex_value[i:i + 2], 16) for i in (1, 3, 5)]
    near = all(abs(a - b) <= slack for a, b in zip((color.red(), color.green(), color.blue()), wanted))
    return near and (alpha is None or abs(color.alpha() - alpha) <= slack)


def count_of(image, hex_value):
    wanted = [int(hex_value[i:i + 2], 16) for i in (1, 3, 5)]
    return sum(
        1 for y in range(0, image.height(), 2) for x in range(0, image.width(), 2)
        if (c := image.pixelColor(x, y)).alpha() == 255 and abs(c.red() - wanted[0]) <= 2
        and abs(c.green() - wanted[1]) <= 2 and abs(c.blue() - wanted[2]) <= 2
    )


def count_far_from(image, hex_value):
    """Pixels clearly not the panel: text, at any strength."""
    panel = [int(hex_value[i:i + 2], 16) for i in (1, 3, 5)]
    far = 0
    for y in range(0, image.height(), 2):
        for x in range(0, image.width(), 2):
            color = image.pixelColor(x, y)
            far += sum(abs(a - b) for a, b in zip((color.red(), color.green(), color.blue()), panel)) > 120
    return far


def test_the_window_stays_on_top_and_is_click_through_only_while_locked(window, qapp):
    window_id = int(window.winId())
    assert is_topmost(window_id) and not is_click_through(window_id)
    window.set_locked(True)
    qapp.processEvents()
    assert is_topmost(window_id) and is_click_through(window_id) and window.isVisible()
    window.set_locked(False)
    qapp.processEvents()
    assert is_topmost(window_id) and not is_click_through(window_id)


def test_unlocked_shows_start_and_stop_and_locked_hides_them(window, qapp):
    assert window.start_button.isVisible() and window.stop_button.isVisible()
    window.set_locked(True)
    assert not window.start_button.isVisible() and not window.stop_button.isVisible()


def mouse(window, over: bool) -> None:
    """The mouse arrives over the window, or leaves it, without moving the real cursor."""
    if over:
        inside = QPointF(10, 10)
        QApplication.sendEvent(window, QEnterEvent(inside, inside, QPointF(window.mapToGlobal(QPoint(10, 10)))))
    else:
        QApplication.sendEvent(window, QEvent(QEvent.Type.Leave))


def test_outline_only_shows_start_and_stop_only_while_the_mouse_is_over_the_window(window):
    mouse(window, over=False)
    window.set_look(theme.load_look("outline_only"))
    assert not window.start_button.isVisible() and not window.stop_button.isVisible()  # nothing over the video
    mouse(window, over=True)
    assert window.start_button.isVisible() and window.stop_button.isVisible()
    mouse(window, over=False)
    assert not window.start_button.isVisible() and not window.stop_button.isVisible()
    window.set_locked(True)
    mouse(window, over=True)
    assert not window.start_button.isVisible()  # locked hides them on every theme


def test_outline_only_keeps_start_and_stop_while_stopped_so_the_user_sees_it_is_ready(window):
    mouse(window, over=False)
    window.set_look(theme.load_look("outline_only"))
    window.set_running(False)
    assert window.start_button.isVisible() and window.stop_button.isVisible()
    window.set_running(True)  # a session is on: off the video
    assert not window.start_button.isVisible()
    window.set_running(False)
    assert window.start_button.isVisible() and window.stop_button.isVisible()


@pytest.mark.parametrize("name", [name for name in theme.THEMES if name != "outline_only"])
def test_every_other_theme_keeps_start_and_stop_with_the_mouse_away(window, name):
    mouse(window, over=False)
    window.set_look(theme.load_look("outline_only"))
    window.set_look(theme.load_look(name))
    assert window.start_button.isVisible() and window.stop_button.isVisible()
    mouse(window, over=True)
    mouse(window, over=False)
    assert window.start_button.isVisible() and window.stop_button.isVisible()


def test_start_and_stop_ask_the_app_and_only_the_one_that_applies_is_enabled(window):
    asked = []
    window.start_requested.connect(lambda: asked.append("start"))
    window.stop_requested.connect(lambda: asked.append("stop"))
    window.set_running(False)
    assert window.start_button.isEnabled() and not window.stop_button.isEnabled()
    window.start_button.click()
    window.set_running(True)
    assert not window.start_button.isEnabled() and window.stop_button.isEnabled()
    window.stop_button.click()
    assert asked == ["start", "stop"]


def test_a_theme_change_reaches_the_live_window_without_a_restart(window, qapp):
    assert close_to(panel_pixel(picture(window, qapp)), "#231A1B", alpha=round(0.85 * 255))  # Dark glass: plum_12 at 0.85
    window.set_look(theme.load_look("high_contrast"))
    assert close_to(panel_pixel(picture(window, qapp)), "#000000", alpha=255)


@pytest.mark.parametrize("start", [name for name in theme.THEMES if name != "high_contrast"])
def test_a_theme_change_reaches_the_screen_not_only_the_window_s_own_picture(window, qapp, start):
    """grab() paints the window afresh, so only the screen shows what the user sees."""
    window.set_look(theme.load_look(start))
    QTest.qWait(300)
    window.set_look(theme.load_look("high_contrast"))  # opaque black: nothing behind the window shows through
    QTest.qWait(300)
    screen = qapp.primaryScreen()
    spot = window.mapToGlobal(QPoint(window.width() // 100, window.height() // 2)) - screen.geometry().topLeft()
    assert close_to(screen.grabWindow(0, spot.x(), spot.y(), 1, 1).toImage().pixelColor(0, 0), "#000000")


@pytest.mark.parametrize("name", theme.THEMES)
def test_a_disabled_button_is_painted_in_its_theme_s_colors_as_see_through_as_its_panel(window, qapp, name):
    window.set_look(theme.load_look(name))
    window.set_running(False)  # Stop is the disabled one
    shot = picture(window, qapp)
    ratio = shot.devicePixelRatio()
    stop = window.stop_button
    edge = stop.mapTo(window, QPoint(2, stop.height() // 2))  # inside the button, clear of its word
    box = QRect(stop.mapTo(window, QPoint(0, 0)), stop.size())
    opacity = max(window.look.background_opacity, tokens.OPACITY_BACKGROUND_RANGE[0])
    for backdrop in ("#000000", "#FFFFFF"):
        image = QImage(shot.size(), QImage.Format.Format_RGB32)
        image.setDevicePixelRatio(ratio)  # the window's own scale, so the picture lands pixel for pixel
        image.fill(QColor(backdrop))
        painter = QPainter(image)
        painter.drawImage(0, 0, shot)
        painter.end()
        panel = panel_pixel(image)
        fill = QColor(window.look.disabled_surface)
        expected = QColor(*(round(opacity * a + (1 - opacity) * b) for a, b in zip(fill.getRgb()[:3], panel.getRgb()[:3])))
        assert close_to(image.pixelColor(round(edge.x() * ratio), round(edge.y() * ratio)), expected.name()), (name, backdrop)
        word = QColor(window.look.disabled_text)
        pixels = [image.pixelColor(x, y) for x in range(round(box.left() * ratio), round(box.right() * ratio))
                  for y in range(round(box.top() * ratio), round(box.bottom() * ratio))]
        assert any(close_to(pixel, word.name(), slack=6) for pixel in pixels), (name, backdrop)  # the word is drawn in it


@pytest.mark.parametrize("name", theme.THEMES)
def test_an_enabled_button_deepens_one_step_under_the_mouse_and_the_pointer_stays_an_arrow(window, qapp, name):
    """Issue #3: Start and Stop show they can be clicked by a hover color; the arrow stays, as Windows advises.

    Each button is painted through its style, at rest and as if the mouse were over it. Qt 6.12 lets only a real
    mouse put a button with a style-sheet hover rule under the mouse -- a test can neither set
    it nor send it without moving the user's pointer -- so the live window is checked by hand.
    """
    window.set_look(theme.load_look(name))
    window.set_running(False)  # Start is the enabled one
    qapp.processEvents()
    start, stop, colors = window.start_button, window.stop_button, theme.settings_colors()

    def fill(button, hovered: bool) -> QColor:
        option = QStyleOptionButton()
        button.initStyleOption(option)
        if hovered:
            option.state |= QStyle.StateFlag.State_MouseOver
        image = QImage(button.size(), QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        button.style().drawControl(QStyle.ControlElement.CE_PushButton, option, painter, button)
        painter.end()
        return image.pixelColor(2, button.height() // 2)  # inside the button, clear of its word

    assert close_to(fill(start, hovered=False), colors["accent_control"]), name
    assert close_to(fill(start, hovered=True), colors["accent_control_hover"]), name
    assert start.cursor().shape() == Qt.CursorShape.ArrowCursor
    assert close_to(fill(stop, hovered=True), fill(stop, hovered=False).name()), name  # a button that cannot be clicked does not answer


def full_model():
    """Three finished pairs, one line each: a running session's full window."""
    model = SubtitleModel(pairs=3)
    model.handle(line(1, "这个 PR 我等下 review", MICROPHONE, translation="I'll review this PR in a moment.", status=TRANSLATED))
    model.handle(line(2, "So the main idea is to start small.", translation="所以主要的想法是从小处开始。", status=TRANSLATED))
    model.handle(line(3, "is to write one test.", translation="第一步是写一个测试。", status=TRANSLATED))
    return model


@pytest.mark.parametrize("state", ["stopped", "running, mouse away", "locked"])
@pytest.mark.parametrize("name", theme.THEMES)
def test_a_full_window_has_as_much_space_above_its_first_line_as_below_its_last(qapp, name, state):
    """Josh's review: the lines start right under the button band, and the bottom keeps the same space."""
    load_bundled_fonts()
    shown = SubtitleWindow(full_model(), theme.load_look(name))
    shown.set_running(state != "stopped")
    shown.set_locked(state == "locked")
    mouse(shown, over=False)
    shown.setGeometry(120, 120, 900, shown.natural_height())
    blocks = []
    painted = shown._paint_block

    def spy(painter, text, font, color, area, bottom, tag=None):
        top = painted(painter, text, font, color, area, bottom, tag)
        blocks.append((top, bottom))
        return top

    shown._paint_block = spy
    shown.show()
    picture(shown, qapp)
    shown.close()
    above = min(top for top, _ in blocks)
    below = shown.height() - max(bottom for _, bottom in blocks)
    space = shown._space["space_panel_padding"] + shown._band_height(True)
    assert above == pytest.approx(space, abs=1) and below == pytest.approx(space, abs=1), (above, below)


def test_a_background_opacity_change_reaches_the_live_window(window, qapp):
    window.set_look(theme.load_look("dark_glass", {"background_opacity": 0.5}))
    assert close_to(panel_pixel(picture(window, qapp)), "#231A1B", alpha=round(0.5 * 255))


@pytest.mark.parametrize("name", theme.THEMES)
def test_every_theme_paints_the_lines_in_its_own_colors(window, qapp, name):
    look = theme.load_look(name)
    window.set_look(look)
    image = picture(window, qapp)
    assert count_of(image, look.original) > 50 and count_of(image, look.translation) > 50


def test_a_user_line_color_reaches_the_live_window(window, qapp):
    window.set_look(theme.load_look("dark_glass", {"translation_color": "#7FB0D0"}))
    assert count_of(picture(window, qapp), "#7FB0D0") > 50


def test_outline_only_unlocked_keeps_a_faint_panel_to_grab_and_none_once_locked(window, qapp):
    window.set_look(theme.load_look("outline_only"))
    assert panel_pixel(picture(window, qapp)).alpha() > 0  # a fully clear pixel would let the click through
    window.set_locked(True)
    assert panel_pixel(picture(window, qapp)).alpha() == 0


def test_hiding_the_source_marks_changes_what_is_painted(window, qapp):
    with_marks = picture(window, qapp)
    window.set_show_source_marks(False)
    assert picture(window, qapp) != with_marks


def test_reset_position_lands_at_the_bottom_center_of_the_main_screen(window, qapp):
    window.reset_position()
    qapp.processEvents()
    main = next(screen for screen in screens_now() if screen.primary)
    rect = window.geometry()
    assert abs((rect.x() + rect.width() / 2) - (main.x + main.width / 2)) <= 1
    assert rect.y() + rect.height() == main.y + main.height - theme.layout()["space_window_margin"]
    assert rect.height() == window.natural_height()


def test_a_remembered_place_for_this_monitor_setup_is_used(window, qapp):
    main = next(screen for screen in screens_now() if screen.primary)
    wanted = [main.x + 40, main.y + 60, 700, 240]
    window.place({setup_key(screens_now()): wanted})
    rect = window.geometry()
    assert [rect.x(), rect.y(), rect.width(), rect.height()] == wanted


def test_a_remembered_place_on_no_connected_screen_comes_back_to_the_main_screen(window, qapp):
    window.place({setup_key(screens_now()): [-90000, -90000, 700, 240]})
    placed = window.geometry()
    window.reset_position()
    assert window.geometry() == placed


def test_a_moved_window_reports_its_new_place_once_it_settles(window, qapp):
    reported = []
    window.placement_changed.connect(lambda key, rect: reported.append((key, rect)))
    main = next(screen for screen in screens_now() if screen.primary)
    window.move(main.x + 50, main.y + 70)
    QTest.qWait(PLACEMENT_SETTLE_MS + 200)
    assert reported and reported[-1][0] == setup_key(screens_now())
    assert reported[-1][1][:2] == [main.x + 50, main.y + 70]


def test_after_stop_the_window_keeps_the_last_lines_dimmed(window, qapp):
    look = window.look
    assert count_of(picture(window, qapp), look.original) > 50
    window.set_running(False)
    image = picture(window, qapp)
    assert count_of(image, look.original) == 0  # no line at full strength
    assert count_far_from(image, look.surface) > 50  # but the lines are still there
    window.set_running(True)
    assert count_of(picture(window, qapp), look.original) > 50
