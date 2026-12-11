"""T5: no raw color, length, size, weight, radius, opacity or duration in the composed layer.

The composed layer is every window and paint file under ui/ (Python and Qt
stylesheets); only the token module and the theme files hold values. The
pattern is the one visual-presentation.md T5 gives. The pass is an empty
list; a structural constant T1 allows would be named here, with its reason.
"""

import re
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "src" / "realtime_subtitles" / "ui"
RAW_VALUE = re.compile(r'#[0-9a-fA-F]{3,8}\b|\b(rgba?|hsla?)\(|\b[0-9]+(\.[0-9]+)?(px|pt|em)\b|QColor\([0-9"#]|set(Point|Pixel)Size\([0-9]')
ALLOWED: dict[str, str] = {}  # "file:line" -> the reason a hit stands (T1 structural constants); none so far


def composed_layer() -> list[Path]:
    files = [*UI.rglob("*.py"), *UI.rglob("*.qss")]
    return sorted(path for path in files if path.name != "tokens.py" and "themes" not in path.relative_to(UI).parts)


def test_the_composed_layer_holds_no_raw_values():
    hits = [
        f"{path.relative_to(UI)}:{number}: {line.strip()}"
        for path in composed_layer()
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if RAW_VALUE.search(line) and f"{path.relative_to(UI)}:{number}" not in ALLOWED
    ]
    print(f"T5 raw-value scan: {len(hits)} hits in {len(composed_layer())} files")
    assert hits == []


def test_the_scan_finds_a_planted_raw_value():
    planted = ['label.setStyleSheet("color: #E4BC8C")', "margin: 12px;", "QColor(255, 0, 0)", "font.setPointSize(22)"]
    assert all(RAW_VALUE.search(line) for line in planted)
