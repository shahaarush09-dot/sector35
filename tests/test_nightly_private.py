from datetime import UTC, date, datetime

import httpx
import polars as pl
import pytest

from s35 import nightly_private
from s35.archive import partition_days, read_dataset
from s35.http import BadPayload, SourceClient, SourceFailed
from s35.sources.massive import whole_market_day

AT = datetime(2026, 12, 23, 9, tzinfo=UTC)
HAVE_ALL = [date(2026, 12, d) for d in (18, 21, 22, 23, 24)]


def run_private(run_date, root, prices, trials):
    """A normal night: the run date is today."""
    return nightly_private.run_private(run_date, root, prices, trials, today=run_date)


def prices(day):
    return pl.DataFrame({"symbol": ["XLV"], "close": [123.45], "fetched_at": [AT]})


def trials(_day):
    return pl.DataFrame({"nct_id": ["NCT1"], "content_hash": ["a"], "fetched_at": [AT]})


def fail(_day):
    raise SourceFailed("massive refused with 403")


def test_first_night_fills_recent_sessions_and_trials(tmp_path):
    report = run_private(date(2026, 12, 23), tmp_path, prices, trials)
    assert report.ok
    assert max(partition_days(tmp_path, "prices/daily")) == date(2026, 12, 22)
    assert partition_days(tmp_path, "trials") == {date(2026, 12, 23)}


def test_holiday_skips_prices_but_runs_trials(tmp_path):
    for day in HAVE_ALL:
        run_private(day, tmp_path, prices, trials)
    run_private(date(2026, 12, 25), tmp_path, prices, trials)
    before = partition_days(tmp_path, "prices/daily")
    report = run_private(date(2026, 12, 26), tmp_path, fail, trials)
    assert report.ok
    assert partition_days(tmp_path, "prices/daily") == before
    assert any("no new session" in line for line in report.lines)


def test_same_night_twice_changes_nothing(tmp_path):
    run_private(date(2026, 12, 23), tmp_path, prices, trials)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*.parquet")}
    assert run_private(date(2026, 12, 23), tmp_path, fail, fail).ok
    assert {p: p.read_bytes() for p in tmp_path.rglob("*.parquet")} == before


def test_no_changed_trials_still_marks_the_night_as_done(tmp_path):
    run_private(date(2026, 12, 22), tmp_path, prices, trials)
    report = run_private(date(2026, 12, 23), tmp_path, prices, trials)
    assert report.ok
    assert read_dataset(tmp_path, "trials").height == 1
    assert any("0 new or changed" in line for line in report.lines)


def test_price_failure_does_not_stop_trials_but_fails_the_run(tmp_path):
    report = run_private(date(2026, 12, 23), tmp_path, fail, trials)
    assert not report.ok
    assert partition_days(tmp_path, "trials") == {date(2026, 12, 23)}


def test_logs_contain_counts_never_values(tmp_path, capsys):
    def crash(_day):
        raise RuntimeError("close was 123.45 key=SECRETVALUE")

    first = run_private(date(2026, 12, 23), tmp_path / "a", prices, trials)
    second = run_private(date(2026, 12, 23), tmp_path / "b", crash, crash)
    printed = capsys.readouterr().out + "\n".join(first.lines + second.lines)
    assert "123.45" not in printed
    assert "SECRETVALUE" not in printed


def market(rows, seen=None):
    def handler(request):
        if seen is not None:
            seen.append(request)
        return httpx.Response(200, json={"results": rows})

    return SourceClient("massive", 0, transport=httpx.MockTransport(handler))


ROW = {"T": "XLV", "o": 1.0, "h": 2.0, "l": 0.5, "c": 1.5, "v": 1e6, "vw": 1.4, "n": 9, "t": 1}


