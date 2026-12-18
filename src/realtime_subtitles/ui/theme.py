"""Themes: semantic roles pointed at tokens, then the user's settings on top (DI2, V1).

A theme file (themes/*.toml) maps each role -- the panel, the original,
translation and partial lines, the source mark, the recording dot, the text
effect -- to a primitive in tokens.py. load_look() resolves one theme and
applies the user's font, font size, background opacity and line colors;
the window paints only what a Look holds, so a changed setting is a new
Look, shown at once (DI2). Qt-free, so every rule here is a plain test.

Contrast (V1): every text tone, including the faded older pairs, is
measured against its background -- for the glass themes the panel at its
opacity over pure black and over pure white, the worse of the two; for
Outline only the text's own outline. A user setting below the bar is
applied and reported by contrast_problems(), never refused.
"""

import re
import tomllib
from dataclasses import dataclass
from importlib import resources

from realtime_subtitles.infra.wording import t
from realtime_subtitles.ui import tokens

THEMES = ("dark_glass", "light_glass", "outline_only", "high_contrast")
DEFAULT_THEME = THEMES[0]
OUTLINE = "outline"
_COLOR = re.compile(r"#[0-9A-Fa-f]{6}")
_SCALED_BY_THE_USER = {"size_original", "size_translation", "size_body"}  # the subtitle set, not the settings window's


@dataclass(frozen=True)
class Look:
    """Everything the subtitle window paints with: resolved values, no names."""

    theme: str
    surface: str
    background_opacity: float
    original: str
    translation: str
    partial: str
    mark: str
    recording: str
    effect: str  # "shadow" or "outline"
    effect_color: str
    disabled_surface: str  # a disabled Start or Stop, drawn at the panel's opacity
    disabled_text: str
    controls_on_hover: bool  # while a session runs, Start and Stop show only while the mouse is over the window
    font_family: str
    size_original: int
    size_translation: int
    size_mark: int


def theme_name(theme: str) -> str:
    """A built-in theme's name, in the interface's language (issue #5)."""
    return {"dark_glass": t("Dark glass"), "light_glass": t("Light glass"), "outline_only": t("Outline only"),
            "high_contrast": t("High contrast")}[theme]


def _read(name: str) -> dict:
    return tomllib.loads(resources.files(__package__).joinpath("themes", f"{name}.toml").read_text(encoding="utf-8"))


def _color(value) -> str | None:
    return value if isinstance(value, str) and _COLOR.fullmatch(value) else None


def load_look(theme: str, overrides: dict | None = None) -> Look:
    """The named theme (Dark glass if the name is unknown) with the user's settings applied."""
    theme = theme if theme in THEMES else DEFAULT_THEME
    roles, user = _read(theme), overrides or {}
    low, high = tokens.OPACITY_BACKGROUND_RANGE
    opacity = roles["opacity_background"]
    if isinstance(user.get("background_opacity"), (int, float)) and theme != "outline_only":
        opacity = min(high, max(low, float(user["background_opacity"])))
    size = user.get("font_size")
    scale = size / tokens.TYPE_SIZES["size_original"] if isinstance(size, (int, float)) and size > 0 else 1.0
    sizes = {name: round(points * scale) if name in _SCALED_BY_THE_USER else points for name, points in tokens.TYPE_SIZES.items()}
    family = user.get("font_family")
    return Look(
        theme=theme,
        surface=tokens.COLORS[roles["surface_window"]],
        background_opacity=opacity,
        original=_color(user.get("original_color")) or tokens.COLORS[roles["text_original"]],
        translation=_color(user.get("translation_color")) or tokens.COLORS[roles["text_translation"]],
        partial=tokens.COLORS[roles["text_partial"]],
        mark=tokens.COLORS[roles["mark_source"]],
        recording=tokens.COLORS[roles["state_recording"]],
        effect=roles["text_effect"],
        effect_color=tokens.COLORS[roles["effect_color"]],
        disabled_surface=tokens.COLORS[roles["surface_disabled"]],
        disabled_text=tokens.COLORS[roles["text_disabled"]],
        controls_on_hover=roles["controls_on_hover"],
        font_family=family if isinstance(family, str) and family.strip() else tokens.FONT_FAMILY,
        size_original=sizes["size_original"],
        size_translation=sizes["size_translation"],
        size_mark=sizes["size_body"],
    )


def older_alpha(age: int) -> float:
    """How strongly a pair is drawn: 0 is the newest; older pairs fade one step each, then keep the last step (G3)."""
    return tokens.OPACITY_OLDER[min(age, len(tokens.OPACITY_OLDER) - 1)]


def _rgb(color: str) -> tuple:
    return tuple(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))


def _luminance(color: tuple) -> float:
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in color]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a: tuple, b: tuple) -> float:
    """The WCAG contrast ratio of two colors given as 0-1 RGB."""
    high, low = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def _over(top: tuple, alpha: float, under: tuple) -> tuple:
    return tuple(alpha * t + (1 - alpha) * u for t, u in zip(top, under))


def worst_contrast(look: Look, color: str, alpha: float = 1.0) -> float:
    """The text color's contrast at alpha, against the worst background it can have (V1)."""
    if look.effect == OUTLINE:
        backgrounds = [_rgb(look.effect_color)]
    else:
        backgrounds = [_over(_rgb(look.surface), look.background_opacity, _rgb(tokens.COLORS[under])) for under in ("black", "white")]
    return min(contrast(_over(_rgb(color), alpha, background), background) for background in backgrounds)


def contrast_problems(look: Look) -> list[str]:
    """One warning per text below the bar; empty when every text meets it (DI2)."""
    checks = {
        "original": (look.original, tokens.OPACITY_OLDER),
        "translation": (look.translation, tokens.OPACITY_OLDER),
        "partial": (look.partial, (1.0,)),
        "mark": (look.mark, (1.0,)),
    }
    reached = {what: min(worst_contrast(look, color, alpha) for alpha in alphas) for what, (color, alphas) in checks.items()}
    least = tokens.CONTRAST_MIN
    sentences = {  # whole sentences, so each can be translated as a whole (issue #5)
        "original": t("The original line reaches only {reached:.1f}:1 against the background; "
                      "{least}:1 keeps it readable over any video.", reached=reached["original"], least=least),
        "translation": t("The translation line reaches only {reached:.1f}:1 against the background; "
                         "{least}:1 keeps it readable over any video.", reached=reached["translation"], least=least),
        "partial": t("The partial line reaches only {reached:.1f}:1 against the background; "
                     "{least}:1 keeps it readable over any video.", reached=reached["partial"], least=least),
        "mark": t("The source mark reaches only {reached:.1f}:1 against the background; "
                  "{least}:1 keeps it readable over any video.", reached=reached["mark"], least=least),
    }
    return [sentences[what] for what in checks if reached[what] < least]


def settings_colors() -> dict[str, str]:
    """The settings window's roles, resolved to colors."""
    return {role: tokens.COLORS[primitive] for role, primitive in _read("settings").items()}


def layout() -> dict[str, int]:
    """The layout roles, resolved to pixels at 100% scaling."""
    return {role: tokens.SPACE[primitive] for role, primitive in _read("layout").items()}
