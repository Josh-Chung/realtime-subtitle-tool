"""The subtitle typeface: bundled, CJK-capable, with a fallback list (V1, TR3)."""

from dataclasses import replace

from realtime_subtitles.ui import theme, tokens
from realtime_subtitles.ui.typeface import families_used, load_bundled_fonts, missing_glyphs, subtitle_font

TR3_EXAMPLE = "这个 PR 我等下 review"  # translation.md TR3: Chinese and English in one line


def test_the_bundled_typeface_loads(qapp):
    assert tokens.FONT_FAMILY in load_bundled_fonts()


def test_the_mixed_example_renders_with_no_missing_glyph_in_the_bundled_face(qapp):
    load_bundled_fonts()
    look = theme.load_look("dark_glass")
    for size, bold in ((look.size_original, True), (look.size_translation, False)):
        font = subtitle_font(look, size, bold)
        assert missing_glyphs(TR3_EXAMPLE, font) == 0
        assert families_used(TR3_EXAMPLE, font) == {tokens.FONT_FAMILY}


def test_a_user_font_without_chinese_falls_back_to_the_bundled_face_for_chinese(qapp):
    load_bundled_fonts()
    look = replace(theme.load_look("dark_glass"), font_family="Arial")
    font = subtitle_font(look, look.size_original)
    assert missing_glyphs(TR3_EXAMPLE, font) == 0
    assert families_used("我等下", font) == {tokens.FONT_FAMILY}
    assert families_used("review", font) == {"Arial"}


def test_a_character_no_font_has_is_reported_missing(qapp):
    font = subtitle_font(theme.load_look("dark_glass"), 22)
    assert missing_glyphs("\U0010FFFD", font) == 1  # a private-use character in the last plane
