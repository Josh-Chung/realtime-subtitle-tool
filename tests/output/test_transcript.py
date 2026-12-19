"""The transcript file: plain text and SRT (TF2-TF5)."""

import re
import subprocess
import sys
from datetime import datetime, timedelta

import pytest
import srt

from realtime_subtitles.infra import wording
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


# --- The session's transcript sink: formats, folders, and a folder lost mid-session (TF1-TF2, SF1, SF3)

from realtime_subtitles.output import transcript  # noqa: E402
from realtime_subtitles.output.save_folder import SAVING_MOVED, SAVING_STOPPED  # noqa: E402
from realtime_subtitles.output.transcript import TranscriptFiles  # noqa: E402


class Clock:
    def __init__(self, now=100.0):
        self.now = now

    def __call__(self):
        return self.now


def sink(chosen, default, notices, plain_text=True, srt_on=True, now=lambda: WALL_START, clock=None):
    return TranscriptFiles(chosen, default, WALL_START, plain_text, srt_on, notices.append, now, clock or Clock())


def test_both_formats_land_in_the_chosen_folder_under_one_name_holding_the_same_finals(tmp_path):
    chosen, notices = tmp_path / "chosen", []
    chosen.mkdir()
    files = sink(chosen, tmp_path / "default", notices)
    write_all(files, EXAMPLE)
    assert sorted(path.name for path in chosen.iterdir()) == ["2026-12-08_14-03.srt", "2026-12-08_14-03.txt"]
    plain = (chosen / "2026-12-08_14-03.txt").read_text(encoding="utf-8").splitlines()[0::2]
    cues = list(srt.parse((chosen / "2026-12-08_14-03.srt").read_text(encoding="utf-8")))
    assert [entry.split("] ", 2)[2].strip() for entry in plain] == [PC_TEXT, MIC_TEXT]
    assert [cue.content.splitlines()[0].removeprefix("[Mic] ") for cue in cues] == [PC_TEXT, MIC_TEXT]
    assert notices == [] and files.folder == chosen and not (tmp_path / "default").exists()


def test_only_the_chosen_formats_are_written(tmp_path):
    files = sink(tmp_path, tmp_path / "default", [], plain_text=True, srt_on=False)
    write_all(files, EXAMPLE)
    assert [path.name for path in tmp_path.iterdir() if path.is_file()] == ["2026-12-08_14-03.txt"]


def test_a_missing_folder_sends_the_session_to_the_default_folder_with_a_notice(tmp_path):
    chosen, default, notices = tmp_path / "unplugged drive", tmp_path / "Documents" / "Realtime Subtitles", []
    files = sink(chosen, default, notices)
    write_all(files, EXAMPLE)
    assert not chosen.exists()  # a missing folder is never created: it may be a drive that is not plugged in
    assert files.folder == default and (default / "2026-12-08_14-03.txt").is_file()
    assert [notice.kind for notice in notices] == [SAVING_MOVED] and str(default) in notices[0].message


class LosableFile:
    """A file on a drive that can be pulled out: what is not yet flushed never reaches it."""

    def __init__(self, real, drive):
        self._real, self._drive, self._pending = real, drive, []

    def write(self, text):
        self._pending.append(text)

    def flush(self):
        if self._drive["lost"]:
            raise OSError("The device is not ready")
        self._real.write("".join(self._pending))
        self._real.flush()
        self._pending.clear()

    def close(self):
        if not self._drive["lost"]:
            self.flush()
        self._real.close()


def test_a_folder_lost_mid_session_moves_saving_to_new_files_named_and_timed_from_the_move(tmp_path, monkeypatch):
    chosen, default, notices, drive = tmp_path / "usb", tmp_path / "default", [], {"lost": False}
    chosen.mkdir()
    real_create = transcript._create
    monkeypatch.setattr(transcript, "_create",
                        lambda path: LosableFile(real_create(path), drive) if path.parent == chosen else real_create(path))
    clock, moved_at = Clock(100.0), datetime(2026, 12, 8, 14, 20, 5)
    files = sink(chosen, default, notices, now=lambda: moved_at, clock=clock)
    files.write(EXAMPLE[0])
    drive["lost"], clock.now = True, 160.0  # pulled out 60 s into the session
    late = line(2, MICROPHONE, MIC_TEXT, 75.5, 77.0, MIC_TRANSLATION)
    files.write(late)
    files.close()
    assert len((chosen / "2026-12-08_14-03.txt").read_text(encoding="utf-8").splitlines()) == 2  # the flushed part stays
    assert sorted(path.name for path in default.iterdir()) == ["2026-12-08_14-20.srt", "2026-12-08_14-20.txt"]
    assert "[14:03:30] [Mic]" not in (default / "2026-12-08_14-20.txt").read_text(encoding="utf-8")  # clock times stay true:
    assert (default / "2026-12-08_14-20.txt").read_text(encoding="utf-8").startswith("[14:04:24] [Mic]")  # 14:03:09 + 75.5 s
    cue = next(srt.parse((default / "2026-12-08_14-20.srt").read_text(encoding="utf-8")))
    assert cue.start == timedelta(seconds=15.5)  # 75.5 s, counted from the move at 60 s
    assert [notice.kind for notice in notices] == [SAVING_MOVED] and files.folder == default


def test_when_no_folder_can_be_written_saving_stops_with_a_notice_and_the_session_goes_on(tmp_path):
    blocked = tmp_path / "a file, not a folder"
    blocked.write_text("", encoding="utf-8")
    notices = []
    files = sink(tmp_path / "missing", blocked, notices)
    write_all(files, EXAMPLE)  # never raises
    assert [notice.kind for notice in notices] == [SAVING_STOPPED] and files.folder is None


def test_the_notice_that_saving_stopped_speaks_the_interface_s_language(tmp_path):
    wording.use(wording.SIMPLIFIED)
    blocked = tmp_path / "a file, not a folder"
    blocked.write_text("", encoding="utf-8")
    notices = []
    sink(tmp_path / "missing", blocked, notices).close()
    assert [notice.kind for notice in notices] == [SAVING_STOPPED]
    assert re.search("[\u4e00-\u9fff]", notices[0].message)  # it was looked up: Chinese, not English
