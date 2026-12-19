"""The lookup history (#7, F5): the last 100 lookups of this run, newest first, in memory only."""

import builtins
from datetime import datetime

from realtime_subtitles.lookup.history import HISTORY_SIZE, Lookup, LookupHistory


def test_lookups_come_newest_first_with_their_time_text_and_translation():
    times = iter([datetime(2026, 12, 19, 14, 5, 12), datetime(2026, 12, 19, 14, 6)])
    history = LookupHistory(now=lambda: next(times))
    history.add("first", "第一")
    history.add("second", "第二")
    assert history.lookups() == [Lookup(datetime(2026, 12, 19, 14, 6), "second", "第二"),
                                 Lookup(datetime(2026, 12, 19, 14, 5, 12), "first", "第一")]


def test_only_the_last_100_are_kept():
    """URD open point 3."""
    assert HISTORY_SIZE == 100
    history = LookupHistory()
    for number in range(HISTORY_SIZE + 5):
        history.add(f"text {number}", f"translation {number}")
    kept = history.lookups()
    assert len(kept) == HISTORY_SIZE and kept[0].text == "text 104" and kept[-1].text == "text 5"


def test_each_change_is_told_so_an_open_window_can_follow():
    changed = []
    history = LookupHistory(changed=lambda: changed.append(len(history.lookups())))
    history.add("a", "b")
    history.add("c", "d")
    history.clear()
    assert changed == [1, 2, 0] and history.lookups() == []


def test_what_it_hands_out_is_a_copy_a_later_lookup_does_not_change():
    history = LookupHistory()
    history.add("a", "b")
    shown = history.lookups()
    history.add("c", "d")
    assert [lookup.text for lookup in shown] == ["a"]


def test_the_history_never_touches_the_disk(monkeypatch):
    """B1: lookups reach the disk only through the lookups file, while its saving is on (F6)."""
    def refuse(*args, **kwargs):
        raise AssertionError("the history opened a file")

    monkeypatch.setattr(builtins, "open", refuse)
    history = LookupHistory()
    history.add("4111 1111 1111 1111", "a card number")
    history.lookups()
    history.clear()
