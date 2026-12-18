"""The subtitle window: always on top, click-through when locked, painted from the model in the live Look (DI1-DI3, V1)."""

from dataclasses import replace

import numpy as np
import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QEnterEvent, QFontMetricsF, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionButton

from realtime_subtitles.pipeline.coordinator import NOT_TRANSLATED, TRANSLATED, Line
from realtime_subtitles.pipeline.session import SessionStarted
from realtime_subtitles.pipeline.stream_worker import FALLING_BEHIND, StreamNotice
from realtime_subtitles.recognition.engine import FINAL, MICROPHONE, PARTIAL, PC_AUDIO, SHORT_LABELS, RecognitionEvent
from realtime_subtitles.ui import theme, tokens
from realtime_subtitles.ui.subtitle_model import (
    KEY_REJECTED_MARK, RECORDING, SAVING, SOURCE_OFF, STREAM_STOPPED, STREAM_TROUBLE, TRANSLATION_PAUSED, SubtitleModel,
)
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
        if painter is not None:  # painted, not only measured for a glide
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


# --- Lines glide, they never jump (issue #6, MOTION_SCROLL_MS) ----------------------------

@pytest.fixture
def glide_window(qapp):
    """A tall, locked window with room for every row, so the oldest line shown is never cut at the top."""
    load_bundled_fonts()
    shown = SubtitleWindow(SubtitleModel(pairs=5), theme.load_look("dark_glass"))
    shown.setGeometry(120, 120, 900, 520)
    shown.set_running(True)
    shown.set_locked(True)  # no buttons in the band: only lines are drawn
    shown.show()
    qapp.processEvents()
    yield shown
    shown.close()
    qapp.processEvents()


def text_pixels(window) -> tuple[np.ndarray, float]:
    """Which pixels hold text, and the window's scale.

    Taken from the window as it is drawn right now, without running Qt's event loop, so the
    picture right after a change is the one the eye sees first.
    """
    image = window.grab().toImage().convertToFormat(QImage.Format.Format_RGBA8888)
    raw = np.frombuffer(image.constBits(), np.uint8, image.sizeInBytes()).reshape(image.height(), image.bytesPerLine())
    pixels = raw[:, : image.width() * 4].reshape(image.height(), image.width(), 4)[..., :3].astype(int)
    panel = np.array(QColor(window.look.surface).getRgb()[:3])
    return np.abs(pixels - panel).sum(axis=2) > 120, image.devicePixelRatio()


def text_top(window) -> float:
    """Where the oldest line shown begins, in the window's pixels: the highest pixel row with text in it."""
    text, ratio = text_pixels(window)
    return np.nonzero(text.any(axis=1))[0][0] / ratio


def text_left(window) -> float:
    """Where the leftmost text begins, in the window's pixels."""
    text, ratio = text_pixels(window)
    return np.nonzero(text.any(axis=0))[0][0] / ratio


def show(window, *items) -> None:
    """Items reach the model, then the window is told once, as the UI pump does each tick."""
    for item in items:
        window.model.handle(item)
    window.refresh()


def settled_top(window) -> float:
    QTest.qWait(tokens.MOTION_SCROLL_MS + 150)
    return text_top(window)


FIRST = line(1, "So the main idea is to start small.", translation="所以主要的想法是从小处开始。", status=TRANSLATED)
SPEAKING = RecognitionEvent(PARTIAL, "and the first step", PC_AUDIO, 6.0, 7.0, "")


def test_a_sentence_turning_final_moves_nothing_above_it(glide_window):
    show(glide_window, FIRST, SPEAKING)
    before = settled_top(glide_window)
    show(glide_window, line(2, "and the first step"))  # its final; the translation still out: "..."
    assert abs(text_top(glide_window) - before) <= 1  # not at the change
    assert abs(settled_top(glide_window) - before) <= 1  # nor after: the partial kept a line for its translation


