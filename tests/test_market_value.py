from datetime import UTC, date, datetime

import polars as pl
import pytest

from s35.actions import SPLITS
from s35.archive import partition_days, read_dataset, write_partition
from s35.market_value import market_values, store_values
from s35.tickers import ANSWERS, DATASET

DAY = date(2026, 12, 23)
NOW = datetime(2026, 12, 24, 6, tzinfo=UTC)
NONE = pl.DataFrame(schema=SPLITS)


def company(cik=1, ticker="ACME", **more):
    return {
        "key": f"cik:{cik}",
        "ticker": ticker,
        "address": "A5",
        "left_on": None,
        "adr": False,
    } | more


def shares(cik=1, value=1_000.0, form="10-Q", period="2026-10-30", reason=None):
    return {"cik": cik, "metric": "shares_outstanding", "value": value, "form": form,
            "period": period, "reason": reason, "url": "https://www.sec.gov/x",
            "known_at": f"{period}T12:00:00+00:00"}  # fmt: skip


def behind(value=10.0, cik=1, period="2026-04-01", reason=None):
    return {"cik": cik, "metric": "shares_per_us_share", "value": value, "form": "20-F",
            "period": period, "reason": reason, "url": "https://www.sec.gov/y"}  # fmt: skip


def split(on, frm=1.0, to=10.0, symbol="ACME"):
    known = datetime(2026, 1, 1, tzinfo=UTC)
    return pl.DataFrame(
        [{"id": str(on), "symbol": symbol, "effective_on": on, "split_from": frm, "split_to": to,
          "source": "Massive", "source_url": "x", "period": on, "known_at": known,
          "fetched_at": known}], schema=SPLITS)  # fmt: skip


def closes(**prices):
    return pl.DataFrame({"symbol": list(prices), "close": list(prices.values()),
                         "period": [DAY] * len(prices)})  # fmt: skip


def one(companies, figures, prices, splits=NONE):
    [row] = market_values(companies, figures, prices, splits, NOW).to_dicts()
    return row


def test_price_times_shares():
    row = one([company()], [shares()], closes(ACME=12.5))
    assert (row["value"], row["shares"], row["shares_on"]) == (
        12_500.0,
        1_000.0,
        date(2026, 10, 30),
    )


def test_a_split_since_the_share_count_is_counted():
    """Otherwise a 10-for-1 split would cut the company's value by nine tenths overnight."""
    split = {"id": "s", "symbol": "ACME", "effective_on": date(2026, 12, 1), "split_from": 1.0,
             "split_to": 10.0, "source": "Massive", "source_url": "x", "period": date(2026, 12, 1),
             "known_at": datetime(2026, 11, 1, tzinfo=UTC),
             "fetched_at": datetime(2026, 11, 1, tzinfo=UTC)}  # fmt: skip
    row = one([company()], [shares()], closes(ACME=1.25), pl.DataFrame([split], schema=SPLITS))
    assert row["value"] == 12_500.0


@pytest.mark.parametrize(
    ("figures", "prices", "reason"),
    [
        ([shares()], closes(OTHR=1.0), "no closing price"),
        ([], closes(ACME=1.0), "no share count"),
        (
            [shares(value=None, reason="last reported for 2010-06-30")],
            closes(ACME=1.0),
            "2010-06-30",
        ),
        ([shares(form="20-F")], closes(ACME=1.0), "hasn't been read"),
        (
            [shares(form="20-F"), behind(None, reason="doesn't say how many")],
            closes(ACME=1.0),
            "doesn't say how many",
        ),
    ],
)
def test_a_missing_value_says_why(figures, prices, reason):
    row = one([company()], figures, prices)
    assert row["value"] is None
    assert reason in row["reason"]


def test_a_foreign_count_is_divided_by_the_shares_behind_one_adr():
    """1,000 ordinary shares at 10 for each ADR are 100 ADRs."""
    figures = [shares(form="20-F"), behind(10.0)]
    row = one([company(adr=True)], figures, closes(ACME=12.5))
    assert (row["value"], row["shares"]) == (1_250.0, 100.0)
    half = one([company(adr=True)], [shares(form="20-F"), behind(0.5)], closes(ACME=12.5))
    assert half["value"] == 25_000.0


def test_an_adr_that_files_quarterly_needs_its_ratio_too():
    row = one([company(adr=True)], [shares(form="10-Q")], closes(ACME=1.0))
    assert row["value"] is None
    figures = [shares(form="10-Q"), behind(5.0)]
    assert one([company(adr=True)], figures, closes(ACME=1.0))["value"] == 200.0


def test_a_ratio_change_since_the_annual_report_counts_and_an_older_one_does_not():
    """Massive lists a ratio change as a split. The report already includes any before it."""
    figures = [shares(form="10-Q"), behind(10.0, period="2026-04-01")]
    listed = [company(adr=True)]
    after = one(listed, figures, closes(ACME=1.0), split(date(2026, 5, 1), 4.0, 1.0))
    before = one(listed, figures, closes(ACME=1.0), split(date(2026, 3, 1), 4.0, 1.0))
    assert (after["value"], before["value"]) == (25.0, 100.0)


