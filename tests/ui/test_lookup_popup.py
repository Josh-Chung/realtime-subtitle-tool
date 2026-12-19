"""F4: the lookup popup (#7): what each state shows, the choices it sends, where it opens."""

import ctypes
from ctypes import wintypes

import pytest
import shiboken6
from PySide6.QtCore import QByteArray, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from realtime_subtitles.app.lookups import (ASK_COPY, CANCEL, COPY_ALWAYS, COPY_NO, COPY_YES, COPYING, HIDE, NO_TRANSLATOR,
                                            NOT_TRANSLATED, NOTHING_SELECTED, PAUSED, PRIVATE, READING, SEND,
                                            TOO_LONG, TRANSLATE_ANYWAY, TRANSLATED, TRANSLATING, UNREADABLE,
                                            CopyNotes, LookupState)
from realtime_subtitles.lookup.clipboard_history import DELETED, FAILED, HISTORY_OFF, NOT_FOUND, REFUSED
from realtime_subtitles.lookup.privacy import find_private
from realtime_subtitles.ui import lookup_popup, theme
from realtime_subtitles.ui.lookup_popup import LookupPopup, popup_place
from realtime_subtitles.ui.settings_parts import measure

CARD = "4111 1111 1111 1111"


@pytest.fixture
def popup(qapp):
    copied, given_back, chosen, switch, quiet = [], [], [], [], []
    made = LookupPopup(copy=copied.append, give_back=lambda: given_back.append(True))
    made.chosen.connect(lambda number, choice: chosen.append((number, choice)))
    made.switch_asked.connect(lambda: switch.append(True))
    made.quiet_asked.connect(lambda: quiet.append(True))
    made.copied, made.given_back, made.choices, made.switch = copied, given_back, chosen, switch
    made.quiet = quiet
    yield made
    made.close()
    made.deleteLater()


def buttons_shown(popup) -> list[str]:
    return [button.text() for button in popup.buttons() if not button.isHidden()]


def click(popup, label: str) -> None:
    [button] = [b for b in popup.buttons() if b.text() == label and not b.isHidden()]
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)


def test_while_reading_and_translating_the_translation_waits_and_nothing_is_asked(popup):
    popup.show_state(LookupState(1, READING))
    assert popup.translation.text() == "..." and buttons_shown(popup) == []

    popup.show_state(LookupState(1, TRANSLATING, "look this up"))
    assert "look this up" in popup.selected.text() and popup.translation.text() == "..."
    assert buttons_shown(popup) == []


def test_a_translation_is_shown_with_copy_which_copies_it(popup):
    popup.show_state(LookupState(1, TRANSLATED, "look this up", "查一下"))

    assert popup.translation.text() == "查一下" and buttons_shown(popup) == ["Copy"]
    click(popup, "Copy")
    assert popup.copied == ["查一下"]


def test_a_hidden_part_the_translation_lost_is_shown_after_it(popup):
    popup.show_state(LookupState(1, TRANSLATED, f"card {CARD}", "卡", lost=(CARD,)))
    assert CARD in popup.message.text() and not popup.message.isHidden()


def test_private_text_is_marked_named_and_asked_about(popup):
    text = f"My card is {CARD}, thanks"
    popup.show_state(LookupState(3, PRIVATE, text, private=tuple(find_private(text))))

    assert f"<b><u>{CARD}</u></b>" in popup.selected.text()  # marked by weight and line, never color alone (H5)
    assert "private data" in popup.message.text() and "a card number" in popup.message.text()
    assert buttons_shown(popup) == ["Hide them and send the rest", "Send anyway", "Cancel"]
    assert popup.translation.isHidden()


@pytest.mark.parametrize("label, choice", [("Hide them and send the rest", HIDE), ("Send anyway", SEND)])
def test_each_privacy_choice_is_sent_for_the_lookup_it_answers(popup, label, choice):
    text = f"card {CARD}"
    popup.show_state(LookupState(3, PRIVATE, text, private=tuple(find_private(text))))
    popup.show_state(LookupState(4, PRIVATE, text, private=tuple(find_private(text))))

    click(popup, label)

    assert popup.choices == [(4, choice)]


