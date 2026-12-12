"""The first-run window (PK3): the size first, nothing fetched until asked; progress; refusal and retry."""

import io
from functools import partial

import pytest

from realtime_subtitles.app.model_download import plan_download
from realtime_subtitles.infra import pinned
from realtime_subtitles.recognition import models
from realtime_subtitles.ui.model_download_window import ModelDownloadWindow
from tests.app.test_model_download import CONTENT, FakeServer, Flaky, plenty, tiny_spec


@pytest.fixture
def make(qapp, tmp_path):
    made = []

    def make(server=None, spec=None, free=plenty, runner=lambda work: work(), failing=()):
        server = server or FakeServer()
        window = ModelDownloadWindow(planner=partial(plan_download, spec or tiny_spec(), tmp_path, free=free),
                                     opener=server, runner=runner, pause=lambda seconds: None)
        window.server, window.readies = server, []
        window.ready.connect(lambda: window.readies.append(True))
        window.open(failing)
        made.append(window)
        return window

    yield make
    for window in made:
        window.close()


def test_it_shows_the_model_its_size_its_source_and_its_folder_and_fetches_nothing_until_asked(make, tmp_path):
    window = make(spec=models.load_model_spec())
    assert window.size.text() == "615 MB" and window.model.text() == "X-ASR-zh-en, streaming, 480 ms chunks"
    assert window.source.text() == "https://huggingface.co/GilgameshWind/X-ASR-zh-en" and window.folder.text() == str(tmp_path)
    assert window.action.text() == "Download" and window.action.isEnabled() and window.bar.isHidden()
    assert window.server.requests == []


def test_download_fills_the_bar_checks_every_file_and_says_the_model_is_ready(make, tmp_path):
    window = make()
    window.action.click()
    assert models.check_files(tiny_spec(), tmp_path) == []
    assert window.bar.value() == window.bar.maximum() and "checked: press Start" in window.status.text()
    assert window.readies == [True] and window.action.text() == "Close" and window.warning.isHidden()


def test_a_file_with_the_wrong_checksum_is_refused_and_retry_fetches_it_again(make, tmp_path):
    window = make(server=FakeServer(broken={"joiner"}))
    window.action.click()
    assert "joiner.bin: SHA-256 does not match its pin" in window.warning.text() and not window.warning.isHidden()
    assert not (tmp_path / "joiner.bin").exists() and window.action.text() == "Retry" and window.readies == []
    window._opener = FakeServer()
    window.action.click()
    assert models.check_files(tiny_spec(), tmp_path) == [] and window.readies == [True]


def test_a_network_failure_keeps_what_arrived_and_retry_continues_from_there(make, tmp_path):
    window = make(server=Flaky(drops=99))
    window.action.click()
    assert "The connection dropped 3 times in a row" in window.warning.text() and "download failed" in window.warning.text()
    assert "continues" in window.status.text() and window.warning.text().count("Warning:") == 1
    assert window.action.text() == "Retry"
    window._opener = server = FakeServer()
    window.action.click()
    assert window.readies == [True] and len(server.requests) == 4


def test_a_disk_without_room_is_named_before_anything_is_fetched(make):
    window = make(free=lambda folder: 10)
    assert "Not enough free space" in window.warning.text() and not window.warning.isHidden()
    window.action.click()
    assert window.server.requests == [] and window.action.text() == "Retry"


def test_cancel_stops_the_download_and_keeps_what_arrived(make, tmp_path):
    class CancelsDuring(FakeServer):
        def __call__(self, url, offset):
            body, start = super().__call__(url, offset)
            window.cancel.click()  # pressed while the first file arrives
            return body, start

    window = make(server=CancelsDuring())
    window.action.click()
    assert "stopped" in window.status.text() and window.action.text() == "Download" and window.readies == []
    assert not any((tmp_path / f"{role}.bin").exists() for role in CONTENT)


def test_opening_it_again_while_it_downloads_only_brings_it_forward(make):
    pending = []
    window = make(runner=pending.append)
    window.action.click()
    assert window.action.isHidden() and window.cancel.isVisible() and not window.bar.isHidden()
    window.open({"tokens.bin"})  # a Start pressed meanwhile
    assert window.action.isHidden() and window.cancel.isVisible()
    pending[0]()
    assert window.readies == [True]


def test_a_model_already_in_place_is_ready_without_a_download(make, tmp_path):
    for role, data in CONTENT.items():
        (tmp_path / f"{role}.bin").write_bytes(data)
    window = make()
    assert "in place: press Start" in window.status.text() and window.action.text() == "Close"
    assert window.server.requests == [] and window.readies == []


def test_a_start_that_found_a_wrong_file_of_the_right_size_fetches_it_again(make, tmp_path):
    for role, data in CONTENT.items():
        (tmp_path / f"{role}.bin").write_bytes(data if role != "tokens" else b"x" * 50)
    window = make(failing={"tokens.bin"})
    assert window.action.text() == "Download"
    window.action.click()
    assert window.server.requests == [("tokens.bin", 0)] and models.check_files(tiny_spec(), tmp_path) == []
    assert not (tmp_path / f"tokens.bin{pinned.PART}").exists()
