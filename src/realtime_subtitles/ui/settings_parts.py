"""The settings window's shared parts: its look, its three text styles, and the rows every page is built from.

One dark, warm look whatever the subtitle theme (Cinema Ink, MEMORY.md),
drawn only from the settings roles in themes/settings.toml. Three text
styles (H4): a heading, the body, and help text. Rows stay on one left edge
(H3); a group's rows sit closer than the groups do (H2). A warning is said in
words, starting with "Warning:", never by color alone (H5).
"""

from html import escape

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPolygonF
from PySide6.QtWidgets import (
    QComboBox, QFontComboBox, QFormLayout, QHBoxLayout, QLabel, QSpinBox, QStyle, QStyleOptionComboBox,
    QStyleOptionSpinBox, QVBoxLayout, QWidget,
)

from realtime_subtitles.infra import wording
from realtime_subtitles.infra.wording import t
from realtime_subtitles.ui import theme, tokens

HAIRLINE = 1  # the thinnest line a screen draws: control borders and swatch edges (T1: not a decision)
JOBS = {"heading": ("size_heading", "weight_bold"), "body": ("size_body", "weight_regular"),
        "help": ("size_help", "weight_regular")}


def settings_font(job: str) -> QFont:
    """The font for one of the three text styles: heading, body or help."""
    size, weight = JOBS[job]
    font = QFont()
    traditional = [tokens.FONT_TRADITIONAL] if wording.language() == wording.TRADITIONAL else []
    font.setFamilies([*traditional, tokens.FONT_FAMILY, tokens.FONT_FALLBACK])
    font.setPointSize(tokens.TYPE_SIZES[size])
    font.setWeight(QFont.Weight(tokens.WEIGHTS[weight]))
    return font


def measure() -> int:
    """The widest a block of settings text grows before it wraps (H4)."""
    return tokens.MEASURE_CHARACTERS * QFontMetrics(settings_font("body")).averageCharWidth()


def style_sheet() -> str:
    """The whole window's look, from the settings roles. The arrows are painted by the controls below."""
    c, space, radius = theme.settings_colors(), theme.layout(), tokens.RADII["radius_small"]
    pad, gap, wide = space["space_icon_gap"], space["space_settings_row"], space["space_settings_padding"]
    tick = QFontMetrics(settings_font("body")).ascent()  # a checkbox as tall as the text beside it
    control = f"background: {c['surface_control']}; color: {c['text_settings']}; border: none; border-radius: {radius}px;"
    return (
        f"QWidget {{ background: {c['surface_settings']}; color: {c['text_settings']}; }}"
        f" QComboBox, QSpinBox, QLineEdit {{ {control} padding: {pad}px {gap}px; }}"
        f" QComboBox::drop-down {{ border: none; width: {wide}px; }}"
        f" QComboBox QAbstractItemView {{ background: {c['surface_control']}; color: {c['text_settings']}; outline: 0;"
        f" selection-background-color: {c['accent_control']}; selection-color: {c['text_on_accent']}; }}"
        f" QSpinBox {{ padding-right: {wide + gap}px; }}"
        f" QSpinBox::up-button, QSpinBox::down-button {{ subcontrol-origin: border; width: {wide}px; border: none;"
        f" background: transparent; }}"
        f" QSpinBox::up-button {{ subcontrol-position: top right; }}"
        f" QSpinBox::down-button {{ subcontrol-position: bottom right; }}"
        f" QPushButton {{ {control} padding: {pad}px {gap}px; }}"
        f" QPushButton:hover {{ background: {c['accent_control']}; color: {c['text_on_accent']}; }}"
        f" QPushButton:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {c['text_help']}; }}"
        f" QCheckBox:disabled, QLabel:disabled {{ color: {c['text_help']}; }}"
        f" QCheckBox {{ spacing: {gap}px; }}"
        f" QCheckBox::indicator {{ width: {tick}px; height: {tick}px; border-radius: {radius}px;"
        f" border: {HAIRLINE}px solid {c['text_help']}; background: {c['surface_control']}; }}"
        f" QCheckBox::indicator:checked {{ background: {c['accent_control']}; border-color: {c['accent_control']}; }}"
        f" QCheckBox::indicator:disabled {{ border-color: {c['surface_control']}; }}"
        f" QCheckBox::indicator:checked:disabled {{ background: {c['text_help']}; border-color: {c['text_help']}; }}"
        f" QListWidget {{ background: {c['surface_settings']}; border: none; outline: 0; }}"
        f" QListWidget::item {{ color: {c['text_help']}; padding: {gap}px {wide}px; border-radius: {radius}px; }}"
        f" QListWidget::item:selected {{ background: {c['surface_control']}; color: {c['text_settings']}; }}"
        f" QSlider::groove:horizontal {{ background: {c['surface_control']}; height: {pad}px; border-radius: {pad // 2}px; }}"
        f" QSlider::handle:horizontal {{ background: {c['accent_control']}; width: {wide}px;"
        f" margin: -{pad}px 0; border-radius: {gap}px; }}"
        f" QSlider::handle:horizontal:disabled {{ background: {c['surface_control']}; }}"
        f" QProgressBar {{ background: {c['surface_control']}; border: none; border-radius: {radius}px;"
        f" max-height: {gap}px; }}"
        f" QProgressBar::chunk {{ background: {c['accent_control']}; border-radius: {radius}px; }}"
        f" QScrollArea {{ border: none; }}"
        f" QScrollBar:vertical {{ background: {c['surface_settings']}; width: {gap}px; margin: 0; }}"
        f" QScrollBar::handle:vertical {{ background: {c['surface_control']}; border-radius: {pad}px;"
        f" min-height: {space['space_settings_section']}px; }}"
        f" QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}"
        f" QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}"
    )


