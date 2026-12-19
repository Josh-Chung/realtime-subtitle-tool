"""--check-clipboard-history (#7 F1's first step): the clipboard always comes back, and nothing it holds is printed."""

import io

from realtime_subtitles.app import check_clipboard_history
from realtime_subtitles.lookup.clipboard import Saved
from realtime_subtitles.lookup.clipboard_history import DELETED
from tests.lookup.test_clipboard_history import FakeHistory

SECRET = "my bank password"


class FakeBoard:
    """The clipboard: holds the user's text; put_text puts the marker into the history too, as a copy would."""

    def __init__(self, history):
        self.history, self.calls = history, []
        self.held = Saved(((13, SECRET.encode("utf-16-le") + b"\0\0"),))

    def save(self):
        self.calls.append("save")
        return self.held

    def put_text(self, text, keep_out_of_history):
        self.calls.append(("put text", keep_out_of_history))
        self.history.entries.insert(0, ("marker", check_clipboard_history.now(), text))

    def restore(self, saved):
        self.calls.append("restore")
        self.held = saved
        return []


def run(delete=None):
    history = FakeHistory([("old", check_clipboard_history.now(), SECRET)])
    board, out = FakeBoard(history), io.StringIO()
    kwargs = {"delete": delete} if delete else {}
    code = check_clipboard_history.check_command(out, board=board, history=history, sleep=lambda seconds: None,
                                                 **kwargs)
    return code, out.getvalue(), board, history


def test_the_marker_is_deleted_the_rest_of_history_kept_and_the_clipboard_put_back():
    code, said, board, history = run()
    assert code == 0
    assert board.calls == ["save", ("put text", False), "restore", "save"]  # the marker enters history, as a copy does
    assert history.deleted == ["marker"] and history.ids() == ["old"]
    assert "deleted" in said and SECRET not in said


def test_the_clipboard_is_put_back_even_when_deleting_crashes():
    def crash(*args, **kwargs):
        raise RuntimeError("boom")

    code, said, board, _ = run(delete=crash)
    assert code == 1 and "restore" in board.calls and SECRET not in said


def test_a_history_that_is_off_stops_the_check_before_the_clipboard_is_touched():
    history = FakeHistory(status="history off")
    board, out = FakeBoard(history), io.StringIO()
    code = check_clipboard_history.check_command(out, board=board, history=history, sleep=lambda seconds: None)
    assert code == 1 and board.calls == [] and "history" in out.getvalue().lower()


def test_the_result_names_what_happened():
    assert DELETED in run()[1]


def test_a_full_history_stops_the_check_before_the_clipboard_is_touched():
    """Windows keeps 25 entries and drops the oldest unpinned one for a new copy: the marker would cost the user one
    (2026-12-19: the first run on Josh's PC found 25, and one was gone)."""
    history = FakeHistory([(f"entry {n}", check_clipboard_history.now(), "") for n in range(25)])
    board, out = FakeBoard(history), io.StringIO()
    code = check_clipboard_history.check_command(out, board=board, history=history, sleep=lambda seconds: None)
    assert code == 1 and board.calls == [] and "full" in out.getvalue() and history.ids()[-1] == "entry 24"
