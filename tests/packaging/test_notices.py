"""The third-party notices shipped with the app (packaging-and-release.md PK4, M6).

The real-data checks read the lock file, the license record, the installed
packages and the pinned texts in packaging/licenses/, which a fresh clone gets
by running packaging/notices.py.
"""

import re
import tomllib

import fetch_fonts
import notices
import pytest

LOCK = "anthropic==1.0.0 \\\n    --hash=sha256:00\npyside6-essentials==6.12.1\n"
RECORD = """## Shipped with the app

| Package | Version | License | Why |
|---|---|---|---|
| anthropic | 1.0.0 | MIT | Translation |
| PySide6-Essentials | 6.12.1 | LGPL-3.0-only OR GPL-3.0-only (used under LGPL-3.0) (PyPI, re-read 2026-12-10) | Window |

## Next section
"""


def texts_of(name, version):
    return [("LICENSE", f"{name} license text")]


@pytest.fixture(scope="module")
def shipped():
    left = fetch_fonts.problems(notices.load_pins(), notices.FOLDER)
    assert left == [], "license texts missing: run packaging/notices.py first"
    return notices.notices_text()


def entry_headings(text):
    return set(re.findall(r"^={78}\n(.+)\nLicense: ", text, re.MULTILINE))


def test_every_package_in_the_lock_file_is_in_the_notices_with_its_license_text(shipped):
    headings = entry_headings(shipped)
    for name, version in notices.locked(notices.LOCK.read_text(encoding="utf-8")):
        assert f"{name} {version}" in headings, name
    for entry in notices.package_entries(notices.LOCK.read_text(encoding="utf-8"),
                                         notices.RECORD.read_text(encoding="utf-8"), notices.FOLDER):
        assert entry.texts and all(body.strip() for _, body in entry.texts), entry.name


def test_every_model_the_app_may_download_is_in_the_notices(shipped):
    models = tomllib.loads(notices.MODELS.read_text(encoding="utf-8"))["models"]
    headings = entry_headings(shipped)
    for model in models.values():
        assert model["name"] in headings, model["name"]
        assert f"License: {model['license']}\nSource: {model['source']} ({model['revision']})" in shipped, model["name"]


def test_the_test_slice_test_my_pc_downloads_is_in_the_notices_with_its_license(shipped):
    test_slice = tomllib.loads(notices.TEST_SLICE.read_text(encoding="utf-8"))
    assert test_slice["name"] in entry_headings(shipped)
    assert f"License: {test_slice['license']}\nSource: {test_slice['source']}\nWhere: downloaded by Test my PC" in shipped


def test_every_pinned_license_text_ends_up_in_the_notices(shipped):
    for pin in notices.load_pins():
        if not pin.name.startswith("qt-attribution-"):  # those are read, not quoted
            body = (notices.FOLDER / pin.name).read_text(encoding="utf-8", errors="replace").strip()
            assert body in shipped, pin.name


def test_every_third_party_part_qt_lists_for_the_shipped_modules_is_in_the_notices(shipped):
    parts = notices.qt_entries(notices.PINS, notices.FOLDER)
    assert len(parts) == 47
    for part in parts:
        assert f"{part.name} {part.version}".rstrip() in entry_headings(shipped), part.name


def test_the_notices_start_with_their_contents_and_end_with_a_newline(shipped):
    assert shipped.startswith("Realtime Subtitles -- third-party notices\n")
    assert all(f"\n{title}\n" in shipped for title in ("1. Python packages (the lock file, requirements.txt)",
                                                        "4. Models the app downloads (not bundled)"))
    assert shipped.endswith("\n") and not shipped.endswith("\n\n")


def test_a_locked_package_missing_from_the_record_stops_the_notices(tmp_path):
    record = RECORD.replace("| anthropic | 1.0.0 | MIT | Translation |\n", "")
    with pytest.raises(notices.NoticesProblem, match="anthropic: not in"):
        notices.package_entries(LOCK, record, tmp_path, texts_of)


def test_a_record_at_another_version_than_the_lock_stops_the_notices(tmp_path):
    with pytest.raises(notices.NoticesProblem, match="anthropic: the record says 0.9.0"):
        notices.package_entries(LOCK, RECORD.replace("| 1.0.0 |", "| 0.9.0 |"), tmp_path, texts_of)


def test_a_package_that_carries_no_license_text_stops_the_notices(tmp_path):
    with pytest.raises(notices.NoticesProblem, match="anthropic: its installed copy carries no license text"):
        notices.package_entries(LOCK.split("pyside6")[0], RECORD, tmp_path, lambda name, version: [])


def test_every_gap_is_named_at_once(tmp_path):
    with pytest.raises(notices.NoticesProblem) as problem:
        notices.package_entries(LOCK, RECORD.split("| anthropic")[0], tmp_path, texts_of)
    assert "anthropic" in str(problem.value) and "pyside6-essentials" in str(problem.value)


def test_qt_for_python_ships_the_lgpl_and_gpl_texts_not_the_commercial_license_its_wheel_carries(tmp_path):
    (tmp_path / "lgpl-3.0.txt").write_text("LGPL text", encoding="utf-8")
    (tmp_path / "gpl-3.0.txt").write_text("GPL text", encoding="utf-8")
    entries = notices.package_entries(LOCK, RECORD, tmp_path, texts_of)
    pyside = next(entry for entry in entries if entry.name == "pyside6-essentials")
    assert pyside.texts == [("lgpl-3.0.txt", "LGPL text"), ("gpl-3.0.txt", "GPL text")]
    assert pyside.license == "LGPL-3.0-only OR GPL-3.0-only (used under LGPL-3.0)"  # the record's research note left out


def test_an_installed_package_at_another_version_than_the_lock_is_refused():
    with pytest.raises(notices.NoticesProblem, match="pytest: .* is installed, the lock file pins 0.0.1"):
        notices.installed_texts("pytest", "0.0.1")


def test_lameenc_ships_the_gpl_text_its_lgpl_text_builds_on(tmp_path):
    (tmp_path / "gpl-3.0.txt").write_text("GPL text", encoding="utf-8")
    lock = "lameenc==1.9.0\n"
    record = RECORD.replace("| anthropic | 1.0.0 | MIT |", "| lameenc | 1.9.0 | LGPL-3.0-or-later |")
    (lameenc,) = notices.package_entries(lock, record, tmp_path, lambda name, version: [("LICENSE", "LGPL text")])
    assert lameenc.texts == [("LICENSE", "LGPL text"), ("gpl-3.0.txt", "GPL text")]
