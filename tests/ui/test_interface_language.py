"""Every window in each Chinese script: no English word left but names, and the term list's words (issue #5).

Each window is built with a Chinese catalog loaded, in each state that changes its words, and every text it
shows is read -- labels, buttons, menu items, list items, tooltips, titles. Only the names the URD keeps
(requirement 7) may stay English. Device names, model IDs and keys are names too; a window that lists them
names those widgets, and they are left out of the scan.
"""

import re
import tomllib

import pytest
from PySide6.QtWidgets import QAbstractButton, QComboBox, QGroupBox, QLabel, QLineEdit, QMenu, QTabWidget, QWidget

from realtime_subtitles.infra import wording
from realtime_subtitles.infra.wording import SIMPLIFIED, TRADITIONAL, catalog_folder
from realtime_subtitles.ui.tray import APP_NAME, Tray

SCRIPTS = (SIMPLIFIED, TRADITIONAL)
# Names the URD keeps in English (requirement 7), longest first so a name inside another is read whole.
NAMES = sorted([APP_NAME, "Microsoft Translator", "Microsoft", "Windows", "Claude", "Anthropic", "OpenAI", "GPT",
                "Grok", "xAI", "DeepSeek", "MP3", "SRT", "TXT", "Ctrl", "Alt", "Shift"], key=len, reverse=True)
WORD = re.compile(r"[A-Za-z][A-Za-z'-]*")


def english_left(texts) -> list[str]:
    """Each text still showing an English word that is not a name."""
    left = []
    for text in texts:
        plain = re.sub(r"<[^>]+>|&[a-z]+;", " ", text).replace("&", "")  # rich text's tags, menus' mnemonics
        for name in NAMES:
            plain = plain.replace(name, " ")
        if WORD.search(plain):
            left.append(text)
    return left


def shown_texts(root: QWidget, names_shown=()) -> list[str]:
    """Every text a window shows, from itself and every widget in it, except the widgets that show names."""
    texts = []
    for widget in [root, *root.findChildren(QWidget)]:
        if widget in names_shown:
            continue
        texts += [widget.windowTitle(), widget.toolTip()]
        if isinstance(widget, (QLabel, QAbstractButton)):
            texts.append(widget.text())
        if isinstance(widget, QLineEdit):
            texts.append(widget.placeholderText())
        if isinstance(widget, QComboBox):
            texts += [widget.itemText(i) for i in range(widget.count())]
        if isinstance(widget, QGroupBox):
            texts.append(widget.title())
        if isinstance(widget, QTabWidget):
            texts += [widget.tabText(i) for i in range(widget.count())]
        if isinstance(widget, QMenu):
            texts += [action.text() for action in widget.actions()]
    return [text for text in texts if text]


@pytest.fixture(params=SCRIPTS)
def chinese(request):
    """The real catalogs of one script, loaded for the test (the shared guard puts English back after it)."""
    wording.use(request.param)
    return request.param


def test_the_scan_finds_english_and_lets_names_through():
    assert english_left(["开始会话", "保存音频 (MP3)", f"{APP_NAME} 设置", "Microsoft Translator 免费翻译"]) == []
    assert english_left(["Start session", "设置 (Settings)", "<b>Quit</b>", "&Open"]) == [
        "Start session", "设置 (Settings)", "<b>Quit</b>", "&Open"]


def test_the_tray_menu_shows_no_english(qapp, chinese):
    tray = Tray()
    try:
        tray.set_paused(True)  # the switch item shows only while free translation is paused
        stopped = shown_texts(tray.menu)
        tray.set_state(True, {}, False, False, False, False)
        assert english_left(stopped + shown_texts(tray.menu) + [tray.icon.toolTip()]) == []
    finally:
        tray.icon.hide()
        tray.deleteLater()


# --- the term list ---------------------------------------------------------------------------------------------

def terms() -> dict[str, dict[str, str]]:
    return tomllib.loads((catalog_folder() / "terms.toml").read_text(encoding="utf-8"))


def terms_in(english: str) -> list[str]:
    """The key terms an English string uses, longest first, each span read once (so "audio file" is not also
    "file"); a plural counts. A term written with a capital ("REC", "Saving") is a mark and matched as written."""
    found, rest = [], english
    for term in sorted(terms(), key=len, reverse=True):
        flags = 0 if term != term.lower() and " " not in term else re.IGNORECASE
        pattern = re.compile(rf"(?<![A-Za-z]){re.escape(term)}s?(?![A-Za-z])", flags)
        if pattern.search(rest):
            found.append(term)
            rest = pattern.sub(" ", rest)
    return found


def catalog_lines(script: str) -> dict[str, str]:
    lines = {}
    for path in sorted((catalog_folder() / script).glob("*.toml")):
        lines.update(tomllib.loads(path.read_text(encoding="utf-8")))
    return lines


def test_the_term_finder_reads_the_longest_term_and_plurals():
    assert terms_in("Open save folder") == ["save folder"]
    assert terms_in("Saved audio files") == ["audio file"]
    assert terms_in("Two sources") == ["source"]
    assert terms_in("Saving") == ["Saving"] and "Saving" not in terms_in("Transcript saving is on")


@pytest.mark.parametrize("script", SCRIPTS)
def test_every_line_words_its_key_terms_as_the_term_list_does(script):
    listed = terms()
    wrong = {english: [term for term in terms_in(english) if listed[term][script] not in own]
             for english, own in catalog_lines(script).items()}
    assert {english: missed for english, missed in wrong.items() if missed} == {}
