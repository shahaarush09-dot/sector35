import json
import os
from datetime import UTC, date, datetime

import polars as pl
import pytest
from pydantic import ValidationError

from s35.http import SourceFailed
from s35.nightly_public import run_public, universe_sources
from s35.public_tables import companies, coverage, events, figures, gaps
from s35.publish.check import check_public
from s35.publish.schemas import CompanyRow, FigureRow

DAY = date(2026, 12, 24)
NOW = datetime(2026, 12, 24, 9, tzinfo=UTC)
FILING = "https://www.sec.gov/Archives/edgar/data/1/a.htm"


@pytest.fixture
def universe(tmp_path):
    base = {
        "found_by": "confirmed",
        "runner_up": None,
        "theme": None,
        "healthcare_share": None,
        "revenue": 9.0,
        "revenue_year": 2025,
        "healthcare_words": 30.0,
        "source_url": FILING,
        "filed": "2026-02-20",
        "reasons": ["industry code 2834"],
    }
    rows = [
        {
            "key": "cik:1",
            "name": "Bought Co",
            "primary": "BGHT",
            "address": "A5",
            "confidence": "high",
        },
        {
            "key": "cik:2",
            "name": "Steel Co",
            "primary": "STL",
            "address": None,
            "confidence": "not healthcare",
        },
        {
            "key": "name:csl",
            "name": "CSL",
            "primary": "CSLLY",
            "address": None,
            "confidence": "review",
        },
        {
            "key": "name:dhl",
            "name": "DHL",
            "primary": "DHLGY",
            "address": None,
            "confidence": "review",
            "found_by": "review",
        },
    ]
    pl.DataFrame([base | row for row in rows]).write_parquet(tmp_path / "placements.parquet")
    pl.DataFrame(
        [
            {
                "key": "cik:1",
                "name": "Bought Co",
                "primary": "BGHT",
                "symbols": ["BGHT"],
                "exchange": "NYSE",
                "first_seen": date(2026, 12, 23),
                "last_seen": date(2026, 12, 24),
                "status": "confirmed",
            },
            {
                "key": "name:gone",
                "name": "Gone Co",
                "primary": "GONE",
                "symbols": ["GONE"],
                "exchange": "NYSE",
                "first_seen": date(2026, 12, 1),
                "last_seen": date(2026, 12, 20),
                "status": "gone",
            },
            {
                "key": "name:csl",
                "name": "CSL",
                "primary": "CSLLY",
                "symbols": ["CSLLY"],
                "exchange": "OTC",
                "first_seen": date(2026, 12, 23),
            },
        ]
    ).write_parquet(tmp_path / "companies.parquet")
    pl.DataFrame(
        [
            {
                "cik": 1,
                "kind": "deal announced",
                "announced_at": datetime(2026, 12, 1, 21, tzinfo=UTC),
                "effective_on": date(2026, 12, 1),
                "detail": "$9.00 in cash per share",
                "source_url": FILING,
                "until": datetime(2028, 6, 1, tzinfo=UTC),
                "confirmed": True,
            },
        ]
    ).write_parquet(tmp_path / "events.parquet")
    pl.DataFrame(
        [
            {
                "cik": 1,
                "metric": "revenue",
                "value": 40.0,
                "unit": "USD",
                "period": "2025-10-01/2026-09-30",
                "basis": "last four quarters",
                "worked_out": False,
                "tag": "Revenues",
                "form": "10-Q",
                "known_at": NOW,
                "source": "SEC",
                "source_url": FILING,
                "fetched_at": NOW,
                "reason": None,
            },
            {
                "cik": 1,
                "metric": "public_float",
                "value": 9e8,
                "unit": "USD",
                "period": "2025-06-30",
                "basis": "balance",
                "worked_out": False,
                "tag": "EntityPublicFloat",
                "form": "10-Q",
                "known_at": NOW,
                "source": "SEC",
                "source_url": FILING,
                "fetched_at": NOW,
                "reason": None,
            },
            {
                "cik": 1,
                "metric": "equity",
                "value": None,
                "unit": None,
                "period": None,
                "basis": None,
                "worked_out": None,
                "tag": None,
                "form": None,
                "known_at": None,
                "source": "SEC",
                "source_url": FILING,
                "fetched_at": None,
                "reason": "last reported for 2015-06-30",
            },
            {
                "cik": 1,
                "metric": "premiums",
                "value": None,
                "unit": None,
                "period": None,
                "basis": None,
                "worked_out": None,
                "tag": None,
                "form": None,
                "known_at": None,
                "source": "SEC",
                "source_url": FILING,
                "fetched_at": None,
                "reason": "not in this company's SEC data",
            },
        ]
    ).write_parquet(tmp_path / "figures.parquet")
    pl.DataFrame(
        [{"name": "Lost Co", "found_in": "fund XBI", "reason": "", "source_url": ""}]
    ).write_parquet(tmp_path / "gaps.parquet")
    pl.DataFrame(
        [{"found_in": "fund XBI", "expected": 158, "on_list": 157, "source_url": FILING}]
    ).write_parquet(tmp_path / "coverage.parquet")
    return tmp_path


