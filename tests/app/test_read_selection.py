"""--read-selection: F1's probe, reading another program's selection a few times (#7)."""

import io

from realtime_subtitles.app import main, read_selection
from realtime_subtitles.lookup.selection import NO_TEXT_PATTERN, READ, TIMED_OUT, Reading


def run(readings: list[Reading], seconds: float = 5) -> tuple[int, str, list[float], int]:
    """Run the probe with made-up readings; return its exit code, its report, its waits and how often it read."""
    out, waits, reads = io.StringIO(), [], []

    def read():
        reads.append(1)
        return readings[len(reads) - 1]

    code = read_selection.read_selection_command(seconds, out, sleep=waits.append, read=read)
    return code, out.getvalue(), waits, len(reads)


def test_it_waits_for_the_user_to_select_then_reads_a_few_times_apart():
    readings = [Reading(NO_TEXT_PATTERN, "", "Discord.exe")] * read_selection.ATTEMPTS

    code, report, waits, reads = run(readings, seconds=8)

    assert reads == read_selection.ATTEMPTS
    assert waits == [8] + [read_selection.GAP_SECONDS] * (read_selection.ATTEMPTS - 1)
    assert "8 s" in report.splitlines()[0]


def test_each_attempt_names_the_program_and_what_it_found():
    readings = [Reading(NO_TEXT_PATTERN, "", "Discord.exe"), Reading(TIMED_OUT),
                Reading(READ, "look this up", "Discord.exe")]

    report = run(readings)[1]

    lines = [line for line in report.splitlines() if line.startswith("Attempt")]
    assert "Discord.exe" in lines[0] and NO_TEXT_PATTERN in lines[0]
    assert TIMED_OUT in lines[1]
    assert "Discord.exe" in lines[2] and "12 characters" in lines[2] and "look this up" in lines[2]


def test_it_succeeds_when_any_attempt_reads_text_and_fails_when_none_does():
    nothing = Reading(NO_TEXT_PATTERN, "", "WeChat.exe")
    assert run([nothing, nothing, Reading(READ, "你好", "WeChat.exe")])[0] == 0
    assert run([nothing] * read_selection.ATTEMPTS)[0] == 1


def test_the_command_line_runs_the_probe_with_its_seconds(monkeypatch):
    calls = []
    monkeypatch.setattr(main.read_selection, "read_selection_command", lambda seconds, out: calls.append(seconds) or 0)
    assert main.main(["--read-selection", "6"]) == 0 and calls == [6.0]


def test_each_attempt_s_time_comes_from_the_precise_clock(monkeypatch):
    """time.monotonic moves in 15.6 ms steps on Windows; perf_counter does not."""
    ticks = iter([10.0, 10.25] * read_selection.ATTEMPTS)
    monkeypatch.setattr(read_selection.time, "perf_counter", lambda: next(ticks))

    report = run([Reading(NO_TEXT_PATTERN, "", "Discord.exe")] * read_selection.ATTEMPTS)[1]

    assert "(250 ms)" in report.splitlines()[1]


def test_the_probe_reads_once_per_attempt_so_a_first_miss_still_shows(monkeypatch):
    made = []
    monkeypatch.setattr(read_selection.selection, "_read_once",
                        lambda start, timeout: made.append(1) or Reading(NO_TEXT_PATTERN, "", "Discord.exe"))

    read_selection.read_selection_command(0, io.StringIO(), sleep=lambda seconds: None)

    assert len(made) == read_selection.ATTEMPTS
