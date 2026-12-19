"""F1: which clipboard formats are saved and put back (#7). The real clipboard is used only by
--check-clipboard-history, run with the user's yes."""

from realtime_subtitles.lookup import clipboard


def test_formats_held_in_global_memory_are_kept_and_handles_are_not():
    texts, dib, file_list, locale, dib_v5, registered = (1, 7, 13), 8, 15, 16, 17, 0xC0A1
    assert all(clipboard.kept(format_id) for format_id in (*texts, dib, file_list, locale, dib_v5, registered))
    bitmap, metafile, palette, enhanced, owner_display, display = 2, 3, 9, 14, 0x80, (0x82, 0x83, 0x8E)
    private_and_gdi = (0x200, 0x2FF, 0x300, 0x3FF)
    assert not any(clipboard.kept(format_id)
                   for format_id in (bitmap, metafile, palette, enhanced, owner_display, *display, *private_and_gdi))


def test_text_goes_on_the_clipboard_as_utf16_ending_in_a_null():
    assert clipboard.unicode_text("划词 ok") == "划词 ok".encode("utf-16-le") + b"\0\0"
    assert clipboard.from_unicode_text("划词 ok".encode("utf-16-le") + b"\0\0junk") == "划词 ok"