def test_closes_keep_source_and_time_known_but_not_the_key():
    frame = whole_market_day(date(2026, 12, 22), market([ROW] * 1), "SECRETVALUE", min_rows=1)
    row = frame.row(0, named=True)
    assert (row["symbol"], row["close"], row["otc"]) == ("XLV", 1.5, False)
    # The plan releases a day at 8:15 p.m. New York time.
    assert row["known_at"] == datetime(2026, 12, 23, 1, 15, tzinfo=UTC)
    assert "SECRETVALUE" not in str(frame.to_dicts())


def test_a_thin_market_answer_is_refused():
    with pytest.raises(BadPayload, match="1 row"):
        whole_market_day(date(2026, 12, 22), market([ROW]), "k")


def test_a_past_date_fills_prices_but_never_backdates_trials(tmp_path):
    report = nightly_private.run_private(
        date(2026, 12, 22), tmp_path, prices, trials, today=date(2026, 12, 23)
    )
    assert report.ok
    assert partition_days(tmp_path, "prices/daily")
    assert partition_days(tmp_path, "trials") == set()
    assert partition_days(tmp_path, "trials/runs") == set()
    assert any("only today" in line for line in report.lines)


def test_trials_run_first_because_a_missed_night_cannot_be_recovered(tmp_path):
    order = []

    def note(name, result):
        def call(day):
            order.append(name)
            return result(day)

        return call

    run_private(date(2026, 12, 23), tmp_path, note("prices", prices), note("trials", trials))
    assert order[0] == "trials"


def test_a_huge_backlog_is_worked_through_in_parts_and_says_so(tmp_path):
    run_private(date(2026, 9, 1), tmp_path, prices, trials)
    report = run_private(date(2026, 12, 23), tmp_path, prices, trials)
    assert not report.ok
    assert any("still missing" in line for line in report.lines)


def night(tmp_path, day=date(2026, 12, 23), **extra):
    return nightly_private.run_private(day, tmp_path, prices, trials, today=day, **extra)


def test_the_registrys_own_date_is_kept_with_each_run(tmp_path):
    """ClinicalTrials.gov asks anyone showing its data to say when it was processed."""
    night(tmp_path, registry_date=lambda: "2026-12-22T09:00:05")
    [run] = read_dataset(tmp_path, "trials/runs").to_dicts()
    assert run["registry_date"] == "2026-12-22T09:00:05"


def test_splits_are_stored_once_a_night_and_failures_dont_stop_prices(tmp_path):
    frame = pl.DataFrame({"id": ["s1"], "symbol": ["XLV"], "known_at": [AT], "fetched_at": [AT],
                          "source_url": ["x"]})  # fmt: skip
    report = night(tmp_path, actions={"splits": lambda _: frame, "dividends": fail})
    assert not report.ok
    assert partition_days(tmp_path, "actions/splits") == {date(2026, 12, 23)}
    assert partition_days(tmp_path, "prices/daily")
    again = night(tmp_path, actions={"splits": fail})
    assert again.ok
    assert "splits: tonight is already stored" in again.lines


def test_actions_are_skipped_for_a_past_date(tmp_path):
    report = nightly_private.run_private(
        date(2026, 12, 22), tmp_path, prices, trials,
        today=date(2026, 12, 23), actions={"splits": fail},
    )  # fmt: skip
    assert report.ok


def test_ticker_changes_are_read_after_prices_and_before_values(tmp_path):
    report = night(
        tmp_path,
        names=lambda root: f"{len(partition_days(root, 'prices/daily'))} days",
        value=lambda root: "done",
    )
    assert [line.split(":")[0] for line in report.lines[-2:]] == ["ticker changes", "market value"]


def test_a_failed_ticker_check_still_values_companies(tmp_path):
    report = night(tmp_path, names=fail, value=lambda root: "done")
    assert not report.ok
    assert report.lines[-1] == "market value: done"


def test_market_value_runs_last_and_logs_only_counts(tmp_path):
    report = night(tmp_path, value=lambda root: f"{len(partition_days(root, 'prices/daily'))} days")
    assert report.lines[-1].startswith("market value: ")
    assert "123.45" not in " ".join(report.lines)
