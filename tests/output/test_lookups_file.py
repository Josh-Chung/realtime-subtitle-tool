"""The lookups file (#7 F6): one file a day, each lookup added and the file closed at once."""

import re
import shutil
from datetime import datetime

from realtime_subtitles.infra import wording
from realtime_subtitles.output.lookups_file import HIDDEN_MARK, LookupsFile
from realtime_subtitles.output.save_folder import SAVING_MOVED, SAVING_STOPPED
from tests.translation.test_translator import log_lines  # noqa: F401 (a fixture)

AT = datetime(2026, 12, 19, 14, 5, 12)
CARD = "4111 1111 1111 1111"


class Clock:
    def __init__(self, *times):
        self._times = list(times)

    def __call__(self):
        return self._times.pop(0) if len(self._times) > 1 else self._times[0]


def lookups_file(default, notices=None, *times):
    return LookupsFile(default, notify=(notices.append if notices is not None else lambda notice: None),
                       now=Clock(*(times or (AT,))))


def test_a_lookup_is_its_time_the_text_its_translation_and_a_blank_line(tmp_path):
    lookups_file(tmp_path).add(tmp_path, "the selected text", "所选的文字")

    data = (tmp_path / "lookups_2026-12-19.txt").read_bytes()
    assert data.decode("utf-8") == "14:05:12\nthe selected text\n所选的文字\n\n"
    assert not data.startswith(b"\xef\xbb\xbf") and b"\r" not in data  # UTF-8 without BOM, plain line ends


def test_a_second_lookup_the_same_day_is_added_not_written_over(tmp_path):
    path = tmp_path / "lookups_2026-12-19.txt"
    path.write_text("09:00:00\nan earlier lookup\n更早的划词\n\n", encoding="utf-8")
    saved = lookups_file(tmp_path, None, AT, AT.replace(hour=15))

    saved.add(tmp_path, "first", "第一")
    saved.add(tmp_path, "second", "第二")

    assert path.read_text(encoding="utf-8") == ("09:00:00\nan earlier lookup\n更早的划词\n\n"
                                                "14:05:12\nfirst\n第一\n\n15:05:12\nsecond\n第二\n\n")


def test_a_new_day_starts_a_new_file(tmp_path):
    saved = lookups_file(tmp_path, None, AT, datetime(2026, 12, 20, 0, 0, 3))

    saved.add(tmp_path, "before midnight", "午夜前")
    saved.add(tmp_path, "after midnight", "午夜后")

    assert (tmp_path / "lookups_2026-12-20.txt").read_text(encoding="utf-8") == "00:00:03\nafter midnight\n午夜后\n\n"
    assert "after" not in (tmp_path / "lookups_2026-12-19.txt").read_text(encoding="utf-8")


def test_the_file_is_closed_as_soon_as_the_lookup_is_added(tmp_path):
    lookups_file(tmp_path).add(tmp_path, "text", "文字")

    (tmp_path / "lookups_2026-12-19.txt").unlink()  # Windows refuses to delete a file that is still open


def test_a_hidden_private_part_is_saved_hidden_in_the_text_and_the_translation(tmp_path):
    lookups_file(tmp_path).add(tmp_path, f"My card is {CARD}, thanks", f"我的卡号是 {CARD}，谢谢", (CARD,))

    saved = (tmp_path / "lookups_2026-12-19.txt").read_text(encoding="utf-8")
    assert CARD not in saved
    assert saved == f"14:05:12\nMy card is {HIDDEN_MARK}, thanks\n我的卡号是 {HIDDEN_MARK}，谢谢\n\n"


def test_a_hidden_part_inside_another_leaves_nothing_of_the_other_showing(tmp_path):
    lookups_file(tmp_path).add(tmp_path, f"key-{CARD}-end and {CARD}", "译文", (CARD, f"key-{CARD}-end"))

    assert (tmp_path / "lookups_2026-12-19.txt").read_text(encoding="utf-8") == \
        f"14:05:12\n{HIDDEN_MARK} and {HIDDEN_MARK}\n译文\n\n"