def test_a_new_line_moves_the_lines_above_it_up_in_a_glide_not_a_jump(glide_window):
    show(glide_window, FIRST)
    before = settled_top(glide_window)
    show(glide_window, SPEAKING)
    tops = []
    for step in range(7):  # the glide's own clock, set by hand, so a busy PC cannot skip past it
        glide_window._glide.setCurrentTime(tokens.MOTION_SCROLL_MS * step // 6)
        tops.append(text_top(glide_window))
    after = settled_top(glide_window)
    assert abs(tops[0] - before) <= 1  # nothing moves at the change itself
    assert after < before - 20  # the older pair ends higher, making room for the new line
    assert abs(tops[-1] - after) <= 1  # and the glide's end is that place
    assert all(later <= earlier + 1 for earlier, later in zip(tops, tops[1:]))  # only ever up
    assert sum(after + 2 < top < before - 2 for top in tops) >= 3  # through the space between: a glide


def test_a_late_translation_taking_two_lines_moves_the_lines_above_it_in_a_glide(glide_window):
    """A translation comes back while the next sentence is already being spoken below its line."""
    show(glide_window, FIRST, line(2, "and the first step"), RecognitionEvent(PARTIAL, "is to write", PC_AUDIO, 9.0, 10.0, ""))
    before = settled_top(glide_window)
    long = ("and the first step, which matters more than any later one, is to write one small test that fails "
            "before we change a single line of the code")
    show(glide_window, line(2, "and the first step", translation=long, status=TRANSLATED))
    assert abs(text_top(glide_window) - before) <= 1  # not at the change
    assert settled_top(glide_window) < before - 10  # it took a second line, so the older pair made room


def test_a_line_still_being_spoken_grows_to_the_right_and_its_words_stay_put(glide_window):
    """Josh's review of issue #6: centered, every new word moved the words before it; lines start on the left."""
    glide_window.set_show_source_marks(False)  # the first word is then the leftmost text
    show(glide_window, RecognitionEvent(PARTIAL, "and the", PC_AUDIO, 6.0, 7.0, ""))
    before = text_left(glide_window)
    show(glide_window, RecognitionEvent(PARTIAL, "and the first step is to write", PC_AUDIO, 6.0, 8.0, ""))
    assert abs(text_left(glide_window) - before) <= 1


def test_every_line_starts_on_one_axis_after_the_source_marks(glide_window, qapp):
    """H3: one axis per block -- the marks sit in a column of their own, and every line of both sources starts after it."""
    starts = []
    painted = glide_window._paint_words

    def spy(painter, origin, font, words, color):
        if words not in SHORT_LABELS.values():  # a mark's own label sits inside its box
            starts.append(round(origin.x(), 1))
        painted(painter, origin, font, words, color)

    glide_window._paint_words = spy
    show(glide_window, FIRST, line(2, "我觉得可以", MICROPHONE, translation="I think it works.", status=TRANSLATED), SPEAKING)
    picture(glide_window, qapp)
    assert len(starts) >= 5 and len(set(starts)) == 1, starts  # two pairs and a partial: every line on one edge


def test_every_mark_kind_has_an_icon_of_its_own(qapp):
    """H5: a mark is told apart without its color -- the "off" mark of a source switched off too (issue #1)."""
    kinds = (RECORDING, SAVING, SOURCE_OFF, STREAM_TROUBLE, STREAM_STOPPED, TRANSLATION_PAUSED, KEY_REJECTED_MARK)
    shapes = {}
    for kind in kinds:
        image = QImage(24, 24, QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        SubtitleWindow._icon_shape(painter, kind, QRectF(4, 4, 16, 16), QColor("white"), 1.5)
        painter.end()
        shapes[kind] = bytes(image.constBits())
    assert [kind for kind, shape in shapes.items() if not any(shape)] == []  # none left blank
    assert len(set(shapes.values())) == len(kinds)  # no two alike


def test_the_pc_and_mic_buttons_follow_start_and_stop_as_a_group_of_their_own(window, qapp):
    """Issue #1, H2: Start/Stop, then PC/Mic; the gap between the two pairs is wider than inside each."""
    pc, mic = window.source_buttons[PC_AUDIO], window.source_buttons[MICROPHONE]
    row = window.start_button.parentWidget().layout()
    shown = [row.itemAt(index).widget() for index in range(row.count()) if row.itemAt(index).widget()]
    assert shown == [window.start_button, window.stop_button, pc, mic] and (pc.text(), mic.text()) == ("PC", "Mic")

    def gap(left, right):
        return right.geometry().left() - left.geometry().right()

    assert gap(window.start_button, window.stop_button) == gap(pc, mic) < gap(window.stop_button, pc)
    assert pc.cursor().shape() == mic.cursor().shape() == Qt.CursorShape.ArrowCursor


def test_a_click_on_pc_or_mic_switches_that_source_and_the_state_shown_is_the_app_s(window, qapp):
    """Issue #1: a click asks for the switch; the controller's answer sets what shows, and sends nothing back."""
    pc, mic = window.source_buttons[PC_AUDIO], window.source_buttons[MICROPHONE]
    switched = []
    window.source_toggled.connect(lambda source, on: switched.append((source, on)))
    window.set_sources({PC_AUDIO: True, MICROPHONE: True})
    assert pc.isChecked() and mic.isChecked() and switched == []
    mic.click()
    assert switched == [(MICROPHONE, False)]
    window.set_sources({PC_AUDIO: False, MICROPHONE: False})
    assert not pc.isChecked() and not mic.isChecked() and switched == [(MICROPHONE, False)]
    window.set_running(False)  # stopped, a switch still works: it sets the next session's sources
    pc.click()
    assert switched[-1] == (PC_AUDIO, True)


def test_the_pc_and_mic_buttons_show_and_hide_with_start_and_stop(window, qapp):
    """Locked, the window lets clicks through, so no button shows; the hotkey works then (issue #1)."""
    buttons = list(window.source_buttons.values())
    assert all(button.isVisibleTo(window) for button in buttons)
    window.set_locked(True)
    assert not any(button.isVisibleTo(window) for button in buttons)
    window.set_locked(False)
    assert all(button.isVisibleTo(window) for button in buttons)


def painted(button, panel: str, hovered: bool = False) -> QImage:
    """The button drawn through its style over the panel's color, at rest or as if the mouse were over it (see #3)."""
    option = QStyleOptionButton()
    button.initStyleOption(option)
    if hovered:
        option.state |= QStyle.StateFlag.State_MouseOver
    image = QImage(button.size(), QImage.Format.Format_ARGB32)
    image.fill(QColor(panel))
    painter = QPainter(image)
    button.style().drawControl(QStyle.ControlElement.CE_PushButton, option, painter, button)
    painter.end()
    return image


def rgb(image: QImage) -> np.ndarray:
    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    raw = np.frombuffer(image.constBits(), np.uint8, image.sizeInBytes()).reshape(image.height(), image.bytesPerLine())
    return raw[:, : image.width() * 4].reshape(image.height(), image.width(), 4)[..., :3].astype(int)


def grey(image: QImage) -> np.ndarray:
    image = image.convertToFormat(QImage.Format.Format_Grayscale8)
    raw = np.frombuffer(image.constBits(), np.uint8, image.sizeInBytes()).reshape(image.height(), image.bytesPerLine())
    return raw[:, : image.width()].astype(int)


@pytest.mark.parametrize("name", theme.THEMES)
def test_a_source_switched_off_looks_off_without_color_and_still_answers_the_mouse(window, qapp, name):
    """Issue #1, H5: off is outlined, on is filled, and a greyscale copy keeps them apart.

    The switch never changes the button's size; the off label is not struck through (Josh, at the live check); and an
    off button under the mouse brightens its outline (issue #3).
    """
    look = theme.load_look(name)
    window.set_look(look)
    mic = window.source_buttons[MICROPHONE]
    window.set_sources({PC_AUDIO: True, MICROPHONE: True})
    qapp.processEvents()
    on, on_size = painted(mic, look.surface), mic.sizeHint()
    window.set_sources({PC_AUDIO: True, MICROPHONE: False})
    qapp.processEvents()
    off = painted(mic, look.surface)
    assert mic.sizeHint() == on_size, name
    changed = np.abs(grey(on) - grey(off)) > 255 // 10  # a tenth of the grey range or more
    assert changed.mean() > 0.25, (name, changed.mean())
    edge = (0, mic.height() // 2)  # the outline's left side
    assert close_to(off.pixelColor(*edge), look.mark), name
    assert close_to(painted(mic, look.surface, hovered=True).pixelColor(*edge), look.original), name
    pixels = rgb(off)[2:-2, 2:-2]  # inside the outline
    fill, ink = pixels[0, 0], np.array(QColor(look.mark).getRgb()[:3])
    label = np.abs(pixels - fill).sum(axis=2) > np.abs(ink - fill).sum() / 2  # mostly the label's color
    runs = [max(map(len, "".join("1" if on else " " for on in row).split()), default=0) for row in label]
    assert max(runs) < 0.6 * QFontMetricsF(mic.font()).horizontalAdvance(mic.text()), name  # no line across it


# --- the top band in a narrow window (issue #8) ----------------------------------------------------------


def marked_window(qapp, width: int, locked: bool) -> SubtitleWindow:
    """REC, Saving and both sources off -- the widest marks a session shows with nothing wrong -- over one pair."""
    load_bundled_fonts()
    model = SubtitleModel(pairs=3)
    model.handle(SessionStarted(saving=("transcript", "audio"), sources=()))
    model.handle(line(1, "这个 PR 我等下 review", MICROPHONE, translation="I'll review this PR in a moment.", status=TRANSLATED))
    shown = SubtitleWindow(model, theme.load_look("dark_glass"))
    shown.set_running(True)
    shown.set_locked(locked)
    shown.setGeometry(120, 120, width, 520)  # tall: the pair is never cut at the top
    shown.show()
    qapp.processEvents()
    return shown


def drawn_marks_and_lines(window, qapp) -> tuple[list[QRectF], float]:
    """Each mark's icon and label as painted, and the top of the highest line painted."""
    labels = {mark.label for mark in window.model.marks()}
    metrics = QFontMetricsF(window._fonts["mark"])
    boxes, tops = [], []
    icon, words, block = window._paint_icon, window._paint_words, window._paint_block

    def icon_spy(painter, kind, box):
        boxes.append(QRectF(box))
        icon(painter, kind, box)

    def words_spy(painter, origin, font, text, color):
        if text in labels:
            boxes.append(QRectF(origin.x(), origin.y() - metrics.ascent(), metrics.horizontalAdvance(text), metrics.height()))
        words(painter, origin, font, text, color)

    def block_spy(painter, text, font, color, area, bottom, tag=None):
        top = block(painter, text, font, color, area, bottom, tag)
        if painter is not None:  # painted, not only measured for a glide
            tops.append(top)
        return top

    window._paint_icon, window._paint_words, window._paint_block = icon_spy, words_spy, block_spy
    picture(window, qapp)
    window.close()
    return boxes, min(tops)


def inside(window) -> QRectF:
    """The panel inside its padding, half a pixel looser for rounding."""
    padding = window._space["space_panel_padding"] - 0.5
    return QRectF(window.rect()).adjusted(padding, padding, -padding, -padding)


@pytest.mark.parametrize("width", [280, 360, 440, 520])
def test_in_a_narrow_unlocked_window_the_marks_never_touch_the_buttons_or_the_lines(qapp, width):
    """Issue #8: below about 530 px the buttons and the marks ran into each other; with no room, the marks go below."""
    shown = marked_window(qapp, width, locked=False)
    controls, panel = QRectF(shown._controls.geometry()), inside(shown)
    boxes, lines_top = drawn_marks_and_lines(shown, qapp)
    assert len(boxes) == 2 * len(shown.model.marks()) == 8  # an icon and a label each
    assert [box for box in boxes if box.intersects(controls)] == []
    assert [box for box in boxes if not panel.contains(box)] == []
    assert lines_top >= max(box.bottom() for box in boxes)


@pytest.mark.parametrize("width", [200, 260])
def test_in_a_narrow_locked_window_the_marks_stay_inside_and_above_the_lines(qapp, width):
    """With no buttons, marks wider than the panel take a second row rather than run past its left edge."""
    shown = marked_window(qapp, width, locked=True)
    panel = inside(shown)
    boxes, lines_top = drawn_marks_and_lines(shown, qapp)
    assert len(boxes) == 8
    assert [box for box in boxes if not panel.contains(box)] == []
    assert lines_top >= max(box.bottom() for box in boxes)


@pytest.mark.parametrize("locked", [False, True])
def test_with_room_the_marks_keep_one_row_at_the_top_right(qapp, locked):
    """A wide window looks as before: every mark on the band's one row, the last ending at the right edge."""
    shown = marked_window(qapp, 900, locked)
    panel = inside(shown)
    row = QFontMetricsF(shown._fonts["mark"]).height()
    boxes, _ = drawn_marks_and_lines(shown, qapp)
    assert max(box.bottom() for box in boxes) <= panel.top() + 0.5 + row
    assert max(box.right() for box in boxes) == pytest.approx(panel.right() - 0.5, abs=1)

