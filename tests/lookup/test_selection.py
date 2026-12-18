"""F1: reading the selected text of another program through UI Automation."""

import subprocess
import sys
import time
from pathlib import Path

import pytest
from comtypes import COMError

from realtime_subtitles.lookup import selection

WINDOW = Path(__file__).with_name("text_window.py")
TEXT = "Hello, 世界. Please look this up."


@pytest.fixture
def other_program():
    """Start another program with one window; return a function that opens it and gives its handle."""
    started = []

    def open_window(*args: str) -> int:
        process = subprocess.Popen([sys.executable, "-I", str(WINDOW), *args], stdout=subprocess.PIPE, text=True)
        started.append(process)
        return int(process.stdout.readline())

    yield open_window
    for process in started:
        process.kill()
        process.wait()


def window_element(handle: int):
    """A start for read_selection: that window's own element instead of the focused one."""
    return lambda automation: automation.ElementFromHandle(handle)


def test_the_selected_part_of_another_program_s_text_is_read(other_program):
    start = TEXT.index("look this up")
    handle = other_program("text", str(start), str(start + len("look this up")))

    reading = selection.read_selection(start=window_element(handle), timeout=5)

    assert (reading.outcome, reading.text) == (selection.READ, "look this up")


def test_chinese_in_the_selection_is_read_as_it_was_written(other_program):
    handle = other_program("text", "0", str(TEXT.index(".")))

    assert selection.read_selection(start=window_element(handle), timeout=5).text == "Hello, 世界"


def test_reading_names_the_program_the_text_came_from(other_program):
    handle = other_program("text", "0", "5")

    assert selection.read_selection(start=window_element(handle), timeout=5).program.lower() == "python.exe"


def test_text_with_nothing_selected_says_so_and_has_no_text(other_program):
    handle = other_program("text", "3", "3")

    reading = selection.read_selection(start=window_element(handle), timeout=5)

    assert (reading.outcome, reading.text) == (selection.NOTHING_SELECTED, "")


def test_a_program_whose_text_cannot_be_read_this_way_says_so(other_program):
    handle = other_program("button")

    reading = selection.read_selection(start=window_element(handle), timeout=5)

    assert (reading.outcome, reading.text) == (selection.NO_TEXT_PATTERN, "")


def test_a_program_that_answers_too_slowly_is_given_up_on_in_time():
    def slow(automation):
        time.sleep(2)

    began = time.monotonic()
    reading = selection.read_selection(start=slow, timeout=0.25)

    assert reading.outcome == selection.TIMED_OUT
    assert time.monotonic() - began < 1


def test_a_windows_error_while_reading_is_a_failed_reading_not_a_crash():
    def broken(automation):
        raise COMError(-2147220991, "The element is not available", (None, None, None, 0, None))

    assert selection.read_selection(start=broken, timeout=5).outcome == selection.FAILED
