"""Files pinned by size and SHA-256 (RE5, PK3): checked, fetched, resumed, never kept wrong."""

import hashlib
import io

import pytest

from realtime_subtitles.infra import pinned
from realtime_subtitles.infra.pinned import PinnedFile

BODY = b"0123456789" * 30  # 300 bytes: three reads of 100


def pin(name="model.onnx", content=BODY):
    return PinnedFile(name, f"https://example.test/{name}", len(content), hashlib.sha256(content).hexdigest())


class FakeServer:
    """Answers each request with the pinned bytes, from the asked offset when it honours ranges."""

    def __init__(self, content=BODY, ranges=True, fail_after=None, error=None):
        self.content, self.ranges, self.fail_after, self.error = content, ranges, fail_after, error
        self.requests = []

    def __call__(self, url, offset):
        self.requests.append((url, offset))
        if self.error:
            raise self.error
        start = offset if self.ranges else 0
        body = self.content[start:]
        if self.fail_after is not None:
            return Breaking(body, self.fail_after), start
        return io.BytesIO(body), start


class Breaking(io.BytesIO):
    """A connection that drops after some bytes."""

    def __init__(self, body, after):
        super().__init__(body)
        self.after = after

    def read(self, size=-1):
        if self.tell() >= self.after:
            raise ConnectionResetError("connection reset")
        return super().read(min(size, self.after - self.tell()))


def test_a_download_that_matches_its_pin_lands_in_place_and_leaves_no_part(tmp_path):
    assert pinned.fetch([pin()], tmp_path, FakeServer(), chunk=100) == []
    assert (tmp_path / "model.onnx").read_bytes() == BODY
    assert [path.name for path in tmp_path.iterdir()] == ["model.onnx"]


def test_progress_counts_every_byte_up_to_the_total(tmp_path):
    seen = []
    pinned.fetch([pin("a"), pin("b")], tmp_path, FakeServer(), chunk=100,
                 progress=lambda done, total: seen.append((done, total)))
    assert seen[0] == (0, 600) and seen[-1] == (600, 600) and len(seen) == 7
    assert [done for done, _ in seen] == sorted(done for done, _ in seen)


def test_a_file_with_the_wrong_checksum_is_refused_and_deleted_even_when_resuming(tmp_path):
    other = BODY[:-1] + b"!"  # same size, other bytes
    left = pinned.fetch([pin()], tmp_path, FakeServer(content=other), resume=True, chunk=100)
    assert left == ["model.onnx: SHA-256 does not match its pin"] and list(tmp_path.iterdir()) == []


def test_a_cut_off_download_keeps_its_part_when_resuming_and_the_next_try_continues_from_there(tmp_path):
    left = pinned.fetch([pin()], tmp_path, FakeServer(fail_after=200), resume=True, chunk=100)
    assert len(left) == 1 and "connection reset" in left[0]
    assert (tmp_path / f"model.onnx{pinned.PART}").stat().st_size == 200
    server, seen = FakeServer(), []
    assert pinned.fetch([pin()], tmp_path, server, resume=True, chunk=100,
                        progress=lambda done, total: seen.append(done)) == []
    assert server.requests == [("https://example.test/model.onnx", 200)] and seen[0] == 200
    assert (tmp_path / "model.onnx").read_bytes() == BODY


def test_a_server_that_ignores_the_range_starts_the_file_again(tmp_path):
    (tmp_path / f"model.onnx{pinned.PART}").write_bytes(BODY[:200])
    seen = []
    assert pinned.fetch([pin()], tmp_path, FakeServer(ranges=False), resume=True, chunk=100,
                        progress=lambda done, total: seen.append(done)) == []
    assert (tmp_path / "model.onnx").read_bytes() == BODY and seen[-1] == 300


def test_a_complete_part_is_checked_and_moved_without_downloading(tmp_path):
    (tmp_path / f"model.onnx{pinned.PART}").write_bytes(BODY)
    server = FakeServer()
    assert pinned.fetch([pin()], tmp_path, server, resume=True) == [] and server.requests == []


def test_without_resume_a_failed_download_leaves_nothing(tmp_path):
    left = pinned.fetch([pin()], tmp_path, FakeServer(fail_after=200), chunk=100)
    assert len(left) == 1 and list(tmp_path.iterdir()) == []


def test_cancelling_stops_between_reads_and_keeps_the_part_for_later(tmp_path):
    reads = []
    with pytest.raises(pinned.Cancelled):
        pinned.fetch([pin()], tmp_path, FakeServer(), resume=True, chunk=100,
                     progress=lambda done, total: reads.append(done), cancelled=lambda: len(reads) > 1)
    assert (tmp_path / f"model.onnx{pinned.PART}").stat().st_size == 100
    assert not (tmp_path / "model.onnx").exists()


def test_a_file_already_right_is_neither_downloaded_nor_counted(tmp_path):
    (tmp_path / "a").write_bytes(BODY)
    server, seen = FakeServer(content=BODY[:100]), []
    assert pinned.fetch([pin("a"), pin("b", BODY[:100])], tmp_path, server,
                        progress=lambda done, total: seen.append(total)) == []
    assert [url for url, _ in server.requests] == ["https://example.test/b"] and set(seen) == {100}


def test_failing_names_every_file_that_does_not_match_its_pin(tmp_path):
    (tmp_path / "a").write_bytes(BODY)
    (tmp_path / "b").write_bytes(BODY[:-1] + b"!")
    files = [pin("a"), pin("b"), pin("c")]
    assert [file.name for file in pinned.failing(files, tmp_path)] == ["b", "c"]
    assert pinned.problems(files, tmp_path) == ["b: SHA-256 does not match its pin", "c: missing"]


class Answer:
    status = 200


def capture_urlopen(monkeypatch):
    seen = {}

    def urlopen(request, timeout, context=None):
        seen.update(url=request.full_url, context=context)
        return Answer()

    monkeypatch.setattr(pinned.urllib.request, "urlopen", urlopen)
    return seen


def test_downloads_check_certificates_the_way_windows_does(monkeypatch):
    # Python's own check reads only the root certificates already on the PC, and
    # a fresh Windows fetches a missing root only for its own check: the clean
    # Sandbox failed the model download until it went through Windows (M6 gate).
    import truststore

    seen = capture_urlopen(monkeypatch)
    pinned.open_url("https://example.test/model.onnx")
    assert isinstance(seen["context"], truststore.SSLContext)


def test_without_truststore_the_build_steps_still_download(monkeypatch):
    monkeypatch.setitem(__import__("sys").modules, "truststore", None)  # the import now fails, as on a fresh clone
    seen = capture_urlopen(monkeypatch)
    assert pinned.open_url("https://example.test/font.otf")[1] == 0
    assert seen["context"] is None  # Python's own check
