"""Every visual value the windows use, defined once (visual-presentation.md T1-T4).

These are the primitives: positions in fixed value sets (T2). The windows
never use them directly; a theme (themes/*.toml) points each semantic role
at a primitive (T3), and the user's settings re-point roles (DI2). Nothing
outside this module and the theme files may type a color, a length, a size,
a weight, a radius, an opacity or a duration (T5, checked by a test).

Color (C1, C3): three base colors, all Morandi palette swatches -- a
plum-brown ground, a parchment ink and the palette's only red for the
recording dot. Every other color is a step on a base's ramp: the same hue
and saturation, another HSL lightness, named by that lightness in percent.
Pure black and white are chosen for High contrast only. Direction "Cinema
Ink", picked by Josh on 2026-12-10 (MEMORY.md).
"""

BASE_GROUND = "#6A4D52"  # Morandi swatch, plum-brown
BASE_INK = "#F6E9D9"  # Morandi swatch, parchment
BASE_RECORDING = "#935256"  # Morandi swatch, the palette's only red

COLORS = {
    # the ground ramp
    "plum_08": "#181112",
    "plum_12": "#231A1B",
    "plum_16": "#2F2225",
    "plum_20": "#3B2B2E",
    "plum_22": "#412F32",
    "plum_24": "#473437",
    "plum_30": "#594045",
    "plum_70": "#BFA6AB",
    "plum_90": "#EAE1E3",
    "plum_94": "#F2EDEE",
    # the ink ramp
    "parchment_72": "#E4BC8C",
    "parchment_78": "#EACAA4",
    "parchment_80": "#EBCFAD",
    "parchment_83": "#EED6B9",
    "parchment_90": "#F5E7D6",
    "parchment_91": BASE_INK,
    "red_recording": BASE_RECORDING,
    # chosen for High contrast; also the two backgrounds every glass theme is checked over (V1)
    "black": "#000000",
    "white": "#FFFFFF",
}

# Spacing (T2): ratio steps, so no two gaps land a few pixels apart; pixels at 100% scaling
SPACE = {"space_1": 4, "space_2": 8, "space_3": 12, "space_4": 16, "space_5": 24, "space_6": 32}

# Type (H4): point sizes, scaled as one set by the user's font-size setting
TYPE_SIZES = {"size_original": 22, "size_translation": 17, "size_heading": 14, "size_body": 10, "size_help": 9}
WEIGHTS = {"weight_regular": 400, "weight_bold": 700}  # the bundled Noto Sans SC has exactly these two
LINE_HEIGHTS = {"line_subtitle": 1.3, "line_settings": 1.4}
FONT_SIZE_RANGE = (12, 40)  # the user's font size: the original line's points; the rest scale with it (DI2)
MEASURE_CHARACTERS = 72  # H4: settings text wraps before this many average characters
FONT_FAMILY = "Noto Sans SC"  # bundled (ui/fonts.toml); covers Chinese and Latin in one face
FONT_FALLBACK = "Microsoft YaHei UI"  # built into Windows, CJK-capable, used while the bundled face is missing
# The settings windows' face in a Traditional interface (issue #5): the bundled face draws mainland shapes. In the
# main table of Microsoft's Windows 11 font list, not a Feature on Demand (learn.microsoft.com/typography/fonts/
# windows_11_font_list, updated 2022-06-16, read 2026-12-18).
FONT_TRADITIONAL = "Microsoft JhengHei UI"

RADII = {"radius_panel": 8, "radius_small": 4}  # panels and windows; marks and controls (G4)

# Shadow and outline (T2: two levels)
OUTLINE_TEXT_WIDTH = 3  # Outline only: the stroke around each glyph, pixels at 100% scaling
SHADOW_TEXT_BLUR = 6  # every other theme: a soft shadow behind the text, pixels at 100% scaling

# Opacity (T2): the background setting is one token with a range; older pairs fade in two steps (G3)
OPACITY_BACKGROUND_RANGE = (0.3, 1.0)
OPACITY_OLDER = (1.0, 0.86, 0.74)  # the newest pair, then each older pair; older ones keep the last step

LINE_PAIRS_RANGE = (1, 6)  # the visible pairs the user can choose (DI2); three by default
WINDOW_WIDTH_SHARE = 0.6  # the subtitle window's default width, of the main screen's (DI1); its height fits the pairs

MOTION_SCROLL_MS = 180  # an older pair moving up (T2: the only motion)
MOTION_SCROLL_EASING = "OutCubic"  # Qt's curve name: quick at first, then settling, so the eye lands where the line stops

CONTRAST_MIN = 4.5  # V1: every text against its background, the worse of pure black and pure white behind glass
