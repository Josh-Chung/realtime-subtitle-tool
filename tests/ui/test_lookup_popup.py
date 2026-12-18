"""F4: the lookup popup (#7): what each state shows, the choices it sends, where it opens."""

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from realtime_subtitles.app.lookups import (CANCEL, HIDE, NO_TRANSLATOR, NOT_TRANSLATED, NOTHING_SELECTED, PAUSED,
                                            PRIVATE, READING, SEND, TOO_LONG, TRANSLATE_ANYWAY, TRANSLATED,
                                            TRANSLATING, UNREADABLE, LookupState)
from realtime_subtitles.lookup.privacy import find_private
from realtime_subtitles.ui import lookup_popup
from realtime_subtitles.ui.lookup_popup import LookupPopup, popup_place
from realtime_subtitles.ui.settings_parts import measure

CARD = "4111 1111 1111 1111"


@pytest.fixture
def popup(qapp):
    copied, given_back, chosen, switch = [], [], [], []
    made = LookupPopup(copy=copied.append, give_back=lambda: given_back.append(True))
    made.chosen.connect(lambda number, choice: chosen.append((number, choice)))
    made.switch_asked.connect(lambda: switch.append(True))
    made.copied, made.given_back, made.choices, made.switch = copied, given_back, chosen, switch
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
