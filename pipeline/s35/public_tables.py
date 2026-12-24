"""Turns tonight's company list into public tables. No table here holds a price."""

from collections import defaultdict
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import polars as pl

from s35.calendar import NEW_YORK
from s35.http import SourceFailed
from s35.provenance import Provenance
from s35.publish.schemas import FigureRow
from s35.review import REVIEW, checked_by, read_answers
from s35.sources.share_counts import limit_for
from s35.universe.build import key_of
from s35.universe.changes import CorporateEvent, exit_of, open_deal
from s35.universe.gather import Company

SEC = "https://www.sec.gov/search-filings/edgar-application-programming-interfaces"
Rows = tuple[list[dict[str, Any]], Provenance]


def _read(universe: Path, name: str, day: date) -> tuple[pl.DataFrame, Provenance]:
    path = universe / f"{name}.parquet"
    if not path.exists():
        raise SourceFailed(f"the {name} table wasn't built")
    built = datetime.fromtimestamp(path.stat().st_mtime, UTC)
    if built.astimezone(NEW_YORK).date() < day:
        raise SourceFailed(f"the {name} table wasn't rebuilt tonight")
    origin = Provenance(
        source="SEC EDGAR, FDA, FINRA and ClinicalTrials.gov",
        source_url=SEC,
        period=str(day),
        known_at=built,
        fetched_at=built,
    )
    return pl.read_parquet(path), origin


def _history(universe: Path) -> dict[int, list[CorporateEvent]]:
    out: dict[int, list[CorporateEvent]] = defaultdict(list)
    path = universe / "events.parquet"
    if path.exists():
        for row in pl.read_parquet(path).iter_rows(named=True):
            out[row["cik"]].append(CorporateEvent(**row))
    return out


BANDS = ((10e9, "over $10B"), (2e9, "$2B to $10B"), (3e8, "$300M to $2B"), (0, "under $300M"))


def _sizes(universe: Path) -> dict[int, str]:
    """From the value of shares held by outsiders, which each 10-K states once a year. A market
    value would need a licensed price."""
    path = universe / "figures.parquet"
    if not path.exists():
        return {}
    stated = pl.read_parquet(path).filter(pl.col("metric") == "public_float", pl.col("value") > 0)
    return {
        cik: next(band for floor, band in BANDS if value >= floor)
        for cik, value in stated.select("cik", "value").iter_rows()
    }


def _markets(universe: Path) -> dict[str, dict[str, Any]]:
    """Tickers and exchange for every US-tickered company, including the ones that only their own
    filing shows to be healthcare."""
    path = universe / "everyone.parquet"
    rows = pl.read_parquet(path).to_dicts() if path.exists() else []
    return {key_of(Company(row["name"], row["cik"], row["primary"], (), None)): row for row in rows}


def _adrs(universe: Path) -> list[dict[str, Any]]:
    """What each foreign company's annual report says about its ADR."""
    path = universe / "adr.parquet"
    return pl.read_parquet(path).to_dicts() if path.exists() else []


def _gone(row: dict[str, Any]) -> dict[str, Any]:
    """A company that dropped off every list. Kept, so the record never forgets the losers."""
    unknown = ("address", "runner_up", "theme", "healthcare_share", "filing_url", "filed", "size")
    return dict.fromkeys(unknown) | {
        "key": row["key"],
        "name": row["name"],
        "ticker": row["primary"],
        "other_tickers": [s for s in row["symbols"] if s != row["primary"]],
        "exchange": row["exchange"],
        "adr": False,
        "finra_tickers": [],
        "finra_exchange": False,
        "status": "gone",
        "checked_by": None,
        "reasons": ["no longer has a US ticker on any list we read"],
        "first_seen": str(row["first_seen"]),
        "deal_pending": False,
        "deal_terms": None,
        "deal_url": None,
        "left_on": str(row["last_seen"]),
    }


def _status(row: dict[str, Any]) -> str:
    if row["address"] or row["confidence"] in ("exposure only", "corrected"):
        return str(row["confidence"])
    # One weak clue, such as a single device record, puts Fujitsu here. It isn't proof.
    return "one weak clue" if row["found_by"] == "review" else "no subsector yet"


