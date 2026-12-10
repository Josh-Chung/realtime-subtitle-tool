"""The transcript file: plain text and SRT (TF2-TF5)."""

import subprocess
import sys
from datetime import datetime, timedelta

import pytest
import srt

from realtime_subtitles.output.transcript import NOT_TRANSLATED_MARK, PlainTextTranscript, SrtTranscript
from realtime_subtitles.pipeline.coordinator import NOT_TRANSLATED, TRANSLATED, Line
from realtime_subtitles.recognition.engine import FINAL, MICROPHONE, PC_AUDIO, RecognitionEvent

WALL_START = datetime(2026, 12, 8, 14, 3, 9)
PC_TEXT = "So the main idea of this talk is that we should start small."
PC_TRANSLATION = "这次演讲的主要观点是我们应该从小处着手。"
MIC_TEXT = "这个 PR 我等下 review"
MIC_TRANSLATION = "I'll review this PR in a moment."


def line(number, source, text, start, end, translation="", status=TRANSLATED):
    return Line(number, RecognitionEvent(FINAL, text, source, start, end, ""), translation, status)


EXAMPLE = [
    line(1, PC_AUDIO, PC_TEXT, 12.48, 16.02, PC_TRANSLATION),
    line(2, MICROPHONE, MIC_TEXT, 21.3, 22.9, MIC_TRANSLATION),
]


def write_all(writer, lines):
    for item in lines:
        writer.write(item)
    writer.close()


def test_plain_text_matches_the_tf3_example(tmp_path):
    path = tmp_path / "2026-12-08_14-03.txt"
    write_all(PlainTextTranscript(path, WALL_START), EXAMPLE)
    assert path.read_text(encoding="utf-8") == (
        "[14:03:21] [PC]  So the main idea of this talk is that we should start small.\n"
        "                 这次演讲的主要观点是我们应该从小处着手。\n"
        "[14:03:30] [Mic] 这个 PR 我等下 review\n"
        "                 I'll review this PR in a moment.\n"
    )


def test_srt_matches_the_tf4_example(tmp_path):
    path = tmp_path / "2026-12-08_14-03.srt"
    write_all(SrtTranscript(path), EXAMPLE)
    assert path.read_text(encoding="utf-8") == (
        "1\n00:00:12,480 --> 00:00:16,020\n" + PC_TEXT + "\n" + PC_TRANSLATION + "\n\n"
        "2\n00:00:21,300 --> 00:00:22,900\n[Mic] " + MIC_TEXT + "\n" + MIC_TRANSLATION + "\n\n"
    )


def test_a_line_not_translated_carries_the_mark_in_both_files(tmp_path):
    failed = [line(1, PC_AUDIO, PC_TEXT, 1.0, 3.0, status=NOT_TRANSLATED)]
    write_all(PlainTextTranscript(tmp_path / "a.txt", WALL_START), failed)
    write_all(SrtTranscript(tmp_path / "a.srt"), failed)
    assert (tmp_path / "a.txt").read_text(encoding="utf-8").splitlines()[1].strip() == NOT_TRANSLATED_MARK
    assert srt.parse((tmp_path / "a.srt").read_text(encoding="utf-8")).__next__().content.splitlines() == [PC_TEXT, NOT_TRANSLATED_MARK]


def test_line_breaks_inside_a_text_never_break_an_entry_or_a_cue(tmp_path):
    messy = [line(1, PC_AUDIO, "first part\nsecond part", 1.0, 3.0, "第一部分\r\n\r\n第二部分")]
    write_all(PlainTextTranscript(tmp_path / "a.txt", WALL_START), messy)
    write_all(SrtTranscript(tmp_path / "a.srt"), messy)
    assert (tmp_path / "a.txt").read_text(encoding="utf-8").splitlines() == [
        "[14:03:10] [PC]  first part second part", "                 第一部分 第二部分"]
    cues = list(srt.parse((tmp_path / "a.srt").read_text(encoding="utf-8")))
    assert len(cues) == 1 and cues[0].content.splitlines() == ["first part second part", "第一部分 第二部分"]


