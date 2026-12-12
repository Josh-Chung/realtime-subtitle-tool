"""The first-run download of the speech model (PK3, RE5): its size first, every file checked."""

import hashlib
import io
from dataclasses import replace

from realtime_subtitles.app import model_download
from realtime_subtitles.infra import pinned
from realtime_subtitles.recognition import models

CONTENT = {"encoder": b"e" * 600, "decoder": b"d" * 200, "joiner": b"j" * 150, "tokens": b"t" * 50}  # 1,000 bytes


def tiny_spec():
    """The default model's entry with small files, pinned like the real ones."""
    files = tuple(models.ModelFile(role, f"remote/{role}.bin", f"{role}.bin", len(data), hashlib.sha256(data).hexdigest())
                  for role, data in CONTENT.items())
    return replace(models.load_model_spec(), files=files)


class FakeServer:
    def __init__(self, broken=()):
        self.broken, self.requests = broken, []

    def __call__(self, url, offset):
        self.requests.append((url.rsplit("/", 1)[-1], offset))
        role = url.rsplit("/", 1)[-1].removesuffix(".bin")
        data = CONTENT[role] if role not in self.broken else b"x" * len(CONTENT[role])
        return io.BytesIO(data[offset:]), offset


def plenty(folder):
    return 10**12


def test_the_plan_names_the_model_its_size_its_source_and_where_it_goes(tmp_path):
    plan = model_download.plan_download(tiny_spec(), tmp_path, free=plenty)
    assert plan.needed and plan.bytes_left == 1000 and plan.room
    assert plan.name == "X-ASR-zh-en, streaming, 480 ms chunks" and plan.folder == tmp_path
    assert plan.source == "https://huggingface.co/GilgameshWind/X-ASR-zh-en"


def test_the_real_default_model_is_a_615_mb_download():
    spec = models.load_model_spec()
    assert model_download.megabytes(sum(file.size for file in spec.files)) == "615 MB"


def test_files_already_in_place_and_parts_already_downloaded_are_not_counted_again(tmp_path):
    (tmp_path / "encoder.bin").write_bytes(CONTENT["encoder"])
    (tmp_path / f"decoder.bin{pinned.PART}").write_bytes(CONTENT["decoder"][:50])
    plan = model_download.plan_download(tiny_spec(), tmp_path, free=plenty)
    assert [file.name for file in plan.files] == ["decoder.bin", "joiner.bin", "tokens.bin"]
    assert plan.bytes_left == 400 - 50


def test_a_file_a_start_found_wrong_is_fetched_again_though_its_size_is_right(tmp_path):
    for role, data in CONTENT.items():
        (tmp_path / f"{role}.bin").write_bytes(data)
    assert not model_download.plan_download(tiny_spec(), tmp_path, free=plenty).needed
    plan = model_download.plan_download(tiny_spec(), tmp_path, failing={"joiner.bin"}, free=plenty)
    assert [file.name for file in plan.files] == ["joiner.bin"] and plan.bytes_left == 150


def test_a_disk_without_room_is_found_before_the_download_starts(tmp_path):
    plan = model_download.plan_download(tiny_spec(), tmp_path / "models" / "x", free=lambda folder: 999)
    assert not plan.room
    assert model_download.no_room(plan) == f"Not enough free space for the speech model in {tmp_path / 'models' / 'x'}: it needs 0 MB, and 0 MB is free."


def test_free_space_is_read_from_the_nearest_folder_that_exists(tmp_path):
    assert model_download.disk_free(tmp_path / "not" / "yet") > 0


def test_the_command_downloads_every_file_checks_it_and_exits_0(tmp_path):
    out = io.StringIO()
    assert model_download.download_command(tiny_spec(), tmp_path, out, FakeServer(), free=plenty) == 0
    assert models.check_files(tiny_spec(), tmp_path) == []
    text = out.getvalue()
    assert f"Downloading X-ASR-zh-en, streaming, 480 ms chunks (0 MB) from https://huggingface.co/GilgameshWind/X-ASR-zh-en into {tmp_path}" in text
    assert "100%" in text and text.rstrip().endswith("Done: every file matches its SHA-256 pin.")


