from datetime import UTC, date, datetime

import polars as pl
import pytest

from s35.actions import SPLITS
from s35.archive import partition_days, write_partition
from s35.market_value import market_values, store_values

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
            "period": period, "reason": reason, "url": "https://www.sec.gov/x"}  # fmt: skip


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
        ([shares(form="20-F")], closes(ACME=1.0), "ADR ratio"),
    ],
)
def test_a_missing_value_says_why(figures, prices, reason):
    row = one([company()], figures, prices)
    assert row["value"] is None
    assert reason in row["reason"]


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
    assert "ADR ratio" in row["reason"]
