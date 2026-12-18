"""The settings window's Subtitles page: the theme and the user's settings on top of it (DI2, DI3).

Every change is said at once, so the live window shows it without a
restart. A user color is used as given (C2); one below the contrast bar
draws a warning in words and is still allowed (V1). Ranges come from the
tokens.
"""

from typing import Callable

from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QCheckBox, QColorDialog, QLabel, QPushButton, QSlider
from PySide6.QtCore import Qt

from realtime_subtitles.infra.wording import t
from realtime_subtitles.ui import theme, tokens
from realtime_subtitles.ui.settings_parts import (
    HAIRLINE, Choice, FontChoice, HelpText, Number, Page, WarningText, settings_font,
)

PERCENT = 100
LOOK_KEYS = ("theme", "font_family", "font_size", "background_opacity", "original_color", "translation_color")
COLOR_KEYS = {"original_color": "Original line", "translation_color": "Translation line"}
THEME_COLOR = "Theme color"


def _ask_color(initial: str, title: str) -> str | None:
    color = QColorDialog.getColor(QColor(initial), None, title)
    return color.name() if color.isValid() else None


class LookPage(Page):
    @property
    def title(self) -> str:
        return t("Subtitles")

    def __init__(self, shown: dict, pick_color: Callable[[str, str], str | None] | None = None):
        """shown: the window section of the settings."""
        super().__init__()
        self._shown = dict(shown)
        self._pick_color = pick_color or _ask_color

        self.group("Theme")
        self.theme_box = Choice()
        for name in theme.THEMES:
            self.theme_box.addItem(theme.load_look(name).label, name)
        self.row("Theme", self.theme_box)

        self.group("Text")
        self.font_box, self.font_reset = FontChoice(), QPushButton("Bundled font")
        self.row("Font", self.font_box, self.font_reset)
        self.size_box = Number()
        self.size_box.setRange(*tokens.FONT_SIZE_RANGE)
        self.size_box.setSuffix(" pt")
        self.row("Size", self.size_box)
        self.full_row(HelpText("The size of the original line; the translation beneath it stays smaller, in step."))

        self.group("Colors")
        self._color_buttons = {}
        for key, label in COLOR_KEYS.items():
            button, reset = QPushButton(), QPushButton(THEME_COLOR)
            button.clicked.connect(lambda checked=False, key=key, label=label: self._choose_color(key, label))
            reset.clicked.connect(lambda checked=False, key=key: self._set(key, None))
            self._color_buttons[key] = button
            setattr(self, f"{key}_button", button)
            setattr(self, f"{key}_reset", reset)
            self.row(label, button, reset)
        self.contrast_warning = WarningText()
        self.full_row(self.contrast_warning)

        self.group("Window")
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        low, high = tokens.OPACITY_BACKGROUND_RANGE
        self.opacity_slider.setRange(round(low * PERCENT), round(high * PERCENT))
        self.opacity_value = QLabel()
        self.row("Background", self.opacity_slider, self.opacity_value)
        self.opacity_help = HelpText()
        self.full_row(self.opacity_help)
        self.pairs_box = Number()
        self.pairs_box.setRange(*tokens.LINE_PAIRS_RANGE)
        self.row("Line pairs", self.pairs_box)
        self.marks_box = QCheckBox("Show the source mark (PC or Mic) before each line")
        self.full_row(self.marks_box)

        self._show()
        self.theme_box.currentIndexChanged.connect(lambda index: self._set("theme", self.theme_box.itemData(index)))
        self.font_box.currentFontChanged.connect(lambda font: self._set("font_family", font.family()))
        self.font_reset.clicked.connect(lambda: self._set("font_family", None))
        self.size_box.valueChanged.connect(lambda value: self._set("font_size", value))
        self.opacity_slider.valueChanged.connect(lambda value: self._set("background_opacity", value / PERCENT))
        self.pairs_box.valueChanged.connect(lambda value: self._set("line_pairs", value))
        self.marks_box.toggled.connect(lambda on: self._set("show_source_mark", on))

    def _look(self) -> theme.Look:
        return theme.load_look(self._shown.get("theme", theme.DEFAULT_THEME), self._shown)

    def _set(self, key: str, value) -> None:
        self._shown[key] = value
        self._show()
        self.changed.emit("window", key, value)

    def _choose_color(self, key: str, label: str) -> None:
        look = self._look()
        color = self._pick_color(look.original if key == "original_color" else look.translation, label)
        if color is not None:
            self._set(key, color)

    def reflect(self, section: str, key: str, value) -> None:
        if section == "window":
            self._shown[key] = value
            self._show()

    def _show(self) -> None:
        """Every control shows the settings as they are now, without saying anything back."""
        look, shown = self._look(), self._shown
        controls = (self.theme_box, self.font_box, self.size_box, self.opacity_slider, self.pairs_box, self.marks_box)
        for control in controls:
            control.blockSignals(True)
        self.theme_box.setCurrentIndex(theme.THEMES.index(look.theme))
        self.font_box.setCurrentFont(QFont(look.font_family))
        self.size_box.setValue(look.size_original)
        self.opacity_slider.setValue(round(look.background_opacity * PERCENT))
        self.pairs_box.setValue(shown.get("line_pairs", tokens.LINE_PAIRS_RANGE[0]))
        self.marks_box.setChecked(bool(shown.get("show_source_mark", True)))
        for control in controls:
            control.blockSignals(False)
        outline = look.theme == "outline_only"
        self.opacity_slider.setEnabled(not outline)
        self.opacity_value.setText(f"{self.opacity_slider.value()}%")
        self.opacity_value.setEnabled(not outline)
        self.opacity_help.say("Outline only has no background: its text is outlined instead." if outline else "")
        self.font_reset.setEnabled(look.font_family != tokens.FONT_FAMILY)
        for key, button in self._color_buttons.items():
            color = look.original if key == "original_color" else look.translation
            button.setText(color.upper())
            button.setIcon(self._swatch(color))
            getattr(self, f"{key}_reset").setEnabled(bool(shown.get(key)))
        self.contrast_warning.say(theme.contrast_problems(look))

    @staticmethod
    def _swatch(color: str) -> QIcon:
        """The color in a square with a light edge, so a dark color still shows on the dark button."""
        side = settings_font("body").pointSize()
        picture = QPixmap(side, side)
        picture.fill(QColor(theme.settings_colors()["text_help"]))
        painter = QPainter(picture)
        painter.fillRect(picture.rect().adjusted(HAIRLINE, HAIRLINE, -HAIRLINE, -HAIRLINE), QColor(color))
        painter.end()
        return QIcon(picture)