def test_cancel_and_esc_close_the_popup_and_give_the_keyboard_back(popup):
    text = f"card {CARD}"
    popup.show_state(LookupState(5, PRIVATE, text, private=tuple(find_private(text))))
    click(popup, "Cancel")
    assert popup.choices == [(5, CANCEL)] and popup.given_back == [True]

    popup.show_state(LookupState(6, TRANSLATED, "look this up", "查一下"))
    QTest.keyClick(popup, Qt.Key.Key_Escape)
    assert popup.given_back == [True, True] and popup.isHidden()


def test_an_over_long_selection_gives_its_count_and_offers_translate_anyway(popup):
    popup.show_state(LookupState(7, TOO_LONG, "x" * 2_001))

    assert "2,001" in popup.message.text() and "$" not in popup.message.text()
    assert buttons_shown(popup) == ["Translate anyway", "Cancel"]
    click(popup, "Translate anyway")
    assert popup.choices == [(7, TRANSLATE_ANYWAY)]


def test_a_paid_translator_s_ask_names_its_estimated_cost_or_that_none_is_known(popup):
    popup.show_state(LookupState(8, TOO_LONG, "x" * 2_001, paid=True, cost=0.01234))
    assert "$0.0123" in popup.message.text()

    popup.show_state(LookupState(9, TOO_LONG, "x" * 2_001, paid=True, cost=None))
    assert "no price is known" in popup.message.text()


def test_while_paused_the_popup_offers_the_switch_window(popup):
    popup.show_state(LookupState(10, PAUSED, "look this up"))

    assert "paused" in popup.message.text() and buttons_shown(popup) == ["Switch translator..."]
    click(popup, "Switch translator...")
    assert popup.switch == [True]


@pytest.mark.parametrize("state, words", [
    (LookupState(11, NOTHING_SELECTED), "No selected text was found"),  # VS Code hides its selection (2026-12-19)
    (LookupState(11, UNREADABLE), "Could not read the selected text"),
    (LookupState(11, NOT_TRANSLATED, "look this up"), "Could not translate"),
    (LookupState(11, NO_TRANSLATOR, "look this up", message="No key for Microsoft Translator."), "No key"),
])
def test_each_dead_end_says_what_happened_in_words(popup, state, words):
    popup.show_state(state)
    assert words in popup.message.text() and buttons_shown(popup) == []


def test_the_selected_text_shows_at_most_six_lines(popup):
    ten_lines = "\n".join(f"line {n}" for n in range(1, 11))
    kept = lookup_popup.first_lines(ten_lines, popup.selected.font(), measure())
    assert kept == "\n".join(f"line {n}" for n in range(1, 7)) + "…"

    paragraph = "word " * 400
    kept = lookup_popup.first_lines(paragraph, popup.selected.font(), measure())
    assert kept.endswith("…") and len(kept) < len(paragraph)
    assert lookup_popup.first_lines("short", popup.selected.font(), measure()) == "short"


@pytest.mark.parametrize("pointer, size, expected", [
    ((100, 100), (200, 100), (112, 112)),  # below and right of the pointer
    ((950, 100), (200, 100), (738, 112)),  # no room on the right: left of it
    ((100, 750), (200, 100), (112, 638)),  # no room below: above it
    ((500, 400), (1200, 900), (0, 0)),  # bigger than the screen: its top left corner
])
def test_the_popup_opens_by_the_pointer_and_inside_the_work_area(pointer, size, expected):
    assert popup_place(pointer, size, (0, 0, 1000, 800), 12) == expected


def test_the_popup_shows_at_once_but_takes_the_keyboard_only_when_told(popup, qapp):
    """The selection is read from the program that has the keyboard: a popup that took it while the reading was under
    way was read in its place (Josh, 2026-12-19: python.exe read instead of Chrome and Typora)."""
    popup.open_at(QPoint(200, 200))
    qapp.processEvents()
    assert popup.isVisible() and not popup.isActiveWindow()

    popup.take_keyboard()
    assert QTest.qWaitForWindowActive(popup, 1000)


# --- reading by copying (F1) ---------------------------------------------------------------------------------

def test_the_copy_offer_says_what_copying_does(popup, qapp):
    popup.open_at(QPoint(200, 200))
    popup.show_state(LookupState(4, ASK_COPY, history_on=True, cloud_sync_on=False))

    assert buttons_shown(popup) == ["Read it by copying", "Always read it by copying", "Don't copy"]
    words = popup.message.text()
    assert "on the clipboard for a moment" in words and "removed from clipboard history" in words
    assert "oldest unpinned entry" in words and "other devices" not in words


