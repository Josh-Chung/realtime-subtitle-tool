"""Themes as token sets, and the contrast bar every built-in theme meets (DI2, V1, T1-T4, C1-C3, H2)."""

import colorsys
import re
import tomllib
from pathlib import Path

import pytest

from realtime_subtitles.ui import theme, tokens

ROOT = Path(__file__).resolve().parents[2]
THEME_FOLDER = ROOT / "src" / "realtime_subtitles" / "ui" / "themes"
BLACK, WHITE = (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)


# The contrast formula again (WCAG 2), written apart from theme.py so the code is not checked against itself
def rgb(color: str) -> tuple:
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) / 255 for i in (0, 2, 4))


def luminance(color: tuple) -> float:
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in color]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def ratio(a: tuple, b: tuple) -> float:
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def over(top: tuple, alpha: float, under: tuple) -> tuple:
    return tuple(alpha * t + (1 - alpha) * u for t, u in zip(top, under))


def worst(look, color: str, alpha: float = 1.0) -> float:
    """The text's contrast against its background, the worse of pure black and pure white behind it (V1)."""
    if look.effect == "outline":
        backgrounds = [rgb(look.effect_color)]  # Outline only: against the text's own outline
    else:
        backgrounds = [over(rgb(look.surface), look.background_opacity, under) for under in (BLACK, WHITE)]
    return min(ratio(over(rgb(color), alpha, background), background) for background in backgrounds)


@pytest.mark.parametrize("name", theme.THEMES)
def test_every_built_in_theme_meets_the_contrast_bar_for_every_line_and_every_older_pair(name):
    look = theme.load_look(name)
    for role in ("original", "translation"):
        for alpha in tokens.OPACITY_OLDER:
            assert worst(look, getattr(look, role), alpha) >= tokens.CONTRAST_MIN, (name, role, alpha)
    for role in ("partial", "mark"):
        assert worst(look, getattr(look, role)) >= tokens.CONTRAST_MIN, (name, role)
    assert theme.contrast_problems(look) == []


def test_the_four_built_in_themes_are_the_ones_di2_names():
    assert [theme.load_look(name).label for name in theme.THEMES] == ["Dark glass", "Light glass", "Outline only", "High contrast"]
    assert theme.load_look("dark_glass").effect == "shadow" and theme.load_look("outline_only").effect == "outline"


def test_an_unknown_theme_name_falls_back_to_dark_glass():
    assert theme.load_look("neon").theme == "dark_glass"


def test_a_user_color_below_the_bar_is_used_and_warned_about():
    look = theme.load_look("dark_glass", {"translation_color": "#5A4A4A"})
    assert look.translation == "#5A4A4A"
    problems = theme.contrast_problems(look)
    assert len(problems) == 1 and "translation" in problems[0] and "4.5:1" in problems[0]


def test_a_user_background_opacity_too_low_for_the_bar_is_warned_about():
    look = theme.load_look("dark_glass", {"background_opacity": 0.3})
    assert look.background_opacity == 0.3 and theme.contrast_problems(look) != []


def test_the_background_opacity_setting_stays_inside_its_range():
    assert theme.load_look("dark_glass", {"background_opacity": 0.05}).background_opacity == tokens.OPACITY_BACKGROUND_RANGE[0]
    assert theme.load_look("dark_glass", {"background_opacity": 3}).background_opacity == tokens.OPACITY_BACKGROUND_RANGE[1]


def test_the_users_font_and_size_re_point_the_tokens_and_scale_the_whole_set():
    look = theme.load_look("dark_glass", {"font_family": "Microsoft YaHei UI", "font_size": 33})
    assert look.font_family == "Microsoft YaHei UI"
    assert (look.size_original, look.size_translation) == (33, round(33 * 17 / 22))


def test_by_default_the_bundled_face_is_used():
    look = theme.load_look("dark_glass")
    assert look.font_family == tokens.FONT_FAMILY and look.size_original == tokens.TYPE_SIZES["size_original"]


def test_older_pairs_fade_one_step_each_and_keep_the_last_step():
    assert [theme.older_alpha(age) for age in range(5)] == [1.0, 0.86, 0.74, 0.74, 0.74]


def test_the_settings_window_text_meets_the_bar():
    colors = theme.settings_colors()
    surface, control, accent = rgb(colors["surface_settings"]), rgb(colors["surface_control"]), rgb(colors["accent_control"])
    hovered = rgb(colors["accent_control_hover"])  # Start or Stop under the mouse (issue #3)
    for text, background in [("text_settings", surface), ("text_help", surface), ("text_settings", control), ("text_on_accent", accent),
                             ("text_on_accent", hovered)]:
        assert ratio(rgb(colors[text]), background) >= tokens.CONTRAST_MIN, text


