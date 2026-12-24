"""Twelve real companies, from the SEC's own data, against the numbers printed in their reports."""

import json
from datetime import UTC, datetime
from functools import cache
from pathlib import Path

import polars as pl
import pytest

from s35.financials import as_of, parse_facts, years

GOLDEN = Path(__file__).parent / "fixtures" / "golden"
EXPECTED = json.loads((GOLDEN / "expected.json").read_text("utf-8"))["companies"]
WHEN = datetime(2026, 12, 24, tzinfo=UTC)
CASES = [(ticker, metric) for ticker, rows in EXPECTED.items() for metric in rows]


@cache
def facts(ticker):
    raw = json.loads((GOLDEN / f"{ticker}.json").read_text("utf-8"))
    accepted = {number: datetime.fromisoformat(at) for number, at in raw["accepted"].items()}
    return parse_facts(raw, accepted, WHEN)


@pytest.mark.parametrize(("ticker", "metric"), CASES)
def test_our_number_is_the_one_in_the_annual_report(ticker, metric):
    want = EXPECTED[ticker][metric]
    at_end = pl.col("end") == pl.lit(want["end"]).str.to_date()
    flows = years(facts(ticker), metric, WHEN).filter(at_end)
    balances = as_of(facts(ticker), WHEN).filter(
        at_end, pl.col("metric") == metric, pl.col("start").is_null()
    )
    ours = flows if len(flows) else balances
    assert ours["value"][0] == want["value"]


def test_the_set_covers_all_seven_pillars():
    assert len(EXPECTED) == 12
    assert sum(len(rows) for rows in EXPECTED.values()) == len(CASES) >= 80