def companies(universe: Path, day: date) -> Rows:
    placed, origin = _read(universe, "placements", day)
    listed = pl.read_parquet(universe / "companies.parquet")
    seen = {row["key"]: row for row in listed.iter_rows(named=True)}
    markets = _markets(universe)
    history = _history(universe)
    sizes = _sizes(universe)
    adrs = {row["cik"] for row in _adrs(universe) if row["adr"]}
    answers = read_answers(REVIEW)
    rows = [
        _gone(row)
        for row in listed.filter(pl.col("status") == "gone").iter_rows(named=True)
        if row["last_seen"]
    ]
    for row in placed.iter_rows(named=True):
        if row["confidence"] == "not healthcare":
            continue
        market = markets.get(row["key"], {})
        more = seen.get(row["key"]) or market
        cik = int(row["key"][4:]) if row["key"].startswith("cik:") else 0
        past = history.get(cik, [])
        gone = exit_of(past)
        deal = open_deal(past, datetime.now(UTC))
        first = more.get("first_seen")
        rows.append(
            {
                "key": row["key"],
                "name": row["name"],
                "ticker": row["primary"],
                "other_tickers": [s for s in more.get("symbols", []) if s != row["primary"]],
                "exchange": more.get("exchange"),
                "adr": bool(market.get("adr")) or cik in adrs,
                "finra_tickers": market.get("finra_tickers") or [],
                "finra_exchange": bool(market.get("finra_exchange")),
                "address": row["address"],
                "status": _status(row),
                "checked_by": checked_by(answers.get(row["key"]), row["address"]),
                "reasons": row["reasons"],
                "runner_up": row["runner_up"],
                "theme": row["theme"],
                "healthcare_share": row["healthcare_share"],
                "filing_url": row["source_url"],
                "filed": row["filed"],
                "first_seen": str(first) if first else None,
                "size": sizes.get(cik),
                "deal_pending": deal is not None,
                "deal_terms": (deal.detail or None) if deal else None,
                "deal_url": deal.source_url if deal else None,
                "left_on": str(gone.effective_on) if gone else None,
            }
        )
    return sorted(rows, key=lambda r: (r["ticker"], r["key"])), origin


def _front_page_row(
    read: dict[str, Any], metric: str, value: float | None, on: date | None, reason: str | None
) -> dict[str, Any]:
    """A figure read from a front page, in the same shape as the ones from the SEC's feed."""
    return dict.fromkeys(FigureRow.model_fields) | {
        "cik": read["cik"],
        "metric": metric,
        "value": value,
        "unit": "shares",
        "period": str(on) if on else None,
        "worked_out": False,
        "form": read["form"],
        "known_at": read["known_at"],
        "fetched_at": read["fetched_at"],
        "url": read["source_url"],
        "reason": reason,
    }


def _front_page_counts(universe: Path, day: date) -> list[dict[str, Any]]:
    """Share counts for companies whose classes keep them out of the SEC's feed."""
    path = universe / "share_counts.parquet"
    rows = []
    for read in pl.read_parquet(path).to_dicts() if path.exists() else []:
        value, on, reason = read["value"], read["counted_on"], read["reason"]
        if on and day - on > limit_for(read["form"]):
            value, reason = None, f"last reported for {on}"
        row = _front_page_row(read, "shares_outstanding", value, on, reason)
        rows.append(row | {"basis": "balance", "worked_out": read["classes"] > 1})
    return rows


def figures(universe: Path, day: date) -> Rows:
    table, origin = _read(universe, "figures", day)
    # A figure a company never reports is absent here, and the page says so.
    kept = table.filter(
        pl.col("value").is_not_null() | ~pl.col("reason").str.starts_with("not in this")
    )
    rows = kept.drop("source").rename({"source_url": "url"}).to_dicts()
    counted = _front_page_counts(universe, day)
    answered = {row["cik"] for row in counted}
    rows = [
        row
        for row in rows
        if row["metric"] != "shares_outstanding"
        or row["value"] is not None
        or row["cik"] not in answered
    ]
    have = {row["cik"] for row in rows if row["metric"] == "shares_outstanding"}
    rows += [row for row in counted if row["cik"] not in have]
    rows += [
        _front_page_row(adr, "shares_per_us_share", adr["value"], adr["filed"], adr["reason"])
        for adr in _adrs(universe)
    ]
    rows.sort(key=lambda row: (row["cik"], row["metric"]))
    for row in rows:
        for name in ("known_at", "fetched_at"):
            row[name] = row[name].isoformat() if row[name] else None
    return rows, origin


def events(universe: Path, day: date) -> Rows:
    table, origin = _read(universe, "events", day)
    rows = [
        {
            "cik": row["cik"],
            "kind": row["kind"],
            "date": str(row["effective_on"]),
            "announced_at": row["announced_at"].isoformat(),
            "detail": row["detail"],
            "confirmed": row["confirmed"],
            "url": row["source_url"],
        }
        for row in table.iter_rows(named=True)
    ]
    return rows, origin


def gaps(universe: Path, day: date) -> Rows:
    table, origin = _read(universe, "gaps", day)
    return table.rename({"source_url": "url"}).to_dicts(), origin


def coverage(universe: Path, day: date) -> Rows:
    table, origin = _read(universe, "coverage", day)
    columns = ["found_in", "expected", "on_list", "source_url"]
    return table.select(columns).rename({"source_url": "url"}).to_dicts(), origin
