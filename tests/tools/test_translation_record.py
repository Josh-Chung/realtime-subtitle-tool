"""What translation did during a timing run: every attempt, and the translation line by ten minutes."""

from types import SimpleNamespace

import pytest

from realtime_subtitles.translation.provider import KeyRejected, ProviderError, RateLimited, Refused
from translation_record import OK, AttemptLog, attempt_summary, ended_by, translation_windows


class Scripted:
    """A provider that answers or fails as scripted."""
    name, label = "stub", "Stub"

    def __init__(self, results):
        self._results = iter(results)

    def translate(self, request, timeout):
        result = next(self._results)
        if isinstance(result, Exception):
            raise result
        return result


def test_each_attempt_is_kept_with_when_it_began_how_long_it_took_and_how_it_ended():
    times = iter([10.0, 10.4, 20.0, 25.0])
    log = AttemptLog(Scripted(["reply", ProviderError("ReadTimeout")]), clock=lambda: next(times))
    log.started = 5.0  # the run's start, on the same clock
    assert log.translate("request", 5.0) == "reply"
    with pytest.raises(ProviderError):  # the translator still sees the failure, and retries as TR8 says
        log.translate("request", 5.0)
    assert log.attempts == [(5.0, pytest.approx(0.4), OK), (15.0, 5.0, "ProviderError ReadTimeout")]
    assert (log.name, log.label) == ("stub", "Stub")  # the translator still sees the provider


@pytest.mark.parametrize("error, kept", [
    (ProviderError("ReadTimeout"), "ProviderError ReadTimeout"),  # a transport error, by its class name
    (ProviderError("500"), "ProviderError 500"),  # a server error, by its code
    (KeyRejected("401000"), "KeyRejected 401000"),
    (RateLimited(2.0), "RateLimited"),
    (Refused("empty translation"), "Refused"),
    (ProviderError("unreadable reply"), "ProviderError"),
    (ProviderError("We met today"), "ProviderError"),  # anything but a code or a class name is never kept (B1)
    (ValueError("Hello"), "ValueError"),  # an error no connector mapped: its type only
])
def test_an_attempt_that_failed_keeps_only_its_kind_and_code(error, kept):
    assert ended_by(error) == kept


def delay(arrived, seconds):
    return SimpleNamespace(arrived=arrived, seconds=seconds)


def test_the_translation_line_by_ten_minutes_counts_a_line_given_up_as_a_miss():
    translations = [delay(30.0, 0.3), delay(40.0, 2.0), delay(700.0, 0.2)]
    given_up = [50.0, 650.0, 660.0]
    attempts = [(29.0, 0.3, OK), (38.0, 2.0, OK), (45.0, 5.0, "ProviderError ReadTimeout"),
                (640.0, 5.0, "ProviderError ReadTimeout"), (699.0, 0.2, OK)]
    first, second = translation_windows(translations, given_up, attempts, target=1.5)
    assert first == {"from_minute": 0, "translated": 2, "not_translated": 1, "within": pytest.approx(1 / 3),
                     "p90": pytest.approx(1.83), "attempts": 3, "slow": 1, "failed": {"ProviderError ReadTimeout": 1}}
    assert second == {"from_minute": 10, "translated": 1, "not_translated": 2, "within": pytest.approx(1 / 3),
                      "p90": pytest.approx(0.2), "attempts": 2, "slow": 0, "failed": {"ProviderError ReadTimeout": 1}}


def test_ten_minutes_with_every_line_given_up_has_no_percentile():
    (only,) = translation_windows([], [100.0], [(95.0, 5.0, "RateLimited")], target=1.5)
    assert (only["within"], only["p90"], only["failed"]) == (0.0, None, {"RateLimited": 1})


def test_the_attempts_are_summed_up_by_how_they_ended():
    attempts = [(1.0, 0.2, OK), (2.0, 0.4, OK), (3.0, 1.8, OK), (4.0, 5.0, "ProviderError ReadTimeout"),
                (5.0, 0.1, "RateLimited"), (6.0, 5.0, "ProviderError ReadTimeout")]
    assert attempt_summary(attempts, target=1.5) == {
        "count": 6, "ok": 3, "ok_median": pytest.approx(0.4), "ok_p90": pytest.approx(1.52), "slow": 1,
        "failed": {"ProviderError ReadTimeout": 2, "RateLimited": 1}}
