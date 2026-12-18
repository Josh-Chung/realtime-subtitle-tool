"""Code scan: every English string the interface looks up has its line in both Chinese catalogs (issue #5).

The scan finds each t("...") call in the source. Its English must be written out in the call -- never a variable
or an f-string, which no scan or translator can see -- and each script's catalogs must hold one line for it, not
empty, with the same blanks, format included. A line no code uses any more is flagged too: its English changed or
was removed, so its translation would never show.
"""

import ast
import string
import tomllib
from collections import Counter
from pathlib import Path

import pytest

from realtime_subtitles.infra.wording import SIMPLIFIED, TRADITIONAL, catalog_folder, catalog_key

SRC = Path(__file__).resolve().parents[1] / "src" / "realtime_subtitles"
SCRIPTS = (SIMPLIFIED, TRADITIONAL)


def looked_up() -> tuple[dict[str, list[str]], list[str]]:
    """Each catalog key looked up -- the English passed to t(), after its context -- with where it is; and every
    call whose English or context is not written out."""
    found, unreadable = {}, []
    for path in sorted(SRC.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "t":
                where = f"{path.relative_to(SRC)}:{node.lineno}"
                first = node.args[0] if node.args else None
                context = next((word.value for word in node.keywords if word.arg == "context"), ast.Constant(""))
                if all(isinstance(part, ast.Constant) and isinstance(part.value, str) for part in (first, context)):
                    found.setdefault(catalog_key(first.value, context.value), []).append(where)
                else:
                    unreadable.append(where)
    return found, unreadable


def area_files(script: str) -> dict[str, dict]:
    return {path.name: tomllib.loads(path.read_text(encoding="utf-8"))
            for path in sorted((catalog_folder() / script).glob("*.toml"))}


def catalog(script: str) -> dict:
    lines = {}
    for area in area_files(script).values():
        lines.update(area)
    return lines


def blanks(text: str) -> list[tuple]:
    """Each {blank} with its format, as Python's formatting reads them."""
    return sorted((name, spec, conversion) for _, name, spec, conversion in string.Formatter().parse(text)
                  if name is not None)


def test_every_lookup_writes_its_english_out():
    _, unreadable = looked_up()
    assert unreadable == []


@pytest.mark.parametrize("script", SCRIPTS)
def test_every_english_string_looked_up_has_a_line_in_each_script(script):
    found, _ = looked_up()
    lines = catalog(script)
    missing = {english: where for english, where in found.items() if not lines.get(english)}
    assert missing == {}


@pytest.mark.parametrize("script", SCRIPTS)
def test_no_line_is_left_that_no_code_looks_up(script):
    found, _ = looked_up()
    assert sorted(set(catalog(script)) - set(found)) == []


@pytest.mark.parametrize("script", SCRIPTS)
def test_each_line_keeps_the_english_blanks_with_their_formats(script):
    wrong = {key: own for key, own in catalog(script).items()  # a key's context ("mark|") is not text
             if isinstance(own, str) and blanks(own) != blanks(key.rpartition("|")[2])}
    assert wrong == {}


@pytest.mark.parametrize("script", SCRIPTS)
def test_each_line_is_text_and_each_english_is_in_one_area_only(script):
    areas = area_files(script)
    assert [(name, english) for name, lines in areas.items() for english, own in lines.items()
            if not isinstance(own, str)] == []
    counts = Counter(english for lines in areas.values() for english in lines)
    assert [english for english, count in counts.items() if count > 1] == []
