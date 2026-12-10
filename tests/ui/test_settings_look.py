"""The settings window's Subtitles page: every DI2 setting, said back as a change, and the V1 contrast warning."""

import copy

import pytest
from PySide6.QtGui import QColor, QFont

from realtime_subtitles.infra.settings import load_defaults
from realtime_subtitles.ui import theme, tokens
from realtime_subtitles.ui.settings_look import LookPage
from realtime_subtitles.ui.settings_parts import settings_font, style_sheet

TOO_DARK = tokens.COLORS["plum_20"]  # on Dark glass: far below 4.5:1


@pytest.fixture
def page(qapp):
    picked = []
    page = LookPage(copy.deepcopy(load_defaults()["window"]), pick_color=lambda initial, title: picked.pop(0) if picked else None)
    changes = []
    page.changed.connect(lambda *change: changes.append(change))
    page.picked, page.changes = picked, changes
    yield page
    page.close()


def test_the_page_opens_on_the_saved_values(qapp):
    shown = dict(load_defaults()["window"], theme="light_glass", font_size=26, line_pairs=4, show_source_mark=False,
                 background_opacity=0.6, font_family="Arial")
    page = LookPage(shown)
    assert page.theme_box.currentData() == "light_glass" and page.size_box.value() == 26
    assert page.pairs_box.value() == 4 and not page.marks_box.isChecked() and page.opacity_slider.value() == 60
    assert page.font_box.currentFont().family() == "Arial"


def test_without_overrides_the_page_shows_the_theme_s_own_values(page):
    look = theme.load_look("dark_glass")
    assert page.size_box.value() == look.size_original
    assert page.opacity_slider.value() == round(look.background_opacity * 100)
    assert page.font_box.currentFont().family() == tokens.FONT_FAMILY


def test_each_control_says_what_changed(page):
    page.theme_box.setCurrentIndex(theme.THEMES.index("light_glass"))
    page.size_box.setValue(28)
    page.pairs_box.setValue(4)
    page.marks_box.setChecked(False)
    page.opacity_slider.setValue(60)
    page.font_box.setCurrentFont(QFont("Arial"))
    assert page.changes == [("window", "theme", "light_glass"), ("window", "font_size", 28), ("window", "line_pairs", 4),
                            ("window", "show_source_mark", False), ("window", "background_opacity", 0.6),
                            ("window", "font_family", "Arial")]


def test_a_color_below_the_contrast_bar_draws_a_warning_and_is_still_used(page):
    assert page.contrast_warning.isHidden()
    page.picked.append(TOO_DARK)
    page.original_color_button.click()
    assert page.changes == [("window", "original_color", TOO_DARK)]  # allowed (DI2)
    assert not page.contrast_warning.isHidden() and "original line" in page.contrast_warning.text()
    page.original_color_reset.click()
    assert page.changes[-1] == ("window", "original_color", None) and page.contrast_warning.isHidden()


def test_a_cancelled_color_choice_changes_nothing(page):
    page.translation_color_button.click()
    assert page.changes == []


def test_the_font_goes_back_to_the_bundled_face(page):
    page.font_box.setCurrentFont(QFont("Arial"))
    page.font_reset.click()
    assert page.changes[-1] == ("window", "font_family", None)
    assert page.font_box.currentFont().family() == tokens.FONT_FAMILY


def test_outline_only_has_no_background_to_set(page):
    page.theme_box.setCurrentIndex(theme.THEMES.index("outline_only"))
    assert not page.opacity_slider.isEnabled()
    page.theme_box.setCurrentIndex(theme.THEMES.index("dark_glass"))
    assert page.opacity_slider.isEnabled()


def test_the_ranges_come_from_the_tokens(page):
    assert (page.size_box.minimum(), page.size_box.maximum()) == tokens.FONT_SIZE_RANGE
    assert (page.pairs_box.minimum(), page.pairs_box.maximum()) == tokens.LINE_PAIRS_RANGE
    low, high = tokens.OPACITY_BACKGROUND_RANGE
    assert (page.opacity_slider.minimum(), page.opacity_slider.maximum()) == (round(low * 100), round(high * 100))


def test_a_change_made_elsewhere_shows_without_being_sent_back(page):
    page.reflect("window", "line_pairs", 5)
    page.reflect("window", "original_color", TOO_DARK)
    page.reflect("sources", "microphone", False)  # not this page's
    assert page.pairs_box.value() == 5 and not page.contrast_warning.isHidden() and page.changes == []


def test_headings_body_and_help_use_the_type_scale(qapp):
    heading, body, help_text = settings_font("heading"), settings_font("body"), settings_font("help")
    assert heading.pointSize() == tokens.TYPE_SIZES["size_heading"] and heading.bold()
    assert body.pointSize() == tokens.TYPE_SIZES["size_body"] and not body.bold()
    assert help_text.pointSize() == tokens.TYPE_SIZES["size_help"]
    assert heading.families()[0] == tokens.FONT_FAMILY


def _arrow_pixels(widget, color, part=None):
    from PySide6.QtWidgets import QStyle, QStyleOptionComboBox, QStyleOptionSpinBox

    widget.resize(widget.sizeHint())
    image = widget.grab().toImage()
    scale = image.devicePixelRatio()
    if part is None:
        option = QStyleOptionComboBox()
        widget.initStyleOption(option)
        area = widget.style().subControlRect(QStyle.ComplexControl.CC_ComboBox, option, QStyle.SubControl.SC_ComboBoxArrow, widget)
    else:
        option = QStyleOptionSpinBox()
        widget.initStyleOption(option)
        area = widget.style().subControlRect(QStyle.ComplexControl.CC_SpinBox, option, part, widget)
    return sum(image.pixelColor(round(x * scale), round(y * scale)) == QColor(color)
               for x in range(area.left(), area.right()) for y in range(area.top(), area.bottom()))


def test_lists_and_numbers_show_their_arrows_and_a_number_at_its_limit_dims_that_arrow(page):
    from PySide6.QtWidgets import QStyle

    ink, dim = theme.settings_colors()["text_settings"], theme.settings_colors()["text_help"]
    page.setStyleSheet(style_sheet())
    assert _arrow_pixels(page.theme_box, ink) > 0
    page.pairs_box.setValue(tokens.LINE_PAIRS_RANGE[1])
    assert _arrow_pixels(page.pairs_box, dim, QStyle.SubControl.SC_SpinBoxUp) > 0
    assert _arrow_pixels(page.pairs_box, ink, QStyle.SubControl.SC_SpinBoxDown) > 0