def answer_to_a_click(popup) -> tuple:
    """The popup's answer when Windows asks whether a click on it may take the keyboard; Qt passes the message
    as a VoidPtr."""
    message = wintypes.MSG(message=lookup_popup.WM_MOUSEACTIVATE)
    return popup.nativeEvent(QByteArray(b"windows_generic_MSG"), shiboken6.VoidPtr(ctypes.addressof(message)))


def test_until_the_popup_is_given_the_keyboard_a_click_on_it_does_not_take_it(popup, qapp):
    """In WeChat a copy after a click on the offer's yes that took the keyboard copied nothing (Josh,
    2026-12-19). The values are WinUser.h's, Windows SDK 10.0.26100.0."""
    assert (lookup_popup.WM_MOUSEACTIVATE, lookup_popup.MA_NOACTIVATE) == (0x0021, 3)
    popup.open_at(QPoint(200, 200))
    popup.show_state(LookupState(4, ASK_COPY, history_on=True))
    assert answer_to_a_click(popup) == (True, lookup_popup.MA_NOACTIVATE)

    popup.take_keyboard()
    assert answer_to_a_click(popup)[0] is False  # Qt's own answer, which lets the click take the keyboard
    popup.open_at(QPoint(200, 200))  # the next lookup
    assert answer_to_a_click(popup) == (True, lookup_popup.MA_NOACTIVATE)


def extended_style(popup) -> int:
    return ctypes.WinDLL("user32").GetWindowLongW(int(popup.winId()), lookup_popup.foreground.GWL_EXSTYLE)


def test_until_the_popup_is_given_the_keyboard_a_click_on_it_leaves_the_program_in_front(popup, qapp):
    """Refusing the keyboard was not enough: a click on the offer still took the front from WeChat, and no
    window had it as the copy began, which then would not send Ctrl+C (Josh's try, watched, 2026-12-19).
    WS_EX_NOACTIVATE: a window with it "does not become the foreground window when the user clicks it"
    (learn.microsoft.com, Extended Window Styles, updated 2025-07-16)."""
    no_activate = lookup_popup.foreground.WS_EX_NOACTIVATE
    popup.open_at(QPoint(200, 200))
    popup.show_state(LookupState(4, ASK_COPY, history_on=True))
    qapp.processEvents()
    assert extended_style(popup) & no_activate  # on the real window, as shown

    popup.take_keyboard()
    assert not extended_style(popup) & no_activate and QTest.qWaitForWindowActive(popup, 1000)
    popup.close()
    popup.open_at(QPoint(200, 200))  # the next lookup
    assert extended_style(popup) & no_activate


def test_off_windows_no_window_style_is_set(popup, monkeypatch):
    """Offscreen, a window's id is not a Windows window: setting a style there could reach another program's."""
    styled = []
    monkeypatch.setattr(lookup_popup.QGuiApplication, "platformName", staticmethod(lambda: "offscreen"))
    monkeypatch.setattr(lookup_popup.foreground, "keep_out_of_front", lambda window, on: styled.append(on))
    popup.open_at(QPoint(200, 200))
    popup.take_keyboard()
    assert styled == []


@pytest.mark.parametrize("history_on, cloud_sync_on, said, unsaid", [
    (True, True, ["removed from clipboard history", "other devices"], []),
    (False, False, ["on the clipboard for a moment"], ["clipboard history", "other devices"]),
])
def test_the_offer_says_only_what_windows_settings_make_true(popup, history_on, cloud_sync_on, said, unsaid):
    popup.show_state(LookupState(4, ASK_COPY, history_on=history_on, cloud_sync_on=cloud_sync_on))
    words = popup.message.text()
    assert all(part in words for part in said) and not any(part in words for part in unsaid)


@pytest.mark.parametrize("label, choice", [("Read it by copying", COPY_YES),
                                           ("Always read it by copying", COPY_ALWAYS)])