def test_the_command_refuses_a_file_with_the_wrong_checksum_and_exits_1(tmp_path):
    out = io.StringIO()
    assert model_download.download_command(tiny_spec(), tmp_path, out, FakeServer(broken={"joiner"}), free=plenty) == 1
    assert "joiner.bin: SHA-256 does not match its pin" in out.getvalue()
    assert not (tmp_path / "joiner.bin").exists() and not (tmp_path / f"joiner.bin{pinned.PART}").exists()
    assert "Run the same command again" in out.getvalue()


def test_the_command_with_everything_in_place_downloads_nothing(tmp_path):
    for role, data in CONTENT.items():
        (tmp_path / f"{role}.bin").write_bytes(data)
    out, server = io.StringIO(), FakeServer()
    assert model_download.download_command(tiny_spec(), tmp_path, out, server, free=plenty) == 0
    assert server.requests == [] and "in place and checked" in out.getvalue()


def test_the_command_finds_a_same_size_file_with_wrong_bytes_and_fetches_it_again(tmp_path):
    for role, data in CONTENT.items():
        (tmp_path / f"{role}.bin").write_bytes(data if role != "tokens" else b"x" * 50)
    out, server = io.StringIO(), FakeServer()
    assert model_download.download_command(tiny_spec(), tmp_path, out, server, free=plenty) == 0
    assert server.requests == [("tokens.bin", 0)]


def test_the_command_stops_before_downloading_when_the_disk_has_no_room(tmp_path):
    out, server = io.StringIO(), FakeServer()
    assert model_download.download_command(tiny_spec(), tmp_path, out, server, free=lambda folder: 10) == 1
    assert server.requests == [] and "Not enough free space" in out.getvalue()


class Flaky(FakeServer):
    """Drops the first connections, as a proxy can, then answers."""

    def __init__(self, drops):
        super().__init__()
        self.drops = drops

    def __call__(self, url, offset):
        if self.drops:
            self.drops -= 1
            self.requests.append(("dropped", offset))
            raise ConnectionResetError("connection reset")
        return super().__call__(url, offset)


def test_a_dropped_connection_is_tried_again_by_itself_before_anyone_is_asked(tmp_path):
    plan = model_download.plan_download(tiny_spec(), tmp_path, free=plenty)
    assert model_download.run(plan, Flaky(drops=2), pause=lambda seconds: None) == []
    assert models.check_files(tiny_spec(), tmp_path) == []


def test_after_three_tries_the_network_failure_is_reported(tmp_path):
    plan = model_download.plan_download(tiny_spec(), tmp_path, free=plenty)
    server = Flaky(drops=99)
    left = model_download.run(plan, server, pause=lambda seconds: None)
    assert len(left) == 4 and all("connection reset" in problem for problem in left)
    assert len(server.requests) == 3 * 4


def test_a_wrong_checksum_is_not_tried_again_by_itself(tmp_path):
    plan = model_download.plan_download(tiny_spec(), tmp_path, free=plenty)
    server = FakeServer(broken={"joiner"})
    left = model_download.run(plan, server, pause=lambda seconds: None)
    assert left == ["joiner.bin: SHA-256 does not match its pin"]
    assert [name for name, _ in server.requests].count("joiner.bin") == 1


def test_progress_counts_over_the_whole_model_and_never_goes_back_across_tries(tmp_path):
    plan = model_download.plan_download(tiny_spec(), tmp_path, free=plenty)

    class DropsTheJoinerOnce(FakeServer):
        dropped = False

        def __call__(self, url, offset):
            if url.endswith("joiner.bin") and not self.dropped:
                self.dropped = True
                raise ConnectionResetError("connection reset")
            return super().__call__(url, offset)

    seen = []
    assert model_download.run(plan, DropsTheJoinerOnce(), progress=lambda done, total: seen.append((done, total)),
                              pause=lambda seconds: None) == []
    assert {total for _, total in seen} == {1000} and seen[-1] == (1000, 1000)
    assert [done for done, _ in seen] == sorted(done for done, _ in seen)


def test_a_drive_that_is_not_there_reads_as_no_free_space_instead_of_failing(monkeypatch, tmp_path):
    def gone(path):
        raise FileNotFoundError(path)

    monkeypatch.setattr(model_download.shutil, "disk_usage", gone)
    assert model_download.disk_free(tmp_path) == 0