def test_companies_carry_their_reasons_and_pending_deals(universe):
    rows, origin = companies(universe, DAY)
    assert [(r["ticker"], r["address"], r["status"]) for r in rows] == [
        ("BGHT", "A5", "high"),
        ("CSLLY", None, "no subsector yet"),
        ("DHLGY", None, "one weak clue"),
        ("GONE", None, "gone"),
    ]
    assert rows[3]["left_on"] == "2026-12-20"  # Kept as a tombstone, with the last day it was seen
    assert rows[0]["size"] == "$300M to $2B"
    assert rows[1]["size"] is None
    assert rows[0]["deal_pending"] is True
    assert (rows[0]["deal_terms"], rows[0]["deal_url"]) == ("$9.00 in cash per share", FILING)
    assert rows[1]["deal_terms"] is None
    assert rows[0]["filing_url"] == FILING
    assert origin.period == "2026-12-24"
    assert all(CompanyRow.model_validate(row) for row in rows)


def test_a_company_found_by_its_filing_alone_still_shows_its_exchange(universe):
    """CareTrust has an odd industry code, so only its own 10-K brings it in."""
    pl.DataFrame(
        [{"name": "DHL", "cik": None, "primary": "DHLGY", "symbols": ["DHLGY", "DPSTF"],
          "exchange": "OTC"}],
        schema_overrides={"cik": pl.Int64},
    ).write_parquet(universe / "everyone.parquet")  # fmt: skip
    listed = pl.read_parquet(universe / "companies.parquet")
    listed.filter(pl.col("key") != "name:dhl").write_parquet(universe / "companies.parquet")
    [row] = [r for r in companies(universe, DAY)[0] if r["key"] == "name:dhl"]
    assert (row["exchange"], row["other_tickers"]) == ("OTC", ["DPSTF"])


def test_a_figure_that_was_never_reported_is_left_out_but_an_old_one_says_when(universe):
    rows, _ = figures(universe, DAY)
    assert [(r["metric"], r["value"], r["reason"]) for r in rows] == [
        ("equity", None, "last reported for 2015-06-30"),
        ("public_float", 9e8, None),
        ("revenue", 40.0, None),
    ]


def _adr(universe, **more):
    row = {
        "cik": 1, "adr": True, "value": 0.5, "reason": None, "form": "20-F",
        "filed": date(2026, 2, 17), "source_url": FILING, "known_at": NOW, "fetched_at": NOW,
    }  # fmt: skip
    pl.DataFrame([row | more], schema_overrides={"value": pl.Float64, "reason": pl.String}
                 ).write_parquet(universe / "adr.parquet")  # fmt: skip


def test_the_shares_behind_one_adr_are_published_with_their_filing(universe):
    before, _ = figures(universe, DAY)
    _adr(universe)
    rows, _ = figures(universe, DAY)
    [row] = [r for r in rows if r["metric"] == "shares_per_us_share"]
    assert len(rows) == len(before) + 1
    assert (row["value"], row["period"], row["url"]) == (0.5, "2026-02-17", FILING)
    assert FigureRow.model_validate(row)
    _adr(universe, value=None, reason="its annual report doesn't mention its ADR")
    rows, _ = figures(universe, DAY)
    assert "doesn't mention" in next(
        r["reason"] for r in rows if r["metric"] == "shares_per_us_share"
    )


def _count(universe, **more):
    row = {
        "cik": 1, "value": 103_447_859.0, "counted_on": date(2026, 10, 22), "reason": None,
        "adr": False, "classes": 2, "form": "10-Q", "source_url": FILING, "known_at": NOW,
        "fetched_at": NOW,
    }  # fmt: skip
    pl.DataFrame([row | more], schema_overrides={"value": pl.Float64, "reason": pl.String}
                 ).write_parquet(universe / "share_counts.parquet")  # fmt: skip


