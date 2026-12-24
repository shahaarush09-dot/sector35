"""Market value from a Massive close and a reported share count. Runs in the private repo."""

from collections.abc import Iterable, Mapping
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import polars as pl

from s35.actions import SPLITS, share_factor
from s35.archive import partition_days, read_dataset, write_partition
from s35.calendar import NEW_YORK, new_york_time
from s35.tickers import listings, stored_spans, under_todays_ticker

PRICES, VALUES, SPLIT_EVENTS = "prices/daily", "market_value", "actions/splits"
# A foreign filer counts ordinary shares, and one US-traded ADR can stand for a part of one or for
# thousands. So everyone else needs a ratio from s35.sources.adr.
HOME_FORMS = ("10-K", "10-Q", "10-KT", "10-K/A", "10-Q/A", "10-QT")
SCHEMA = {
    "key": pl.String, "symbol": pl.String, "value": pl.Float64, "shares": pl.Float64,
    "shares_on": pl.Date, "shares_url": pl.String, "reason": pl.String, "source": pl.String,
    "period": pl.Date, "known_at": pl.Datetime("us", "UTC"), "fetched_at": pl.Datetime("us", "UTC"),
}  # fmt: skip


# Past this age, a count from before a reverse split is no use. The price sank first, and most of
# these companies have sold many shares since.
OLD_COUNT = timedelta(days=200)
# One for two isn't a rescue. AstraZeneca shows up as one because it swapped two ADRs for a share.
HARMLESS = 0.5


def _why_not(
    price: float | None,
    counted: Mapping[str, Any] | None,
    ratio: Mapping[str, Any] | None,
    foreign: bool,
) -> str | None:
    if not price:
        return "no closing price that day"
    if not counted:
        return "no share count in its SEC data"
    if counted["value"] is None:
        old = counted["reason"].startswith("last reported")
        return f"share count {counted['reason']}" if old else counted["reason"]
    if foreign and not ratio:
        return "a foreign company, and the number of shares behind its ticker hasn't been read"
    if foreign and ratio and ratio["value"] is None:
        return f"a foreign company, and {ratio['reason']}"
    return None


def market_values(
    companies: Iterable[Mapping[str, Any]],
    figures: Iterable[Mapping[str, Any]],
    closes: pl.DataFrame,
    splits: pl.DataFrame,
    now: datetime,
) -> pl.DataFrame:
    counts, ratios = {}, {}
    for figure in figures:
        if figure["metric"] == "shares_outstanding":
            counts[f"cik:{figure['cik']}"] = figure
        elif figure["metric"] == "shares_per_us_share":
            ratios[f"cik:{figure['cik']}"] = figure
    price = dict(closes.select("symbol", "close").iter_rows())
    day: date = closes["period"][0]
    # A close from before a split goes with the share count from before it.
    session = new_york_time(day, 20, 15)
    rows = []
    for company in companies:
        if company["left_on"] or not company["address"]:
            continue
        symbol, counted = company["ticker"], counts.get(company["key"])
        ratio, adr = ratios.get(company["key"]), company["adr"] is not False
        foreign = adr or bool(counted and counted["form"] not in HOME_FORMS)
        why = _why_not(price.get(symbol), counted, ratio, foreign)
        factor = behind = 1.0
        if counted and not why:
            on = date.fromisoformat(counted["period"])
            if share_factor(splits, symbol, on, session) < HARMLESS and day - on > OLD_COUNT:
                why = f"it did a reverse split after its last share count, from {on}"
            if foreign and ratio:
                behind = ratio["value"]
            # A yearly report is filed months after the day it counts, and both its count and its
            # ratio already include every change in between.
            since = on
            if adr and ratio:
                since = date.fromisoformat(ratio["period"])
            elif foreign:
                since = datetime.fromisoformat(counted["known_at"]).astimezone(NEW_YORK).date()
            factor = share_factor(splits, symbol, since, session)
        row = dict.fromkeys(SCHEMA) | {
            "key": company["key"], "symbol": symbol, "reason": why, "source": "Massive and SEC",
            "period": day, "known_at": now, "fetched_at": now,
        }  # fmt: skip
        if counted and not why:
            shares = counted["value"] / behind * factor
            row |= {"value": price[symbol] * shares, "shares": shares, "shares_on": on,
                    "shares_url": counted["url"]}  # fmt: skip
        rows.append(row)
    return pl.DataFrame(rows, schema=SCHEMA)


def store_values(
    root: Path,
    companies: Iterable[Mapping[str, Any]],
    figures: Iterable[Mapping[str, Any]],
    now: datetime,
    events: Iterable[Mapping[str, Any]] = (),
) -> str:
    """Values the newest stored session once. Returns counts only, never a price."""
    day = max(partition_days(root, PRICES))
    if day in partition_days(root, VALUES):
        return "already stored"
    closes = pl.read_parquet(root / PRICES / f"date={day}" / "part.parquet")
    splits = read_dataset(root, SPLIT_EVENTS)
    if splits is None:
        splits = pl.DataFrame(schema=SPLITS)
    companies = list(companies)
    changes = stored_spans(root, listings(companies, events))
    # A reverse split and a new name often come together, and the split keeps the old ticker.
    splits = under_todays_ticker(splits, changes, day="effective_on")
    table = market_values(companies, figures, closes, splits, now)
    write_partition(root, VALUES, day, table, key="key")
    return f"{table['value'].count():,} of {table.height:,} valued"
