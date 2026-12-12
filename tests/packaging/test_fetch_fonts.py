"""The bundled typeface: pinned, fetched by a build step, never committed (M5 decision)."""

import hashlib
import io
import re

import fetch_fonts
from fetch_fonts import PinnedFile


def pin(name="Font.otf", content=b"glyphs"):
    return PinnedFile(name, f"https://example.test/{name}", len(content), hashlib.sha256(content).hexdigest())


class FakeDownload:
    """Answers each download with the given bytes, from the start."""

    def __init__(self, content=b"glyphs", error=None):
        self.content, self.error, self.urls = content, error, []

    def __call__(self, url, offset):
        self.urls.append(url)
        if self.error:
            raise self.error
        return io.BytesIO(self.content), 0


def test_the_pins_name_both_weights_and_the_license_at_one_commit():
    files = fetch_fonts.load_pins()
    assert [file.name for file in files] == ["NotoSansSC-Regular.otf", "NotoSansSC-Bold.otf", "LICENSE-NotoSansSC.txt"]
    for file in files:
        assert re.fullmatch(r"https://raw\.githubusercontent\.com/notofonts/noto-cjk/[0-9a-f]{40}/Sans/.+", file.url)
        assert file.size > 0 and re.fullmatch(r"[0-9a-f]{64}", file.sha256)


def test_a_download_that_matches_its_pin_lands_in_place(tmp_path):
    left = fetch_fonts.fetch([pin()], tmp_path, FakeDownload())
    assert left == [] and (tmp_path / "Font.otf").read_bytes() == b"glyphs"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["Font.otf"]  # no partial file left
    assert fetch_fonts.problems([pin()], tmp_path) == []


def test_a_download_with_the_wrong_checksum_is_refused_and_leaves_nothing(tmp_path):
    left = fetch_fonts.fetch([pin()], tmp_path, FakeDownload(content=b"glyphz"))  # same size, other bytes
    assert len(left) == 1 and "SHA-256" in left[0]
    assert list(tmp_path.iterdir()) == []


def test_a_download_of_the_wrong_size_is_refused(tmp_path):
    left = fetch_fonts.fetch([pin()], tmp_path, FakeDownload(content=b"glyphs!"))
    assert len(left) == 1 and "bytes" in left[0] and list(tmp_path.iterdir()) == []


def test_a_failed_download_is_reported_and_leaves_nothing(tmp_path):
    left = fetch_fonts.fetch([pin()], tmp_path, FakeDownload(error=OSError("connection reset")))
    assert len(left) == 1 and "connection reset" in left[0] and list(tmp_path.iterdir()) == []


def test_a_file_already_in_place_is_not_downloaded_again(tmp_path):
    (tmp_path / "Font.otf").write_bytes(b"glyphs")
    download = FakeDownload()
    assert fetch_fonts.fetch([pin()], tmp_path, download) == [] and download.urls == []


def test_a_wrong_file_in_place_is_replaced(tmp_path):
    (tmp_path / "Font.otf").write_bytes(b"broken")
    assert fetch_fonts.problems([pin()], tmp_path) == ["Font.otf: SHA-256 does not match its pin"]
    assert fetch_fonts.fetch([pin()], tmp_path, FakeDownload()) == []
    assert (tmp_path / "Font.otf").read_bytes() == b"glyphs"


def test_a_missing_file_is_a_problem(tmp_path):
    assert fetch_fonts.problems([pin()], tmp_path) == ["Font.otf: missing"]
