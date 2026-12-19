"""F2: the privacy check finds what looks private before a lookup is sent, and hides it on request."""

import pytest

from realtime_subtitles.lookup import privacy
from realtime_subtitles.lookup.privacy import CARD, ID, KEY, PASSWORD

# Made-up keys in the shapes the providers use; none is real.
KEYS = [
    "sk-ant-api03-" + "Ab3dE6gH9jK2mN5pQ8sT1vW4yZ7bC0eF3hJ6kM9nP2rS5uV8xA1dG4",
    "sk-proj-" + "q7W2e9R4t1Y6u3I8o5P0a2S7d4F9g6H1j3K8l5Z0x7C2v",
    "xai-" + "Zx8Cv6Bn4Mq2Wr0Ty9Ui7Op5As3Df1Gh8Jk6Lz4Xc2Vb0Nm9Qw7Er5",
    "0123456789abcdef0123456789abcdef",  # 32 hex characters, as an Azure key is
]


def kinds(text: str) -> list[tuple[str, str]]:
    return [(part.kind, text[part.start:part.end]) for part in privacy.find_private(text)]


@pytest.mark.parametrize("key", KEYS)
def test_a_key_or_token_is_found(key):
    assert kinds(f"My key is {key} for the app") == [(KEY, key)]


@pytest.mark.parametrize("card", ["4111 1111 1111 1111", "4111-1111-1111-1111", "4111111111111111"])
def test_a_card_number_that_passes_its_checksum_is_found(card):
    assert kinds(f"卡号 {card}，有效期 12/29") == [(CARD, card)]


def test_digits_that_fail_the_card_checksum_are_not_a_card():
    assert kinds("Order 4111 1111 1111 1112 shipped") == []


def test_a_phone_number_with_its_country_code_is_not_a_card_even_when_its_digits_pass_the_checksum():
    assert kinds("Call me on +86 13800008007 tomorrow") == []


def test_a_resident_id_with_a_real_date_and_its_check_digit_is_found():
    assert kinds("身份证号 11010519491231002X 请保管") == [(ID, "11010519491231002X")]
    assert kinds("id: 11010519491231002x") == [(ID, "11010519491231002x")]


def test_an_id_with_a_wrong_check_digit_or_an_impossible_date_is_not_one():
    assert kinds("编号 110105194912310021") == []
    assert kinds("编号 110105194913310021") == []  # month 13, though its check digit is right


def test_a_password_like_word_is_found():
    assert kinds("The wifi password is Tr0ub4dor&3 now") == [(PASSWORD, "Tr0ub4dor&3")]


@pytest.mark.parametrize("text", [
    "Read https://example.com/Path1?q=Abc123!x&key=Zz9 before Friday",
    "Write to John.Doe1@example.com or call 138 0013 8000",
    "The iPhone15 and Wi-Fi6E arrive on 2026-12-19 at 10:30",
    "user_Name2 = getValue(x1) + MAX_SIZE_3",
    r"Saved to C:\Users\Josh\Docs\Report2026.docx",
    "correct horse battery staple",
    "今天天气很好，我们下午三点在 Starbucks 见。",
    "pneumonoultramicroscopicsilicovolcanoconiosis is a long word",
])
def test_ordinary_text_links_email_phones_paths_and_code_are_left_alone(text):
    assert kinds(text) == []


def test_several_parts_come_in_reading_order():
    text = f"Key {KEYS[3]}, card 4111111111111111, ID 11010519491231002X."
    assert [kind for kind, _ in kinds(text)] == [KEY, CARD, ID]


def test_hiding_replaces_each_private_part_with_a_numbered_marker():
    text = f"Card 4111 1111 1111 1111 and key {KEYS[0]}."

    hidden, originals = privacy.hide(text, privacy.find_private(text))

    assert hidden == f"Card {privacy.marker(1)} and key {privacy.marker(2)}."
    assert originals == ["4111 1111 1111 1111", KEYS[0]]
    assert "4111" not in hidden and "sk-ant" not in hidden


def test_the_translation_gets_each_hidden_part_back():
    originals = ["4111 1111 1111 1111", KEYS[0]]
    translation = f"卡 {privacy.marker(1)} 和密钥 {privacy.marker(2)}。"

    assert privacy.put_back(translation, originals) == (f"卡 4111 1111 1111 1111 和密钥 {KEYS[0]}。", [])


def test_a_marker_the_translator_spaced_out_still_comes_back():
    spaced = privacy.marker(1)[0] + " 1 " + privacy.marker(1)[-1]
    assert privacy.put_back(f"卡 {spaced}", ["4111111111111111"]) == ("卡 4111111111111111", [])


def test_a_part_whose_marker_the_translation_lost_is_reported_so_it_can_be_shown_after_it():
    originals = ["4111111111111111", KEYS[3]]

    assert privacy.put_back(f"卡 {privacy.marker(1)}", originals) == ("卡 4111111111111111", [KEYS[3]])