def _shares(universe):
    rows = [r for r in figures(universe, DAY)[0] if r["metric"] == "shares_outstanding"]
    assert len(rows) == 1  # Never two answers to the same question
    return rows[0]


def test_a_count_read_from_the_front_page_fills_the_gap_in_the_secs_feed(universe):
    _count(universe)
    row = _shares(universe)
    assert (row["value"], row["period"], row["form"]) == (103_447_859, "2026-10-22", "10-Q")
    assert (row["worked_out"], row["url"]) == (True, FILING)  # Two classes added up
    assert FigureRow.model_validate(row)


def test_a_front_page_that_does_not_help_leaves_its_reason(universe):
    _count(universe, value=None, counted_on=None, reason="one of its share classes converts")
    assert "converts" in _shares(universe)["reason"]


def test_an_old_front_page_count_is_missing_too(universe):
    _count(universe, counted_on=date(2024, 12, 31), form="20-F")
    row = _shares(universe)
    assert (row["value"], row["reason"]) == (None, "last reported for 2024-12-31")


def test_a_filing_can_show_that_a_ticker_is_an_adr(universe):
    """Nasdaq's list cuts long titles short, and Novartis lost the word."""
    assert companies(universe, DAY)[0][0]["adr"] is False
    _adr(universe)
    assert next(r for r in companies(universe, DAY)[0] if r["key"] == "cik:1")["adr"] is True


def test_events_gaps_and_coverage_are_published(universe):
    assert events(universe, DAY)[0][0]["kind"] == "deal announced"
    assert gaps(universe, DAY)[0][0]["reason"] == ""
    assert coverage(universe, DAY)[0] == [
        {"found_in": "fund XBI", "expected": 158, "on_list": 157, "url": FILING}
    ]


def test_last_nights_table_is_not_passed_off_as_tonights(universe):
    """The cloud job restores last night's tables first, so a failed step would leave one behind."""
    built = datetime(2026, 12, 23, 6, tzinfo=UTC).timestamp()
    os.utime(universe / "placements.parquet", (built, built))
    with pytest.raises(SourceFailed, match="wasn't rebuilt tonight"):
        companies(universe, DAY)


def test_every_table_passes_the_publish_check(universe, tmp_path_factory):
    out = tmp_path_factory.mktemp("public")
    run_public(DAY, out, tmp_path_factory.mktemp("last"), universe_sources(universe))
    assert check_public(out) == []
    manifest = json.loads((out / "v0/manifest.json").read_text(encoding="utf-8"))
    assert {s["id"]: s["state"] for s in manifest["sources"]} == dict.fromkeys(
        ["companies", "figures", "events", "gaps", "coverage"], "fresh"
    )


def test_a_price_cannot_ride_along():
    row = {"ticker": "BGHT", "price": 12.5}
    with pytest.raises(ValidationError):
        CompanyRow.model_validate(row)
    with pytest.raises(ValidationError):
        FigureRow.model_validate({"cik": 1, "metric": "market_value", "value": 5.0})


def test_a_corrected_company_says_so_whether_it_was_moved_or_taken_out(universe):
    """A supplement maker taken out by hand must not read as healthcare with no filing."""
    note = ["corrected by Claude on 2026-12-24: Sells supplements."]
    placed = pl.read_parquet(universe / "placements.parquet").to_dicts()
    moved = placed[0] | {"confidence": "corrected", "reasons": note, "address": "C7"}
    out = placed[3] | {"confidence": "corrected", "reasons": note}
    pl.DataFrame([moved, out], schema_overrides={"address": pl.String}).write_parquet(
        universe / "placements.parquet"
    )
    rows = [CompanyRow.model_validate(row) for row in companies(universe, DAY)[0]]
    assert [(r.ticker, r.address, r.status) for r in rows if r.status != "gone"] == [
        ("BGHT", "C7", "corrected"),
        ("DHLGY", None, "corrected"),
    ]


def test_each_company_says_who_checked_its_subsector(universe, tmp_path, monkeypatch):
    saved = tmp_path / "review.json"
    saved.write_text('{"_note": "x", "cik:1": {"shown": "A5", "answer": "A5", "by": "Claude"}}')
    monkeypatch.setattr("s35.public_tables.REVIEW", saved)
    rows = [CompanyRow.model_validate(row) for row in companies(universe, DAY)[0]]
    assert {r.ticker: r.checked_by for r in rows if r.status != "gone"} == {
        "BGHT": "Claude",
        "CSLLY": None,
        "DHLGY": None,
    }