def paint_arrow(widget: QWidget, area, up: bool, enabled: bool) -> None:
    """A small triangle in the middle of area: the style sheet draws none once a control's box is styled."""
    colors, half = theme.settings_colors(), theme.layout()["space_icon_gap"]
    x, y = area.center().x() + 0.5, area.center().y() + 0.5
    tip, base = (y - half / 2, y + half / 2) if up else (y + half / 2, y - half / 2)
    painter = QPainter(widget)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(colors["text_settings" if enabled else "text_help"]))
    painter.drawPolygon(QPolygonF([QPointF(x - half, base), QPointF(x + half, base), QPointF(x, tip)]))
    painter.end()


class _ComboArrow:
    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        area = self.style().subControlRect(QStyle.ComplexControl.CC_ComboBox, option, QStyle.SubControl.SC_ComboBoxArrow, self)
        paint_arrow(self, area, up=False, enabled=self.isEnabled())


class Choice(_ComboArrow, QComboBox):
    """A drop-down list in the settings look."""


class FontChoice(_ComboArrow, QFontComboBox):
    """The font list in the settings look."""


class Number(QSpinBox):
    """A number with up and down arrows in the settings look; an arrow at its limit is dimmed."""

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        option = QStyleOptionSpinBox()
        self.initStyleOption(option)
        for part, up, room in ((QStyle.SubControl.SC_SpinBoxUp, True, self.value() < self.maximum()),
                               (QStyle.SubControl.SC_SpinBoxDown, False, self.value() > self.minimum())):
            area = self.style().subControlRect(QStyle.ComplexControl.CC_SpinBox, option, part, self)
            paint_arrow(self, area, up, self.isEnabled() and room)


def _rich(text: str, bold_lead: str = "") -> str:
    height = round(tokens.LINE_HEIGHTS["line_settings"] * 100)
    lead = f"<b>{escape(bold_lead)}</b> " if bold_lead else ""
    return f'<p style="line-height:{height}%">{lead}{escape(text)}</p>'


class HelpText(QLabel):
    """Help beside a setting, in the help style, wrapped at the measure."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self.setFont(settings_font("help"))
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setFixedWidth(measure())  # its height is then known: wrapped text is never clipped
        self.setStyleSheet(f"color: {theme.settings_colors()['text_help']};")
        self.say(text)

    def say(self, text: str) -> None:
        """Shown with text; hidden when there is nothing to say."""
        self.say_lines([text] if text else [])

    def say_lines(self, lines: list[str]) -> None:
        """Shown with one paragraph per line; hidden when there are none."""
        self.setText("".join(_rich(line) for line in lines))
        # a layout short of room scrolls; it never clips. Empty, Qt's answer is -1, which it refuses (and says so)
        self.setMinimumHeight(self.heightForWidth(self.width()) if lines else 0)
        self.setHidden(not lines)


class WarningText(QLabel):
    """A warning, in words: hidden while there is none."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFont(settings_font("body"))
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setFixedWidth(measure())  # its height is then known: wrapped text is never clipped
        self.say([])

    def say(self, problems: list[str]) -> None:
        self.setText("".join(_rich(problem, t("Warning:")) for problem in problems))
        self.setMinimumHeight(self.heightForWidth(self.width()) if problems else 0)
        self.setHidden(not problems)


class Page(QWidget):
    """One page of settings: a title, then groups of rows. Says each change as (section, key, value)."""

    changed = Signal(str, str, object)
    title = ""

    def __init__(self):
        super().__init__()
        space = theme.layout()
        self._space = space
        column = QVBoxLayout(self)
        column.setContentsMargins(*[space["space_settings_padding"]] * 4)
        column.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._form = QFormLayout()  # one per page: every label shares one column, every field one edge (H3)
        self._form.setHorizontalSpacing(space["space_settings_section"])
        self._form.setVerticalSpacing(space["space_settings_row"])
        self._form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self._form.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self._form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
        column.addLayout(self._form)

    def group(self, title: str) -> None:
        """A heading; the rows after it belong to it, closer to each other than to the next group (H2)."""
        heading = QLabel(title)
        heading.setFont(settings_font("heading"))
        if self._form.rowCount():
            heading.setContentsMargins(0, self._space["space_settings_section"] - self._space["space_settings_row"], 0, 0)
        self._form.addRow(heading)

    def row(self, label: str, *widgets: QWidget) -> None:
        """A labeled row; several widgets sit side by side."""
        self._form.addRow(self._label(label), self._side_by_side(widgets))

    def full_row(self, widget: QWidget) -> None:
        """A row as wide as the page: a checkbox, help text, a warning."""
        self._form.addRow(widget)
        self._fonts(widget)

    def _label(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setFont(settings_font("body"))
        return label

    def _side_by_side(self, widgets) -> QWidget:
        if len(widgets) == 1:
            self._fonts(widgets[0])
            return widgets[0]
        holder = QWidget()
        line = QHBoxLayout(holder)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(self._space["space_settings_row"])
        for widget in widgets:
            self._fonts(widget)
            line.addWidget(widget)
        line.addStretch(1)
        return holder

    @staticmethod
    def _fonts(widget: QWidget) -> None:
        if not isinstance(widget, (HelpText, WarningText)):
            widget.setFont(settings_font("body"))

    def reflect(self, section: str, key: str, value) -> None:
        """A change made elsewhere (the tray): show it without saying it back."""

    def set_running(self, running: bool) -> None:
        """A session started or stopped: settings that wait for the next Start say so."""