def test_yes_sends_its_answer_and_the_popup_stays_open_while_the_program_copies(popup, qapp, label, choice):
    """The program never lost the keyboard, so there is none to give back."""
    popup.open_at(QPoint(200, 200))
    popup.show_state(LookupState(4, ASK_COPY, history_on=True))
    click(popup, label)
    qapp.processEvents()
    assert popup.choices == [(4, choice)] and popup.given_back == [] and popup.isVisible()


def test_a_withdrawn_offer_closes_and_cancels_its_lookup_and_leaves_the_keyboard_where_it_went(popup, qapp):
    popup.open_at(QPoint(200, 200))
    popup.show_state(LookupState(4, ASK_COPY, history_on=True))
    qapp.processEvents()
    assert popup.covers(popup.geometry().center()) and not popup.covers(popup.geometry().bottomRight() + QPoint(9, 9))

    popup.withdraw()
    assert popup.choices == [(4, CANCEL)] and not popup.isVisible() and popup.given_back == []
    assert not popup.covers(popup.geometry().center())


def test_don_t_copy_sends_its_answer(popup):
    popup.show_state(LookupState(4, ASK_COPY, history_on=True))
    click(popup, "Don't copy")
    assert popup.choices == [(4, COPY_NO)]


def test_while_copying_the_translation_waits_and_nothing_is_asked(popup):
    popup.show_state(LookupState(4, COPYING))
    assert popup.translation.text() == "..." and buttons_shown(popup) == []


def test_a_copy_that_pushed_out_an_entry_says_so_until_told_not_to(popup):
    popup.show_state(LookupState(4, TRANSLATED, "copied", "复制的", copy=CopyNotes(DELETED, pushed_out=True)))
    assert "oldest unpinned clipboard history entry was pushed out" in popup.notes.text()
    assert buttons_shown(popup) == ["Copy", "Don't tell me again"]

    click(popup, "Don't tell me again")
    assert popup.quiet == [True]
    assert buttons_shown(popup) == ["Copy"] and popup.notes.isHidden()


@pytest.mark.parametrize("notes, said", [
    (CopyNotes(NOT_FOUND), []),  # Windows kept no copy: the put-back came first (Josh's Telegram try, 2026-12-19)
    (CopyNotes(REFUSED), ["stayed in clipboard history"]),
    (CopyNotes(FAILED, put_back=False), ["stayed in clipboard history", "could not be put back"]),
    (CopyNotes(DELETED), []),
    (CopyNotes(HISTORY_OFF), []),
])
def test_what_a_copy_left_behind_is_said_after_the_lookup_s_own_message(popup, notes, said):
    popup.show_state(LookupState(4, UNREADABLE, copy=notes))
    assert "Could not read the selected text" in popup.message.text()
    assert all(part in popup.notes.text() for part in said) and popup.notes.isHidden() == (not said)


def test_a_copy_s_notes_read_as_a_warning_a_section_apart_from_the_translation(popup, qapp):
    """Josh, 2026-12-19: a note read as part of the translation, then as the selected text. A different set looks
    different (G2) without a fourth hue (C3): the warnings' own bold lead, in a box of the controls' surface, and
    more space around it than inside the rest (H2)."""
    popup.open_at(QPoint(200, 200))
    popup.show_state(LookupState(4, TRANSLATED, "copied", "复制的", copy=CopyNotes(FAILED)))
    qapp.processEvents()

    assert "<b>Warning:</b>" in popup.notes.text()
    assert "stayed in clipboard history" not in popup.translation.text() + popup.message.text()
    box = popup.notes.parentWidget()
    top = box.mapTo(popup, QPoint(0, 0)).y()
    assert top - (popup.translation.y() + popup.translation.height()) >= theme.layout()["space_settings_section"]
    picture = popup.grab().toImage()

    def color_at(point: QPoint) -> str:  # the picture is in device pixels: Windows' display scaling
        ratio = picture.devicePixelRatio()
        return picture.pixelColor(round(point.x() * ratio), round(point.y() * ratio)).name()

    inside = box.mapTo(popup, QPoint(box.width() // 2, 1))  # the box's top inset, above its text
    ground = QPoint(popup.width() // 2, theme.layout()["space_settings_padding"] // 2)  # the popup's own ground
    assert color_at(inside) == theme.settings_colors()["surface_control"].lower()
    assert color_at(ground) == theme.settings_colors()["surface_settings"].lower()
