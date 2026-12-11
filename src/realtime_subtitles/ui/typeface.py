"""The subtitle typeface: the bundled Noto Sans SC, then a fallback list (V1, TR3).

The font files ship inside the app: packaging/fetch_fonts.py puts them in
ui/fonts/ and checks each against ui/fonts.toml, and the build carries the
folder. load_bundled_fonts() registers them with Qt once per run. A
subtitle font names the user's family first, then the bundled face, then
Windows' own CJK face, so a line mixing Chinese and English renders in full
even when the user picks a font without Chinese -- and still renders, in
Windows' face, if the bundled files are missing.
"""

import tomllib
from importlib import resources

from PySide6.QtGui import QFont, QFontDatabase, QTextLayout

from realtime_subtitles.ui import tokens

_FONT_SUFFIX = ".otf"
_loaded: list[str] | None = None


def load_bundled_fonts() -> list[str]:
    """Register the bundled font files with Qt (once); the families they hold."""
    global _loaded
    if _loaded is None:
        package = resources.files(__package__)
        pins = tomllib.loads(package.joinpath("fonts.toml").read_text(encoding="utf-8"))
        families: set[str] = set()
        for name in (pin["name"] for pin in pins["files"] if pin["name"].endswith(_FONT_SUFFIX)):
            path = package.joinpath("fonts", name)
            if path.is_file() and (font_id := QFontDatabase.addApplicationFont(str(path))) >= 0:
                families.update(QFontDatabase.applicationFontFamilies(font_id))
        _loaded = sorted(families)
    return list(_loaded)


def subtitle_font(look, size: int, bold: bool = False) -> QFont:
    """The user's family, then the bundled face, then Windows' CJK face, at size points."""
    font = QFont()
    font.setFamilies(list(dict.fromkeys([look.font_family, tokens.FONT_FAMILY, tokens.FONT_FALLBACK])))
    font.setPointSize(size)
    font.setWeight(QFont.Weight(tokens.WEIGHTS["weight_bold" if bold else "weight_regular"]))
    return font


def _glyph_runs(text: str, font: QFont) -> list:
    layout = QTextLayout(text, font)
    layout.beginLayout()
    while (line := layout.createLine()).isValid():
        line.setLineWidth(float(len(text) * font.pointSize() * 4))  # wide enough for one line
    layout.endLayout()
    return layout.glyphRuns()


def missing_glyphs(text: str, font: QFont) -> int:
    """How many characters of text no font in the list can draw (each would show as an empty box)."""
    return sum(1 for run in _glyph_runs(text, font) for index in run.glyphIndexes() if index == 0)


def families_used(text: str, font: QFont) -> set[str]:
    """The font families that actually draw text."""
    return {run.rawFont().familyName() for run in _glyph_runs(text, font)}
