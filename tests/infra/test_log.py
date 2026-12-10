"""The log carries time, source, event kind and non-text details, never subtitle text (B1)."""

import logging
import re

import pytest

from realtime_subtitles.infra import log
from realtime_subtitles.infra.log import log_event, start_log_file


@pytest.fixture
def log_file(tmp_path):
    path = start_log_file(tmp_path)
    yield path
    log.stop_log_file()


def lines(path):
    for handler in logging.getLogger(log.LOGGER_NAME).handlers:
        handler.flush()
    return path.read_text(encoding="utf-8").splitlines()


def test_an_event_is_one_line_with_time_kind_source_and_details(log_file):
    log_event("device_reopened", "pc_audio", device="扬声器 (Focusrite USB Audio) [Loopback]", after_ms=87)
    assert re.fullmatch(
        r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3} device_reopened source=pc_audio '
        r'device="扬声器 \(Focusrite USB Audio\) \[Loopback\]" after_ms=87',
        lines(log_file)[-1],
    )


def test_the_log_file_is_in_the_folder_given(log_file, tmp_path):
    assert log_file.parent == tmp_path and log_file.suffix == ".log"


def test_an_unknown_event_kind_is_refused(log_file):
    with pytest.raises(ValueError):
        log_event("我很忙")


@pytest.mark.parametrize("field", ["text", "line", "translation", "message"])
def test_text_in_a_field_not_meant_for_names_or_error_codes_is_refused(log_file, field):
    with pytest.raises(ValueError):
        log_event("device_reopened", "microphone", **{field: "我觉得可以"})
    assert not any("我觉得可以" in line for line in lines(log_file))


def test_numbers_are_fine_in_any_field(log_file):
    log_event("devices_changed", restart_ms=94, active=7)
    assert lines(log_file)[-1].endswith("devices_changed restart_ms=94 active=7")
