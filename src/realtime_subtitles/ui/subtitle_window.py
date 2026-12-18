"""The subtitle window: frameless, always on top, painted from the subtitle model (DI1-DI3, V1).

Unlocked, it shows its Start and Stop buttons, moves when dragged and
resizes from its edges. A button that can be clicked deepens one step under
the mouse, while the pointer stays an arrow, as Windows advises (issue #3).
Locked, it hides them and lets every click through to the program beneath: Qt's "transparent for input" flag, set on the live
window so it never hides or flickers (win32_flags reads it back). Outline
only has no background, and Windows passes clicks through a fully clear
pixel even when unlocked, so the unlocked panel never goes below the lowest
background opacity.

Everything painted comes from the Look (ui/theme.py) and the layout roles.
set_look() re-points them and repaints, so a changed setting shows at once
(DI2). Layout (DI3, V1): the newest pair at the bottom, older pairs above,
fading one step each; the original line ranks first -- larger and bold --
with the translation beneath it, smaller and in a quieter tone; a partial
line is lighter and regular until it becomes final, and keeps a line free
beneath it for its translation, so becoming final moves nothing. Every line
starts on one left edge and wraps at the window's width, so a line still
being spoken grows to the right and its words stay put (Josh, issue #6).
When lines arrive or grow, each row still shown glides from where it was to
its new place (MOTION_SCROLL_MS), and a new row moves with the row above it,
so nothing jumps (issue #6). The text has its own layer, so the shadow falls
behind the text and never behind the panel. Status marks sit top right, each
an icon and a text label (H5); the PC / Mic tag sits before each original
line, in a column of its own so every line shares the one edge (H3), and can
be hidden.
"""

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontInfo, QFontMetricsF, QGuiApplication, QPainter, QPainterPath, QPen, QTextLayout, QTextOption
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QHBoxLayout, QPushButton, QWidget

from realtime_subtitles.infra.wording import t
from realtime_subtitles.recognition.engine import MICROPHONE, PC_AUDIO
from realtime_subtitles.ui import placement, theme, tokens
from realtime_subtitles.ui.subtitle_model import (
    FINAL_ROW, KEY_REJECTED_MARK, RECORDING, SAVING, SOURCE_OFF, STREAM_STOPPED, STREAM_TROUBLE, TRANSLATION_PAUSED, Mark,
    Row, SubtitleModel,
)
from realtime_subtitles.ui.typeface import subtitle_font

PLACEMENT_SETTLE_MS = 500  # a move or resize is reported once the window has stood still this long
_HAIRLINE = 1.0  # the smallest renderable line: tag borders and icon strokes (T1: not a decision)


def screens_now() -> list[placement.Screen]:
    """The connected screens' available areas, in Qt's device-independent pixels."""
    primary = QGuiApplication.primaryScreen()
    return [
        placement.Screen(area.x(), area.y(), area.width(), area.height(), screen.devicePixelRatio(), screen.name() == primary.name())
        for screen in QGuiApplication.screens() for area in [screen.availableGeometry()]
    ]


def _wrap(text: str, font, width: float) -> tuple[QTextLayout, list]:
    """Break text into lines no wider than width."""
    layout = QTextLayout(text, font)
    option = QTextOption()
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    layout.setTextOption(option)
    layout.beginLayout()
    lines = []
    while (line := layout.createLine()).isValid():
        line.setLineWidth(max(_HAIRLINE, width))
        line.setPosition(QPointF(0, 0))
        lines.append(line)
    layout.endLayout()
    return layout, lines


class _TextLayer(QWidget):
    """The lines and marks, above the panel; the shadow effect sits on this layer only."""

    def __init__(self, window: "SubtitleWindow"):
        super().__init__(window)
        self._window = window
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        self._window.paint_text(painter, QRectF(self.rect()))
        painter.end()


