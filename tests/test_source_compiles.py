"""A code scan: every source file compiles with no warning, so the next Python release breaks none of them.

An invalid escape such as "\\R" in a string -- a Windows path written in a
docstring -- is a SyntaxWarning today and is to become an error.
"""

import warnings
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[1] / "src" / "realtime_subtitles"


@pytest.mark.parametrize("path", sorted(SOURCE.rglob("*.py")), ids=lambda path: path.relative_to(SOURCE).as_posix())
def test_the_source_file_compiles_without_a_warning(path):
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # a warning fails the test, naming the file and line
        compile(path.read_text(encoding="utf-8"), str(path), "exec")
