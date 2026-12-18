"""F1: the tool deletes its own copy from Windows' clipboard history, and nothing else (#7)."""

from datetime import datetime, timedelta, timezone

import pytest

from realtime_subtitles.lookup.clipboard_history import (DELETED, FAILED, HISTORY_OFF, NOT_FOUND, OK, REFUSED,
                                                         delete_copy)

SINCE = datetime(2026, 12, 19, 4, 0, 0, tzinfo=timezone.utc)


def at(seconds: float) -> datetime:
    return SINCE + timedelta(seconds=seconds)


class FakeHistory:
    """Windows' clipboard history: entries (id, timestamp, text), newest first; each of later appears at a later ask."""

    def __init__(self, entries=(), later=(), status=OK, deletes=True):
        self.entries, self.later, self.status, self.deletes = list(entries), list(later), status, deletes
        self.asked = 0
        self.read, self.deleted = [], []

    def items(self, timeout):
        self.asked += 1
        if self.asked > 1 and self.later:
            self.entries.insert(0, self.later.pop(0))
        if self.status != OK:
            return self.status, []
        return OK, [(entry, entry[1]) for entry in self.entries]

    def text(self, item, timeout):
        self.read.append(item[0])
        return item[2]

    def delete(self, item):
        if self.deletes:
            self.deleted.append(item[0])
            self.entries.remove(item)
        return self.deletes

    def ids(self):
        return [entry[0] for entry in self.entries]


def test_only_the_newest_entry_holding_the_copy_made_after_it_began_is_deleted():
    history = FakeHistory([("d", at(0.3), "the copy"), ("c", at(0.2), "something else"), ("b", at(0.1), "the copy"),
                           ("a", at(-5), "the copy")])
    assert delete_copy("the copy", SINCE, history, wait=0) == DELETED
    assert history.deleted == ["d"]


def test_an_entry_from_before_the_copy_is_never_read_or_deleted():
    """The user's own history stays unread (B1): only entries made after the copy began are looked into."""
    history = FakeHistory([("c", at(0.2), "something else"), ("a", at(-5), "the copy")])
    assert delete_copy("the copy", SINCE, history, wait=0) == NOT_FOUND
    assert history.deleted == [] and history.read == ["c"]


def test_an_entry_that_appears_a_moment_later_is_waited_for():
    history = FakeHistory([("a", at(-5), "old")], later=[("b", at(0.4), "the copy")])
    assert delete_copy("the copy", SINCE, history, wait=1.0, gap=0.01) == DELETED
    assert history.deleted == ["b"] and history.asked == 2


def test_a_copy_never_found_in_time_deletes_nothing():
    history = FakeHistory([("c", at(0.2), "something else")])
    assert delete_copy("the copy", SINCE, history, wait=0.05, gap=0.01) == NOT_FOUND
    assert history.deleted == [] and history.asked >= 2


@pytest.mark.parametrize("status", [HISTORY_OFF, REFUSED, FAILED])
def test_a_history_that_cannot_be_listed_is_reported_and_left_alone(status):
    history = FakeHistory([("b", at(0.3), "the copy")], status=status)
    assert delete_copy("the copy", SINCE, history, wait=0) == status
    assert history.deleted == []


def test_a_delete_windows_refuses_is_reported():
    history = FakeHistory([("b", at(0.3), "the copy")], deletes=False)
    assert delete_copy("the copy", SINCE, history, wait=0) == REFUSED


def test_an_error_from_windows_is_a_failure_not_a_crash():
    class Broken(FakeHistory):
        def items(self, timeout):
            raise OSError(-2147023170, "The remote procedure call failed.")

    assert delete_copy("the copy", SINCE, Broken(), wait=0) == FAILED