def test_an_old_count_before_a_reverse_split_is_missing():
    """They reverse split because the price sank, and most have sold many shares since."""
    old = [shares(form="20-F", period="2025-12-31"), behind(1.0)]
    row = one([company()], old, closes(ACME=1.0), split(date(2026, 6, 1), 20.0, 1.0))
    assert row["value"] is None
    assert "reverse split" in row["reason"]
    # A 10-Q count is new enough to trust, and so is an old count with a normal split.
    recent = one([company()], [shares()], closes(ACME=1.0), split(date(2026, 11, 1), 20.0, 1.0))
    normal = one([company()], old, closes(ACME=1.0), split(date(2026, 6, 1), 1.0, 2.0))
    assert (recent["value"], normal["value"]) == (50.0, 2_000.0)


def test_a_yearly_count_already_includes_changes_from_before_it_was_filed():
    """AstraZeneca swapped every two ADRs for one share on 2026-02-02. Its count of ordinary shares
    is for December but was filed on the 24th, and the swap didn't change it."""
    count = shares(form="20-F", period="2025-12-31") | {"known_at": "2026-02-24T11:00:00+00:00"}
    figures = [count, behind(1.0)]
    swap = split(date(2026, 2, 2), 2.0, 1.0)
    assert one([company()], figures, closes(ACME=1.0), swap)["value"] == 1_000.0
    later = split(date(2026, 4, 1), 1.0, 2.0)
    assert one([company()], figures, closes(ACME=1.0), later)["value"] == 2_000.0


def test_a_reason_reads_as_a_sentence():
    said = "one of its share classes converts at a ratio we don't read"
    row = one([company()], [shares(value=None, reason=said)], closes(ACME=1.0))
    assert row["reason"] == said


def test_companies_that_left_or_have_no_subsector_are_not_valued():
    rows = [company(left_on="2026-12-01"), company(2, "TWO", address=None)]
    assert market_values(rows, [], closes(ACME=1.0), NONE, NOW).is_empty()


def test_a_night_is_stored_once_even_if_the_figures_change_later(tmp_path):
    write_partition(tmp_path, "prices/daily", DAY, closes(ACME=12.5), key="symbol")
    assert store_values(tmp_path, [company()], [shares()], NOW) == "1 of 1 valued"
    path = next(tmp_path.glob("market_value/date=*/part.parquet"))
    before = path.read_bytes()
    assert store_values(tmp_path, [company()], [shares(value=5.0)], NOW) == "already stored"
    assert path.read_bytes() == before
    assert partition_days(tmp_path, "market_value") == {DAY}


def test_a_split_under_the_old_ticker_still_counts(tmp_path):
    """Small companies often do a reverse split and change their name in the same month."""
    changed, days = date(2026, 12, 14), [date(2026, 12, n) for n in (9, 10, 11, 14, 15, 16)]
    for day in days:
        frame = closes(**{"OLD" if day < changed else "ACME": 2.0}).with_columns(period=pl.lit(day))
        write_partition(tmp_path, "prices/daily", day, frame, key="symbol")
    write_partition(tmp_path, "prices/daily", DAY, closes(ACME=2.0), key="symbol")
    known = datetime(2026, 12, 10, tzinfo=UTC)
    split = split_on(date(2026, 12, 10), known).with_columns(symbol=pl.lit("OLD"))
    write_partition(tmp_path, "actions/splits", DAY, split, key="id")
    told = [
        dict.fromkeys(ANSWERS)
        | {"id": ticker, "symbol": "ACME", "ticker": ticker, "on": on, "fetched_at": NOW}
        for ticker, on in (("OLD", date(2020, 1, 2)), ("ACME", changed))
    ]
    write_partition(tmp_path, DATASET, DAY, pl.DataFrame(told, schema=ANSWERS), key="id")
    store_values(tmp_path, [company()], [shares()], NOW)
    assert read_dataset(tmp_path, "market_value")["value"].to_list() == [20_000.0]


def split_on(day, known):
    return pl.DataFrame(
        [{"id": "s", "symbol": "ACME", "effective_on": day, "split_from": 1.0, "split_to": 10.0,
          "source": "Massive", "source_url": "x", "period": day, "known_at": known,
          "fetched_at": known}], schema=SPLITS,
    )  # fmt: skip


def test_a_split_that_starts_tomorrow_is_not_applied_to_last_nights_close():
    """The job runs after midnight on the split's own day, with the close from before it."""
    split = split_on(date(2026, 12, 24), datetime(2026, 12, 1, tzinfo=UTC))
    assert one([company()], [shares()], closes(ACME=12.5), split)["value"] == 12_500.0


def test_a_ticker_that_might_be_an_adr_is_not_valued():
    """With FINRA switched off, nobody can say. A guess could be several times too high."""
    assert one([company(adr=None)], [shares()], closes(ACME=12.5))["value"] is None


def test_an_adr_that_files_like_an_american_company_still_needs_its_ratio():
    """BeOne files 10-Qs and counts ordinary shares, but one ADR stands for several of them."""
    row = one([company(adr=True)], [shares()], closes(ACME=12.5))
    assert row["value"] is None
    assert "hasn't been read" in row["reason"]