# --- Token rules: the value sets themselves (T2, C1, C3, H2)

def hls(color: str) -> tuple:
    return colorsys.rgb_to_hls(*rgb(color))


@pytest.mark.parametrize("name", theme.THEMES)
def test_a_disabled_button_sits_close_to_its_panel_and_its_word_is_quiet_but_still_there(name):
    """Josh's review: a disabled Start or Stop must not stand out from the panel it sits on, over any video."""
    look = theme.load_look(name)
    opacity = max(look.background_opacity, tokens.OPACITY_BACKGROUND_RANGE[0])  # the buttons show only while unlocked
    for under in (BLACK, WHITE):
        panel = over(rgb(look.surface), opacity, under)
        fill = over(rgb(look.disabled_surface), opacity, panel)  # as see-through as its panel
        assert ratio(fill, panel) <= 2.0, (name, under)
        assert 1.5 <= ratio(rgb(look.disabled_text), fill) <= 3.0, (name, under)


def test_there_are_three_base_colors_all_morandi_swatches():
    rules = (ROOT / ".workflow-references" / "visual-presentation.md").read_text(encoding="utf-8")
    palette_section = rules.split("## The Morandi palette", 1)[1].split("\n## ", 1)[0]
    palette = {code.upper() for code in re.findall(r"`(#[0-9A-Fa-f]{6})`", palette_section)}
    assert len(palette) == 36
    assert {tokens.BASE_GROUND, tokens.BASE_INK, tokens.BASE_RECORDING} <= palette


def test_every_other_color_is_a_step_on_a_base_ramp_named_by_its_lightness():
    for name, color in tokens.COLORS.items():
        if name in ("black", "white", "red_recording", "parchment_91"):
            continue
        base = tokens.BASE_GROUND if name.startswith("plum_") else tokens.BASE_INK
        base_hue, _, base_saturation = hls(base)
        lightness = int(name.rsplit("_", 1)[1]) / 100  # the name says the step
        expected = colorsys.hls_to_rgb(base_hue, lightness, base_saturation)
        assert color == "#%02X%02X%02X" % tuple(round(v * 255) for v in expected), name  # the base's hue and saturation, exactly
    assert tokens.COLORS["parchment_91"] == tokens.BASE_INK and tokens.COLORS["red_recording"] == tokens.BASE_RECORDING


def test_each_dimension_keeps_to_a_small_fixed_set():
    spaces = list(tokens.SPACE.values())
    steps = [b - a for a, b in zip(spaces, spaces[1:])]
    assert 5 <= len(spaces) <= 7 and all(step > 0 for step in steps) and steps == sorted(steps)  # the steps grow
    assert len(tokens.TYPE_SIZES) <= 7 and len(tokens.WEIGHTS) <= 3 and 1 <= len(tokens.RADII) <= 3
    assert len(tokens.OPACITY_OLDER) - 1 + 1 <= 4  # two fade steps plus the background setting
    assert len({tokens.OUTLINE_TEXT_WIDTH, tokens.SHADOW_TEXT_BLUR}) <= 2


@pytest.mark.parametrize("path", sorted(THEME_FOLDER.glob("*.toml")), ids=lambda path: path.stem)
def test_every_role_in_a_theme_file_points_at_a_known_primitive(path):
    roles = tomllib.loads(path.read_text(encoding="utf-8"))
    known = tokens.COLORS | tokens.SPACE
    for role, value in roles.items():
        if isinstance(value, str) and role not in ("label", "text_effect"):
            assert value in known, (path.name, role, value)


def test_space_inside_a_pair_is_a_full_step_smaller_than_space_between_pairs():
    layout = tomllib.loads((THEME_FOLDER / "layout.toml").read_text(encoding="utf-8"))
    order = list(tokens.SPACE)
    assert order.index(layout["space_pair_gap"]) - order.index(layout["space_line_gap"]) >= 1
    assert theme.layout()["space_line_gap"] < theme.layout()["space_pair_gap"]


def test_the_users_original_color_is_used_too():
    assert theme.load_look("light_glass", {"original_color": "#2B1F22"}).original == "#2B1F22"


def test_a_malformed_user_color_is_ignored():
    assert theme.load_look("dark_glass", {"original_color": "red"}).original == theme.load_look("dark_glass").original


def test_a_color_that_passes_only_while_new_is_warned_about_since_older_pairs_fade():
    look = theme.load_look("dark_glass", {"original_color": "#C8A27A"})  # 4.5:1 as the newest pair, 3.2:1 once faded
    problems = theme.contrast_problems(look)
    assert len(problems) == 1 and "original" in problems[0]
