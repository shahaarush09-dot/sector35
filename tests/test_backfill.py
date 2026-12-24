from datetime import date

import polars as pl

from s35.archive import partition_days, write_partition
from s35.backfill import backfill_prices
from s35.http import BlockedBySource, SourceFailed

FIRST, LAST = date(2026, 12, 14), date(2026, 12, 22)  # Seven sessions, one weekend


def day_of_prices(day):
    return pl.DataFrame({"symbol": ["A", "B"], "close": [98.76, 12.34]})


def run(root, fetch, have=frozenset(), first=FIRST, last=LAST):
    lines = []
    result = backfill_prices(first, last, root, fetch, have=have, say=lines.append)
    return result, lines


def test_every_session_is_stored_once_oldest_first(tmp_path):
    asked = []
    result, _ = run(tmp_path, lambda day: asked.append(day) or day_of_prices(day))
    assert asked == sorted(asked)
    assert len(asked) == result.stored == 7
    assert partition_days(tmp_path, "prices/daily") == set(asked)


def test_backfill_resumes_after_interruption(tmp_path):
    write_partition(tmp_path, "prices/daily", FIRST, day_of_prices(FIRST), key="symbol")
    asked = []
    result, _ = run(tmp_path, lambda day: asked.append(day) or day_of_prices(day))
    assert FIRST not in asked
    assert result.stored == 6


def test_days_the_nightly_job_already_holds_are_not_fetched_again(tmp_path):
    asked = []
    run(tmp_path, lambda day: asked.append(day) or day_of_prices(day), have={LAST})
    assert LAST not in asked


def test_days_older_than_the_plan_allows_are_skipped_not_fatal(tmp_path):
    def fetch(day):
        if day < date(2026, 12, 16):
            raise BlockedBySource("massive refused with 403")
        return day_of_prices(day)

    result, _ = run(tmp_path, fetch)
    assert result.too_old == 2
    assert result.stored == 5
    assert result.missing == []


def test_a_refusal_after_it_was_working_stops_at_once(tmp_path):
    asked = []

    def fetch(day):
        asked.append(day)
        if len(asked) > 2:
            raise BlockedBySource("massive refused with 401")
        return day_of_prices(day)

    result, _ = run(tmp_path, fetch)
    assert len(asked) == 3
    assert result.stopped


def test_never_being_let_in_stops_instead_of_asking_for_every_day(tmp_path):
    asked = []

    def fetch(day):
        asked.append(day)
        raise BlockedBySource("massive refused with 401")

    result, _ = run(tmp_path, fetch, first=date(2026, 1, 2))
    assert len(asked) == 30
    assert result.stopped


def test_one_bad_day_is_listed_and_the_rest_carry_on(tmp_path):
    def fetch(day):
        if day == date(2026, 12, 17):
            raise SourceFailed("massive failed 2 times")
        return day_of_prices(day)

    result, _ = run(tmp_path, fetch)
    assert result.missing == [date(2026, 12, 17)]
    assert result.stored == 6


def test_progress_never_shows_a_price(tmp_path):
    _, lines = run(tmp_path, day_of_prices)
    assert lines
    assert not any("98.76" in line or "12.34" in line for line in lines)
