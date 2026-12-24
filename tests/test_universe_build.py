from datetime import date

import polars as pl

from s35.universe.build import carry_dates, coverage, tables
from s35.universe.evidence import Records, judge
from s35.universe.gather import Company

ACME = Company("Acme Bio Inc", 1, "ACME", ("ACME",), "Nasdaq")
DAY = date(2026, 12, 23)


def built():
    funds = {"FUNDA": {"Acme Bio Inc", "Gone Health Inc"}}
    verdicts = judge([ACME], {1: "2834"}, {}, Records(trials={"Acme Bio": 2}, funds=funds))
    links = {"trial sponsor": "https://t.test?q=", "fund:FUNDA": "https://f.test"}
    return verdicts, funds, tables(verdicts, {1: "2834"}, links, DAY)


def test_every_signal_keeps_its_link():
    _, _, (companies, signals) = built()
    assert companies["status"].to_list() == ["confirmed"]
    assert signals["source_url"].null_count() == 0
    by_kind = dict(zip(signals["kind"], signals["source_url"], strict=True))
    assert by_kind["trial sponsor"] == "https://t.test?q=Acme%20Bio%20Inc"
    assert by_kind["fund holding"] == "https://f.test"
    assert by_kind["industry code"].endswith("CIK=0000000001")


def test_companies_that_are_not_healthcare_are_not_published():
    other = Company("Plain Steel Inc", 2, "STL", ("STL",), "NYSE")
    companies, _ = tables(judge([other], {2: "3312"}, {}, Records()), {2: "3312"}, {}, DAY)
    assert companies.is_empty()


def test_coverage_names_what_is_missing():
    verdicts, funds, _ = built()
    [row] = coverage(verdicts, funds, {})
    assert (row["fund"], row["held"], row["found"]) == ("FUNDA", 2, 1)
    assert row["missing"] == ["Gone Health Inc"]


def test_first_seen_is_kept_and_a_reused_symbol_is_a_new_company():
    _, _, (today, _) = built()
    before = today.with_columns(first_seen=pl.lit(date(2026, 1, 5)))
    assert carry_dates(before, today)["first_seen"].to_list() == [date(2026, 1, 5)]
    reused = before.with_columns(key=pl.lit("cik:999"))
    both = carry_dates(reused, today).sort("key")
    assert both.filter(pl.col("key") == "cik:1")["first_seen"].to_list() == [DAY]
    gone = both.filter(pl.col("key") == "cik:999")
    assert gone["last_seen"].to_list() == [DAY]
    assert gone["status"].to_list() == ["gone"]