class SubtitleWindow(QWidget):
    """Used from the GUI thread only."""

    start_requested = Signal()
    stop_requested = Signal()
    placement_changed = Signal(str, list)  # the monitor setup, and [x, y, width, height] there
    source_toggled = Signal(str, bool)  # a click on PC or Mic: the source and the state asked for (issue #1)

    def __init__(self, model: SubtitleModel, look: theme.Look, show_source_marks: bool = True):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.model = model
        # the source marks in the interface's language (issue #5); the saved files keep [PC] and [Mic] (TF3)
        self.source_tags = {PC_AUDIO: t("PC"), MICROPHONE: t("Mic")}
        self.show_source_marks = show_source_marks
        self.locked = False
        self._hovered = False  # the mouse is over the window
        self.running = False
        self._space = theme.layout()
        self._text = _TextLayer(self)
        self._shadow = QGraphicsDropShadowEffect(self._text)  # one for the window's life: a replaced one never reached the screen
        self._shadow.setBlurRadius(tokens.SHADOW_TEXT_BLUR)
        self._shadow.setOffset(0, 0)
        self._text.setGraphicsEffect(self._shadow)
        self._controls = QWidget(self)
        row = QHBoxLayout(self._controls)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(self._space["space_mark_gap"])
        self.start_button, self.stop_button = QPushButton(t("Start"), self._controls), QPushButton(t("Stop"), self._controls)
        for button, signal in ((self.start_button, self.start_requested), (self.stop_button, self.stop_requested)):
            button.setCursor(Qt.CursorShape.ArrowCursor)
            button.clicked.connect(signal.emit)
            row.addWidget(button)
        row.addSpacing(self._space["space_pair_gap"])  # two groups: the session, then its sources (H2)
        self.source_buttons = {source: QPushButton(label, self._controls) for source, label in self.source_tags.items()}
        for source, button in self.source_buttons.items():
            button.setCheckable(True)  # checked: the source is on
            button.setProperty("switch", True)
            button.setCursor(Qt.CursorShape.ArrowCursor)
            button.clicked.connect(lambda on, source=source: self.source_toggled.emit(source, on))
            row.addWidget(button)
        self._settle = QTimer(self, singleShot=True, interval=PLACEMENT_SETTLE_MS)
        self._settle.timeout.connect(self._report_placement)
        self._targets: dict[tuple, float] = {}  # each shown row's top, as its height above the rows' bottom line, by key
        self._starts: dict[tuple, float] = {}  # how far below its place each row is drawn as a glide begins
        self._remaining = 0.0  # the share of each start still to go: 1 as a glide begins, 0 once it is done
        self._glide = QVariantAnimation(self)
        self._glide.setStartValue(1.0)
        self._glide.setEndValue(0.0)
        self._glide.setDuration(tokens.MOTION_SCROLL_MS)
        self._glide.setEasingCurve(getattr(QEasingCurve.Type, tokens.MOTION_SCROLL_EASING))
        self._glide.valueChanged.connect(self._glided)
        self.set_look(look)
        self.set_running(False)

    # --- what is shown -------------------------------------------------------------

    def set_look(self, look: theme.Look) -> None:
        """A theme or a user setting changed: re-point every value and repaint (DI2)."""
        self.look = look
        self._fonts = {
            "original": subtitle_font(look, look.size_original, bold=True),
            "partial": subtitle_font(look, look.size_original),
            "translation": subtitle_font(look, look.size_translation),
            "mark": subtitle_font(look, look.size_mark),
            "tag": subtitle_font(look, look.size_mark, bold=True),
        }
        self._shadow.setEnabled(look.effect != theme.OUTLINE)  # Outline only strokes each glyph instead
        self._shadow.setColor(QColor(look.effect_color))
        colors = theme.settings_colors()
        radius, space = tokens.RADII["radius_small"], self._space
        disabled = QColor(look.disabled_surface)
        disabled.setAlphaF(max(look.background_opacity, tokens.OPACITY_BACKGROUND_RANGE[0]))  # as see-through as its panel
        off = QColor(look.surface)  # a source switched off: the panel's own fill, as see-through as it (issue #1)
        off.setAlphaF(disabled.alphaF())
        self._controls.setStyleSheet(
            f"QPushButton {{ background: {colors['accent_control']}; color: {colors['text_on_accent']}; border: none;"
            f" border-radius: {radius}px; padding: {space['space_icon_gap']}px {space['space_pair_gap']}px; }}"
            f" QPushButton:hover {{ background: {colors['accent_control_hover']}; }}"  # clickable shows by color; the arrow stays
            f" QPushButton:disabled {{ background: {disabled.name(QColor.NameFormat.HexArgb)}; color: {look.disabled_text}; }}"
            # PC and Mic: on is filled like Start; off is outlined like a line's tag, so it reads without color (H5);
            # the outline is always there, so a switch never changes the button's size
            f' QPushButton[switch="true"] {{ border: {_HAIRLINE:g}px solid transparent; }}'
            f' QPushButton[switch="true"]:!checked {{ background: {off.name(QColor.NameFormat.HexArgb)}; color: {look.mark};'
            f" border-color: {look.mark}; }}"
            f' QPushButton[switch="true"]:!checked:hover {{ color: {look.original}; border-color: {look.original}; }}')
        for button in (self.start_button, self.stop_button, *self.source_buttons.values()):
            button.setFont(self._fonts["tag"])
        self._controls.adjustSize()
        self._show_controls()
        self._settle_rows()
        self.update()

    def set_show_source_marks(self, show: bool) -> None:
        self.show_source_marks = show
        self._settle_rows()
        self.update()

    def set_locked(self, locked: bool) -> None:
        """Locked: click-through, no buttons. Set on the live window, so it never hides (DI1)."""
        self.locked = locked
        self._show_controls()
        if self.windowHandle() is not None:
            self.windowHandle().setFlag(Qt.WindowType.WindowTransparentForInput, locked)
        self.update()

    def _show_controls(self) -> None:
        """Unlocked, Start and Stop show; while a session runs, a theme may ask to show them only under the mouse."""
        waits = self.look.controls_on_hover and self.running  # stopped, they stay, so the user sees it is ready
        self._controls.setVisible(not self.locked and (self._hovered or not waits))

    def enterEvent(self, event) -> None:
        self._hovered = True
        self._show_controls()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._show_controls()
        super().leaveEvent(event)

    def set_sources(self, sources: dict) -> None:
        """Each source's state as the app has it: shown on PC and Mic without a click going back (issue #1)."""
        for source, button in self.source_buttons.items():
            button.setChecked(bool(sources.get(source)))

    def set_running(self, running: bool) -> None:
        """Only the button that applies is enabled; stopped, the last lines stay, dimmed (SE3)."""
        self.running = running
        self.start_button.setEnabled(not running)
        self.stop_button.setEnabled(running)
        self._show_controls()
        self.update()

    def refresh(self) -> None:
        """The model changed. Each row still shown is drawn first where it was, then glides to its new place; a new
        row moves with the nearest older row kept (the nearest newer one at the top), so nothing jumps or overlaps.
        With no row kept -- a new session -- the rows simply appear."""
        targets = self._row_targets()
        kept = {key: height - self._targets[key] + self._shift(key) for key, height in targets.items() if key in self._targets}
        starts, above = {}, next(iter(kept.values()), 0.0)
        for key in targets:  # oldest first
            above = starts[key] = kept.get(key, above)
        self._targets = targets
        self._glide.stop()
        if any(abs(start) >= _HAIRLINE / 2 for start in starts.values()):  # less than half a pixel is no move
            self._starts, self._remaining = starts, 1.0
            self._glide.start()
        else:
            self._starts, self._remaining = {}, 0.0
        self.update()

    def _shift(self, key: tuple) -> float:
        """How far below its place a row is drawn right now."""
        return self._starts.get(key, 0.0) * self._remaining

    def _glided(self, remaining) -> None:
        self._remaining = float(remaining)
        self._text.update()

    def _settle_rows(self) -> None:
        """The layout changed under the rows -- the size, the type, the tags: they take their new places at once."""
        self._glide.stop()
        self._starts, self._remaining = {}, 0.0
        self._targets = self._row_targets()

    def _row_targets(self) -> dict[tuple, float]:
        """Each shown row's top as its height above the rows' bottom line, oldest first, laid out as paint_text lays it."""
        padding = self._space["space_panel_padding"]
        area = QRectF(self.rect()).adjusted(padding, padding, -padding, -padding)
        bottom, heights = area.bottom(), {}
        for row in reversed(self.model.rows()):
            top = self._paint_row(None, row, area, bottom)
            heights[row.key] = area.bottom() - top
            bottom = top - self._space["space_pair_gap"]
        return dict(reversed(heights.items()))

    # --- where it is -----------------------------------------------------------------

    def place(self, saved: dict) -> None:
        """The remembered place for this monitor setup, or bottom center of the main screen (DI1)."""
        main = QGuiApplication.primaryScreen().availableGeometry()
        width = round(main.width() * tokens.WINDOW_WIDTH_SHARE)
        self.setGeometry(*placement.place(saved, screens_now(), width, self.natural_height(), self._space["space_window_margin"]))

    def fit_height(self) -> None:
        """The line pairs or the type size changed: tall enough for them, the bottom edge and width kept."""
        geometry, height = self.geometry(), self.natural_height()
        self.setGeometry(geometry.x(), geometry.bottom() + 1 - height, geometry.width(), height)

    def reset_position(self) -> None:
        self.place({})

    def natural_height(self) -> int:
        """Tall enough for the visible pairs, one line each, with the band's space above them and the same below."""
        space = self._space
        pair = self._advance(self._fonts["original"]) + space["space_line_gap"] + self._advance(self._fonts["translation"])
        pairs = max(1, self.model.pairs)
        return round(2 * (space["space_panel_padding"] + self._band_height(True))
                     + pairs * pair + (pairs - 1) * space["space_pair_gap"])

    def moveEvent(self, event) -> None:
        self._settle.start()

    def resizeEvent(self, event) -> None:
        self._text.setGeometry(self.rect())
        padding = self._space["space_panel_padding"]
        self._controls.move(padding, padding)
        self._settle_rows()  # a new width wraps the lines anew
        self._settle.start()

    def _report_placement(self) -> None:
        rect = self.geometry()
        self.placement_changed.emit(placement.setup_key(screens_now()), [rect.x(), rect.y(), rect.width(), rect.height()])

    # --- moving and resizing (unlocked) -------------------------------------------------

    def _edges(self, position: QPointF):
        grip, edges = self._space["space_resize_grip"], []
        if position.x() < grip:
            edges.append(Qt.Edge.LeftEdge)
        elif position.x() > self.width() - grip:
            edges.append(Qt.Edge.RightEdge)
        if position.y() < grip:
            edges.append(Qt.Edge.TopEdge)
        elif position.y() > self.height() - grip:
            edges.append(Qt.Edge.BottomEdge)
        return edges

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self.windowHandle() is None:
            return
        edges = self._edges(event.position())
        if edges:
            combined = edges[0]
            for edge in edges[1:]:
                combined |= edge
            self.windowHandle().startSystemResize(combined)
        else:
            self.windowHandle().startSystemMove()

    def mouseMoveEvent(self, event) -> None:
        edges = set(self._edges(event.position()))
        shapes = Qt.CursorShape
        if edges in ({Qt.Edge.LeftEdge, Qt.Edge.TopEdge}, {Qt.Edge.RightEdge, Qt.Edge.BottomEdge}):
            shape = shapes.SizeFDiagCursor
        elif edges in ({Qt.Edge.RightEdge, Qt.Edge.TopEdge}, {Qt.Edge.LeftEdge, Qt.Edge.BottomEdge}):
            shape = shapes.SizeBDiagCursor
        elif edges & {Qt.Edge.LeftEdge, Qt.Edge.RightEdge}:
            shape = shapes.SizeHorCursor
        elif edges:
            shape = shapes.SizeVerCursor
        else:
            shape = shapes.SizeAllCursor
        self.setCursor(shape)

    # --- painting ----------------------------------------------------------------------

    def paintEvent(self, event) -> None:
        opacity = self.look.background_opacity
        if not self.locked:
            opacity = max(opacity, tokens.OPACITY_BACKGROUND_RANGE[0])  # something to grab
        if opacity <= 0:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        surface = QColor(self.look.surface)
        surface.setAlphaF(opacity)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(surface)
        radius = tokens.RADII["radius_panel"]
        painter.drawRoundedRect(QRectF(self.rect()), radius, radius)
        painter.end()

    def _advance(self, font) -> float:
        """One line's height: the subtitle line height times the font's size (H4)."""
        return tokens.LINE_HEIGHTS["line_subtitle"] * QFontInfo(font).pixelSize()

    def _band_height(self, with_marks: bool) -> float:
        marks = QFontMetricsF(self._fonts["mark"]).height() if with_marks else 0.0
        controls = 0.0 if self.locked else self._controls.sizeHint().height()
        return max(marks, controls)

    def paint_text(self, painter: QPainter, bounds: QRectF) -> None:
        """The status marks, then the rows from the bottom up (called by the text layer)."""
        space = self._space
        padding = space["space_panel_padding"]
        area = bounds.adjusted(padding, padding, -padding, -padding)
        marks = self.model.marks()
        rows_top = area.top() + self._band_height(bool(marks))  # the lines start right under the band
        if marks:
            rows_top = max(rows_top, self._paint_marks(painter, marks, area))  # or under marks moved below it
        painter.setClipRect(QRectF(bounds.left(), rows_top, bounds.width(), bounds.bottom() - rows_top))
        bottom = area.bottom() - self._band_height(True)  # the band's space again below, so top and bottom match
        reach = max(map(abs, self._starts.values()), default=0.0) * self._remaining  # rows still away from their places
        for row in reversed(self.model.rows()):
            shift = self._shift(row.key)  # gliding: drawn this far below its place
            bottom = self._paint_row(painter, row, area, bottom + shift) - shift - space["space_pair_gap"]
            if bottom + reach < rows_top:
                break

    def _paint_row(self, painter: QPainter | None, row: Row, area: QRectF, bottom: float) -> float:
        """One row, its bottom at bottom; returns its top. Without a painter it only measures."""
        final = row.kind == FINAL_ROW
        if painter is not None:
            alpha = theme.older_alpha(row.age) if final else 1.0
            painter.setOpacity(alpha if self.running else min(alpha, tokens.OPACITY_OLDER[-1]))
        if final:
            bottom = self._paint_block(painter, row.translation, self._fonts["translation"], self.look.translation, area, bottom)
        else:
            bottom -= self._advance(self._fonts["translation"])  # a line kept for its translation: turning final moves nothing
        bottom -= self._space["space_line_gap"]
        tag = self.source_tags.get(row.source) if self.show_source_marks else None
        font = self._fonts["original" if final else "partial"]
        top = self._paint_block(painter, row.original, font, self.look.original if final else self.look.partial, area, bottom, tag)
        if painter is not None:
            painter.setOpacity(1.0)
        return top

    def _paint_block(self, painter, text, font, color, area: QRectF, bottom: float, tag: str | None = None) -> float:
        """Wrapped lines ending at bottom, each starting on the one left edge after the marks' column, so a line
        still being spoken grows to the right and its words stay put; the tag in that column on the first line.
        Returns the top."""
        gutter = self._gutter()
        layout, lines = _wrap(text, font, area.width() - gutter)
        advance = self._advance(font)
        top = bottom - advance * len(lines)
        if painter is None:  # measuring only
            return top
        for number, line in enumerate(lines):
            line_top = top + number * advance
            if number == 0 and tag:
                self._paint_tag(painter, tag, area.left(), line_top, advance, self._tag_width(tag))
            words = text[line.textStart():line.textStart() + line.textLength()]
            baseline = line_top + (advance - line.height()) / 2 + line.ascent()
            self._paint_words(painter, QPointF(area.left() + gutter, baseline), font, words, color)
        return top

    def _gutter(self) -> float:
        """The source marks' column: the widest mark and its gap, so both sources' lines share one edge (H3)."""
        if not self.show_source_marks:
            return 0.0
        return max(self._tag_width(label) for label in self.source_tags.values()) + self._space["space_mark_gap"]

    def _paint_words(self, painter: QPainter, origin: QPointF, font, words: str, color: str) -> None:
        """Text at a baseline: outlined for Outline only, plain under the shadow layer otherwise."""
        if self.look.effect == theme.OUTLINE:
            path = QPainterPath()
            path.addText(origin, font, words)
            pen = QPen(QColor(self.look.effect_color), self._outline_width(font))
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.strokePath(path, pen)
            painter.fillPath(path, QColor(color))
            return
        painter.setFont(font)
        painter.setPen(QColor(color))
        painter.drawText(origin, words)

    def _outline_width(self, font) -> float:
        """The outline grows with the text: the token's width at the original line's size, less for smaller text."""
        return tokens.OUTLINE_TEXT_WIDTH * font.pointSizeF() / tokens.TYPE_SIZES["size_original"]

    def _tag_width(self, tag: str) -> float:
        return QFontMetricsF(self._fonts["tag"]).horizontalAdvance(tag) + 2 * self._space["space_icon_gap"]

    def _paint_tag(self, painter: QPainter, tag: str, left: float, line_top: float, advance: float, width: float) -> None:
        """The source tag: its label in a hairline rounded box (G4)."""
        metrics = QFontMetricsF(self._fonts["tag"])
        box = QRectF(left, line_top + (advance - metrics.height()) / 2, width, metrics.height())
        radius = tokens.RADII["radius_small"]
        if self.look.effect == theme.OUTLINE:
            painter.setPen(QPen(QColor(self.look.effect_color), _HAIRLINE + self._outline_width(self._fonts["tag"])))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(box, radius, radius)
        painter.setPen(QPen(QColor(self.look.mark), _HAIRLINE))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(box, radius, radius)
        origin = QPointF(box.left() + self._space["space_icon_gap"], box.top() + metrics.ascent())
        self._paint_words(painter, origin, self._fonts["tag"], tag, self.look.mark)

    def _mark_rows(self, marks: list[Mark], width: float) -> tuple[float, list[list[Mark]]]:
        """Where the marks go: how far below the band's top their first row is, and their rows, in order.

        One row beside the buttons while every mark fits there, as the band was drawn first. Otherwise
        (issue #8) they start below the buttons -- at the top while locked -- and wrap onto as many rows
        as the panel's width needs, so they never cover a button or run past the panel's left edge."""
        space, metrics = self._space, QFontMetricsF(self._fonts["mark"])
        widths = [metrics.capHeight() + space["space_icon_gap"] + metrics.horizontalAdvance(mark.label) for mark in marks]
        controls = None if self.locked else self._controls.sizeHint()
        beside = width - (controls.width() + space["space_mark_gap"] if controls else 0.0)
        if sum(widths) + space["space_mark_gap"] * (len(widths) - 1) <= beside:
            return 0.0, [marks]
        rows, used = [[]], 0.0
        for mark, need in zip(marks, widths):
            if rows[-1] and used + space["space_mark_gap"] + need > width:
                rows.append([])
            used = (used + space["space_mark_gap"] + need) if rows[-1] else need
            rows[-1].append(mark)
        return (controls.height() + space["space_line_gap"] if controls else 0.0), rows

    def _paint_marks(self, painter: QPainter, marks: list[Mark], area: QRectF) -> float:
        """Row by row, right to left from the panel's right edge: each mark's icon, then its label (H5).

        Returns where the marks end, so the lines start below them."""
        font, space = self._fonts["mark"], self._space
        metrics = QFontMetricsF(font)
        icon = metrics.capHeight()
        top, rows = self._mark_rows(marks, area.width())
        for row in rows:
            right, baseline = area.right(), area.top() + top + metrics.ascent()
            for mark in reversed(row):
                right -= metrics.horizontalAdvance(mark.label)
                self._paint_words(painter, QPointF(right, baseline), font, mark.label, self.look.mark)
                right -= space["space_icon_gap"] + icon
                self._paint_icon(painter, mark.kind, QRectF(right, baseline - icon, icon, icon))
                right -= space["space_mark_gap"]
            top += metrics.height() + space["space_line_gap"]
        return area.top() + top - space["space_line_gap"]

    def _paint_icon(self, painter: QPainter, kind: str, box: QRectF) -> None:
        """A small shape per mark kind, so a mark is told apart without its color; outlined in Outline only."""
        if self.look.effect == theme.OUTLINE:
            width = _HAIRLINE + self._outline_width(self._fonts["mark"])
            self._icon_shape(painter, kind, box, QColor(self.look.effect_color), width, outlined=True)
        self._icon_shape(painter, kind, box, QColor(self.look.recording if kind == RECORDING else self.look.mark), _HAIRLINE)

    @staticmethod
    def _icon_shape(painter: QPainter, kind: str, box: QRectF, color: QColor, width: float, outlined: bool = False) -> None:
        filled = kind in (RECORDING, STREAM_STOPPED, TRANSLATION_PAUSED)
        pen = QPen(color, width)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen if outlined or not filled else Qt.PenStyle.NoPen)
        painter.setBrush(color if filled else Qt.BrushStyle.NoBrush)
        middle = box.center()
        if kind == RECORDING:  # a dot
            painter.drawEllipse(box)
        elif kind == STREAM_STOPPED:  # a stop square
            painter.drawRect(box)
        elif kind == TRANSLATION_PAUSED:  # two bars
            bar = box.width() / 3
            painter.drawRect(QRectF(box.left(), box.top(), bar, box.height()))
            painter.drawRect(QRectF(box.right() - bar, box.top(), bar, box.height()))
        elif kind == SAVING:  # an arrow down
            painter.drawLine(QPointF(middle.x(), box.top()), QPointF(middle.x(), box.bottom()))
            painter.drawLine(QPointF(box.left(), middle.y()), QPointF(middle.x(), box.bottom()))
            painter.drawLine(QPointF(box.right(), middle.y()), QPointF(middle.x(), box.bottom()))
        elif kind == STREAM_TROUBLE:  # a warning triangle
            painter.drawPolygon([QPointF(middle.x(), box.top()), box.bottomRight(), box.bottomLeft()])
        elif kind == KEY_REJECTED_MARK:  # a cross
            painter.drawLine(box.topLeft(), box.bottomRight())
            painter.drawLine(box.topRight(), box.bottomLeft())
        elif kind == SOURCE_OFF:  # a ring with a slash: switched off on purpose
            painter.drawEllipse(box)
            slant = box.width() * (1 - 0.5 ** 0.5) / 2  # where the slash meets the ring, at 45 degrees
            painter.drawLine(QPointF(box.left() + slant, box.top() + slant), QPointF(box.right() - slant, box.bottom() - slant))
