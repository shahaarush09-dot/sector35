"""Splits and dividends. Stored prices are never changed: a split is applied when they are read."""

from datetime import date, datetime
from math import prod
from pathlib import Path

import polars as pl

from s35.archive import VOLATILE, read_dataset, write_partition
from s35.calendar import NEW_YORK

COMMON = {
    "source": pl.String, "source_url": pl.String, "period": pl.Date,
    "known_at": pl.Datetime("us", "UTC"), "fetched_at": pl.Datetime("us", "UTC"),
}  # fmt: skip
SPLITS = {
    "id": pl.String, "symbol": pl.String, "effective_on": pl.Date, "split_from": pl.Float64,
    "split_to": pl.Float64,
} | COMMON  # fmt: skip
DIVIDENDS = {
    "id": pl.String, "symbol": pl.String, "effective_on": pl.Date, "amount": pl.Float64,
    "currency": pl.String, "kind": pl.String, "pay_date": pl.Date,
} | COMMON  # fmt: skip
# When we heard about it isn't part of what it says.
TIMES = [*VOLATILE, "known_at", "source_url"]


def store_new(root: Path, dataset: str, day: date, tonight: pl.DataFrame) -> int:
    """Keeps every version of an action, since a company can move the date of a split."""
    stored = read_dataset(root, dataset)
    if stored is not None:
        newest = stored.sort("fetched_at").unique("id", keep="last")
        same = [name for name in tonight.columns if name not in TIMES]
        tonight = tonight.join(newest.select(same), on=same, how="anti", nulls_equal=True)
    if tonight.height:
        write_partition(root, dataset, day, tonight, key="id")
    return tonight.height


def _in_force(splits: pl.DataFrame, as_of: datetime) -> pl.DataFrame:
    """Splits that had been announced, and had happened, at that moment."""
    return (
        splits.filter(pl.col("known_at") <= as_of)
        .sort("known_at")
        .unique("id", keep="last")
        .filter(pl.col("effective_on") <= as_of.astimezone(NEW_YORK).date())
    )


def adjusted(prices: pl.DataFrame, splits: pl.DataFrame, as_of: datetime) -> pl.DataFrame:
    """Prices restated for every split since, as someone reading at `as_of` would have seen them."""
    known = _in_force(splits, as_of).select(
        "symbol", "effective_on", ratio=pl.col("split_from") / pl.col("split_to")
    )
    rows = prices.with_row_index("_row")
    factor = (
        rows.select("_row", "symbol", "period")
        .join(known, on="symbol")
        .filter(pl.col("effective_on") > pl.col("period"))
        .group_by("_row")
        .agg(factor=pl.col("ratio").product())
    )
    money = [c for c in ("open", "high", "low", "close", "vwap") if c in prices.columns]
    scale = pl.col("factor").fill_null(1.0)
    return (
        rows.join(factor, on="_row", how="left", maintain_order="left")
        .with_columns(
            *(pl.col(name) * scale for name in money),
            *(pl.col(name) / scale for name in ("volume",) if name in prices.columns),
        )
        .select(prices.columns)
    )


def share_factor(splits: pl.DataFrame, symbol: str, counted_on: date, as_of: datetime) -> float:
    """What to multiply a share count by, for splits since the day it was counted."""
    since = _in_force(splits, as_of).filter(
        pl.col("symbol") == symbol, pl.col("effective_on") > counted_on
    )
    return prod(to / frm for frm, to in since.select("split_from", "split_to").iter_rows())