def test_line_breaks_inside_a_text_never_break_the_four_lines_of_a_lookup(tmp_path):
    lookups_file(tmp_path).add(tmp_path, "one paragraph\r\n\r\nand  another\n", "一段\n\n另一段")

    assert (tmp_path / "lookups_2026-12-19.txt").read_text(encoding="utf-8") == \
        "14:05:12\none paragraph and  another\n一段 另一段\n\n"


def test_a_missing_save_folder_sends_lookups_to_the_default_folder_and_says_so_once(tmp_path):
    chosen, default, notices = tmp_path / "unplugged drive", tmp_path / "Documents" / "Realtime Subtitles", []
    saved = lookups_file(default, notices)

    saved.add(chosen, "first", "第一")
    saved.add(chosen, "second", "第二")

    assert not chosen.exists()  # a missing folder is never created: it may be a drive that is not plugged in
    assert (default / "lookups_2026-12-19.txt").read_text(encoding="utf-8").count("\n\n") == 2
    assert [(notice.kind, notice.name) for notice in notices] == [(SAVING_MOVED, "lookups")]
    assert str(chosen) in notices[0].message and str(default) in notices[0].message


def test_it_says_so_again_when_the_save_folder_is_lost_again_or_another_one_is_missing(tmp_path):
    chosen, default, notices = tmp_path / "drive", tmp_path / "default", []
    saved = lookups_file(default, notices)

    saved.add(chosen, "while it is missing", "缺失时")
    chosen.mkdir()
    saved.add(chosen, "back again", "回来了")
    shutil.rmtree(chosen)  # the drive pulled out
    saved.add(chosen, "lost again", "又丢了")
    saved.add(tmp_path / "another drive", "another missing", "另一个缺失")

    assert [notice.kind for notice in notices] == [SAVING_MOVED] * 3
    assert str(tmp_path / "another drive") in notices[2].message


def test_when_no_folder_can_be_written_the_lookup_is_not_saved_and_it_says_so_once(tmp_path):
    blocked = tmp_path / "a file, not a folder"
    blocked.write_text("", encoding="utf-8")
    notices = []
    saved = lookups_file(blocked, notices)

    saved.add(tmp_path / "missing", "first", "第一")  # never raises
    saved.add(tmp_path / "missing", "second", "第二")

    assert [(notice.kind, notice.name) for notice in notices] == [(SAVING_STOPPED, "lookups")]
    assert sorted(path.name for path in tmp_path.iterdir()) == ["a file, not a folder"]


def test_neither_the_text_nor_its_translation_reaches_the_log(tmp_path, log_lines):  # noqa: F811
    blocked = tmp_path / "a file, not a folder"
    blocked.write_text("", encoding="utf-8")
    saved = lookups_file(tmp_path / "default")

    saved.add(tmp_path / "missing", "secret words", "秘密的话")
    lookups_file(blocked).add(tmp_path / "missing", "secret words", "秘密的话")

    lines = log_lines()
    assert any("saving_moved source=lookups" in line for line in lines)
    assert any("saving_stopped source=lookups" in line for line in lines)
    assert not any("secret" in line or "秘密" in line for line in lines)


def test_its_notices_speak_the_interface_s_language(tmp_path):
    wording.use(wording.SIMPLIFIED)
    blocked = tmp_path / "a file, not a folder"
    blocked.write_text("", encoding="utf-8")
    notices = []
    lookups_file(tmp_path / "default", notices).add(tmp_path / "missing", "text", "文字")
    lookups_file(blocked, notices).add(tmp_path / "missing", "text", "文字")
    assert [notice.kind for notice in notices] == [SAVING_MOVED, SAVING_STOPPED]
    assert all(re.search("[\u4e00-\u9fff]", notice.message) for notice in notices)  # looked up: Chinese, not English