def test_a_short_cue_lasts_one_second(tmp_path):
    write_all(SrtTranscript(tmp_path / "a.srt"), [line(1, MICROPHONE, "好", 5.0, 5.3, "OK")])
    cue = next(srt.parse((tmp_path / "a.srt").read_text(encoding="utf-8")))
    assert (cue.start, cue.end) == (timedelta(seconds=5), timedelta(seconds=6))


def test_srt_parses_with_a_standard_library_numbered_without_gaps(tmp_path):
    lines = [line(n, PC_AUDIO if n % 2 else MICROPHONE, f"line {n}", 2.0 * n, 2.0 * n + (0.4 if n % 3 else 1.7), f"第{n}句")
             for n in range(1, 8)]
    write_all(SrtTranscript(tmp_path / "a.srt"), lines)
    cues = list(srt.parse((tmp_path / "a.srt").read_text(encoding="utf-8")))
    assert [cue.index for cue in cues] == list(range(1, 8))
    assert all(cue.end - cue.start >= timedelta(seconds=1) for cue in cues)
    assert [cue.start for cue in cues] == sorted(cue.start for cue in cues)


def test_srt_times_count_from_the_files_own_start(tmp_path):
    # SF3: after a move to another folder, the new file's times count from the move
    write_all(SrtTranscript(tmp_path / "a.srt", offset=60.0), [line(1, PC_AUDIO, "after the move", 75.5, 78.0, "移动之后")])
    cue = next(srt.parse((tmp_path / "a.srt").read_text(encoding="utf-8")))
    assert cue.start == timedelta(seconds=15.5)


@pytest.mark.parametrize("make", [lambda path: PlainTextTranscript(path, WALL_START), SrtTranscript])
def test_each_file_is_utf8_without_bom_with_plain_line_ends(tmp_path, make):
    path = tmp_path / "a.out"
    write_all(make(path), EXAMPLE)
    data = path.read_bytes()
    assert not data.startswith(b"\xef\xbb\xbf") and b"\r" not in data
    data.decode("utf-8")


@pytest.mark.parametrize("make", [lambda path: PlainTextTranscript(path, WALL_START), SrtTranscript])
def test_an_existing_file_is_never_overwritten(tmp_path, make):
    path = tmp_path / "a.out"
    path.write_text("the user's own file", encoding="utf-8")
    with pytest.raises(FileExistsError):
        make(path)
    assert path.read_text(encoding="utf-8") == "the user's own file"


KILLED_WRITER = """
import sys, time
from datetime import datetime
from realtime_subtitles.output.transcript import PlainTextTranscript, SrtTranscript
from realtime_subtitles.pipeline.coordinator import Line
from realtime_subtitles.recognition.engine import RecognitionEvent
writers = [PlainTextTranscript(sys.argv[1] + ".txt", datetime(2026, 12, 8, 14, 3, 9)), SrtTranscript(sys.argv[1] + ".srt")]
for n in (1, 2):
    for writer in writers:
        writer.write(Line(n, RecognitionEvent("final", f"line {n}", "pc_audio", 2.0 * n, 2.0 * n + 1.5, ""), f"第{n}句", "translated"))
print("written", flush=True)
time.sleep(60)
"""


def test_a_process_killed_mid_session_leaves_every_written_entry_intact(tmp_path):
    base = tmp_path / "killed"
    writer = subprocess.Popen([sys.executable, "-c", KILLED_WRITER, str(base)], stdout=subprocess.PIPE, text=True)
    try:
        assert writer.stdout.readline().strip() == "written"
    finally:
        writer.kill()
        writer.wait()
    assert len(base.with_suffix(".txt").read_text(encoding="utf-8").splitlines()) == 4
    assert [cue.index for cue in srt.parse(base.with_suffix(".srt").read_text(encoding="utf-8"))] == [1, 2]
