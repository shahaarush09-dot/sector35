"""Market value from a licensed close and a public share count. Runs only in the private repo."""

from collections.abc import Iterable, Mapping
from datetime import date, datetime
from pathlib import Path
from typing import Any

import polars as pl

from s35.actions import SPLITS, share_factor
from s35.archive import partition_days, read_dataset, write_partition
from s35.calendar import new_york_time

PRICES, VALUES, SPLIT_EVENTS = "prices/daily", "market_value", "actions/splits"
# A foreign filer counts ordinary shares, and one US-traded ADR can stand for a part of one or for
# several. Without that ratio the value could be ten times wrong.
HOME_FORMS = ("10-K", "10-Q", "10-KT", "10-K/A", "10-Q/A", "10-QT")
SCHEMA = {
    "key": pl.String, "symbol": pl.String, "value": pl.Float64, "shares": pl.Float64,
    "shares_on": pl.Date, "shares_url": pl.String, "reason": pl.String, "source": pl.String,
    "period": pl.Date, "known_at": pl.Datetime("us", "UTC"), "fetched_at": pl.Datetime("us", "UTC"),
}  # fmt: skip


def _why_not(price: float | None, counted: Mapping[str, Any] | None, adr: bool) -> str | None:
    if not price:
        return "no closing price that day"
    if not counted:
        return "no share count in its SEC data"
    if counted["value"] is None:
        return f"share count {counted['reason']}"
    if adr or counted["form"] not in HOME_FORMS:
        return "a foreign company, and its ADR ratio isn't read yet"
    return None


def market_values(
    companies: Iterable[Mapping[str, Any]],
    figures: Iterable[Mapping[str, Any]],
    closes: pl.DataFrame,
    splits: pl.DataFrame,
    now: datetime,
) -> pl.DataFrame:
    counts = {f"cik:{f['cik']}": f for f in figures if f["metric"] == "shares_outstanding"}
    price = dict(closes.select("symbol", "close").iter_rows())
    day: date = closes["period"][0]
    # A close from before a split goes with the share count from before it.
    session = new_york_time(day, 20, 15)
    rows = []
    for company in companies:
        if company["left_on"] or not company["address"]:
            continue
        symbol, counted = company["ticker"], counts.get(company["key"])
        why = _why_not(price.get(symbol), counted, bool(company.get("adr")))
        row = dict.fromkeys(SCHEMA) | {
            "key": company["key"], "symbol": symbol, "reason": why, "source": "Massive and SEC",
            "period": day, "known_at": now, "fetched_at": now,
        }  # fmt: skip
        if counted and not why:
            on = date.fromisoformat(counted["period"])
            shares = counted["value"] * share_factor(splits, symbol, on, session)
            row |= {"value": price[symbol] * shares, "shares": shares, "shares_on": on,
                    "shares_url": counted["url"]}  # fmt: skip
        rows.append(row)
    return pl.DataFrame(rows, schema=SCHEMA)


def store_values(
    root: Path,
    companies: Iterable[Mapping[str, Any]],
    figures: Iterable[Mapping[str, Any]],
    now: datetime,
) -> str:
    """Values the newest stored session once. Returns counts only, never a price."""
    day = max(partition_days(root, PRICES))
    if day in partition_days(root, VALUES):
        return "already stored"
    closes = pl.read_parquet(root / PRICES / f"date={day}" / "part.parquet")
    splits = read_dataset(root, SPLIT_EVENTS)
    table = market_values(
        companies, figures, closes, pl.DataFrame(schema=SPLITS) if splits is None else splits, now
    )
    write_partition(root, VALUES, day, table, key="key")
    return f"{table['value'].count():,} of {table.height:,} valued"
