"""Which ticker each company used on each day, so a new name doesn't cut its history in two.

Prices are stored under the ticker of the day. A reused ticker is the opposite trap: RNA's older
prices belong to Avidity, not to the company called RNA now. Massive lists ticker changes, but some
are wrong, so a change counts only when our own prices or an SEC listing agree."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any

import polars as pl

from s35.actions import COMMON
from s35.archive import partition_days, read_dataset, write_partition
from s35.http import SourceFailed

PRICES, DATASET = "prices/daily", "actions/ticker_events"
ANSWERS = {
    "id": pl.String, "symbol": pl.String, "ticker": pl.String, "on": pl.Date, "figi": pl.String,
    "cik": pl.Int64,
} | COMMON  # fmt: skip
SPANS = {"symbol": pl.String, "ticker": pl.String, "since": pl.Date, "until": pl.Date}
# A thinly traded stock can go a few sessions without a price.
NEAR = timedelta(days=10)
# A new listing is registered with the SEC a little before or after its first trade.
LISTING = timedelta(days=60)
# Longer than any holiday.
HOLE = timedelta(days=14)

Dates = Sequence[date]
Listings = Mapping[str, Dates]


def listings(
    companies: Iterable[Mapping[str, Any]], events: Iterable[Mapping[str, Any]]
) -> dict[str, list[date]]:
    """The days each company registered a listing or was split off, by today's ticker."""
    ticker = {row["key"]: row["ticker"] for row in companies}
    out: dict[str, list[date]] = {}
    for event in events:
        symbol = ticker.get(f"cik:{event['cik']}")
        if symbol and event["kind"] in ("listed", "separated from its parent"):
            out.setdefault(symbol, []).append(date.fromisoformat(event["date"]))
    return out


def _days(trades: pl.DataFrame) -> dict[str, list[date]]:
    grouped = trades.group_by("symbol").agg(pl.col("period").unique().sort())
    return dict(grouped.iter_rows())


def suspects(symbols: Iterable[str], trades: pl.DataFrame, listings: Listings) -> list[str]:
    """Tickers that start late, have a hole, or were listed after their first price."""
    start = trades["period"].min()
    days = _days(trades)
    out = []
    for symbol in dict.fromkeys(symbols):
        seen = days.get(symbol)
        if not seen:
            continue
        hole = any(b - a > HOLE for a, b in pairwise(seen))
        relisted = any(on - NEAR > seen[0] for on in listings.get(symbol, ()))
        if seen[0] > start or hole or relisted:
            out.append(symbol)
    return out


def _trades(root: Path, symbols: Iterable[str]) -> pl.DataFrame:
    paths = sorted((root / PRICES).glob("date=*/part.parquet"))
    seen = pl.scan_parquet(paths).select("symbol", "period")
    return seen.filter(pl.col("symbol").is_in(list(symbols))).collect()


def _change(
    old: Sequence[date], new: Sequence[date], said: date | None, until: date | None
) -> date | None:
    """The day one ticker stopped and the next one started, if our prices show it. Massive's date
    is tried first. Some of its dates are wrong, and it leaves out letters added in a bankruptcy."""
    if until:  # Each ticker may have come back later, as someone else or as the same company
        old, new = [d for d in old if d < until], [d for d in new if d < until]
    if not old or not new:
        return None
    for day, soon in ((said, NEAR), (new[0], timedelta.max)):
        if day is None:
            continue
        starts = any(timedelta() <= d - day <= NEAR for d in new)
        quiet = not any(timedelta() < day - d <= NEAR for d in new)
        stops = any(timedelta() < day - d <= NEAR for d in old)
        stays = any(timedelta() < d - day <= soon for d in old)
        if starts and quiet and stops and not stays:
            return day
    return None


def _spans(
    symbol: str, events: list[tuple[date, str]], days: Mapping[str, list[date]], listed: Dates
) -> list[tuple[str, str, date | None, date | None]]:
    """Walks back from today's ticker, and stops at the first change that can't be confirmed."""
    # A name with no prices is a placeholder. Massive has hundreds, such as S540.
    chain: list[tuple[date | None, str]] = [e for e in events if days.get(e[1])]
    if not chain or chain[-1][1] != symbol:
        chain.append((None, symbol))
    out: list[tuple[str, str, date | None, date | None]] = []
    until = None
    for n in range(len(chain) - 1, -1, -1):
        said, ticker = chain[n]
        before = chain[n - 1][1] if n else symbol  # It may have left its own ticker and come back
        if before == ticker and n:
            continue
        old, new = days.get(before, []), days.get(ticker, [])
        on = _change(old, new, said, until) if before != ticker else None
        if on:
            out.append((symbol, ticker, on, until))
            until = on
            if n == 0:
                out.append((symbol, before, None, until))
                return out[::-1]
            continue
        # Its first listing, not a second one, or its own older prices would be thrown away
        if said and listed and abs(said - min(listed)) <= LISTING and any(d < said for d in new):
            out.append((symbol, ticker, said, until))
            return out[::-1]
        if out:
            out.append((symbol, ticker, None, until))
        break
    return out[::-1]


def spans(answers: pl.DataFrame, trades: pl.DataFrame, listings: Listings) -> pl.DataFrame:
    """Every ticker a company used, with its dates, for the companies that changed. Everyone else
    has used one ticker since our prices begin."""
    newest = answers.filter(pl.col("fetched_at") == pl.col("fetched_at").max().over("symbol"))
    days = _days(trades)
    rows = []
    for symbol, of_one in newest.filter(pl.col("on").is_not_null()).group_by("symbol"):
        events = sorted(of_one.select("on", "ticker").iter_rows())
        rows += _spans(symbol[0], events, days, listings.get(symbol[0], ()))
    return pl.DataFrame(rows, schema=SPANS, orient="row").sort(
        "symbol", pl.col("since").fill_null(date.min)
    )


def stored_spans(root: Path, dates: Listings) -> pl.DataFrame:
    """The confirmed changes in the archive. Empty until Massive has been asked."""
    answers = read_dataset(root, DATASET)
    if answers is None:
        return pl.DataFrame(schema=SPANS)
    used = {*answers["symbol"], *answers["ticker"].drop_nulls()}
    return spans(answers, _trades(root, used), dates)


def under_todays_ticker(
    frame: pl.DataFrame, known: pl.DataFrame, day: str = "period"
) -> pl.DataFrame:
    """Prices or splits, each under the ticker its company has now. Rows from when a ticker
    belonged to someone else are left out. Companies that never changed pass through."""
    # A split on the day of the change can be filed under either ticker, or both.
    event = day == "effective_on"
    before_end = pl.col(day) <= pl.col("until") if event else pl.col(day) < pl.col("until")
    rows = frame.with_row_index("_row")
    moved = rows.join(known.rename({"symbol": "_now"}), left_on="symbol", right_on="ticker").filter(
        pl.col("since").is_null() | (pl.col(day) >= pl.col("since")),
        pl.col("until").is_null() | before_end,
    )
    rest = rows.join(moved, on="_row", how="anti").filter(
        ~pl.col("symbol").is_in(known["symbol"].unique().to_list())
    )
    out = pl.concat([moved.with_columns(symbol=pl.col("_now")).select(rows.columns), rest])
    if event:
        same = [
            c for c in ("symbol", day, "split_from", "split_to", "amount") if c in frame.columns
        ]
        out = out.sort("_row").unique(same, keep="first")
    return out.sort("_row").select(frame.columns)


def collect(
    symbols: Iterable[str],
    root: Path,
    day: date,
    ask: Callable[[str], list[dict[str, Any]]],
    most: int | None = None,
) -> str:
    """Asks about tickers not asked about before. A company with a new ticker is a new question, so
    a change is noticed. What it has is saved even when it is stopped early."""
    if day in partition_days(root, DATASET):
        return "already stored today"
    stored = read_dataset(root, DATASET)
    have = set() if stored is None else set(stored["symbol"])
    todo = [symbol for symbol in dict.fromkeys(symbols) if symbol not in have][:most]
    rows: list[dict[str, Any]] = []
    failed = 0
    try:
        for symbol in todo:
            try:
                rows += ask(symbol)
            except SourceFailed:
                failed += 1
    finally:
        if rows:
            write_partition(root, DATASET, day, pl.DataFrame(rows, schema=ANSWERS), key="id")
    return f"{len(todo):,} asked, {failed:,} failed"


# At five calls a minute, this is about four minutes.
MOST_A_NIGHT = 20


def ask_about_new_tickers(
    root: Path,
    companies: Iterable[Mapping[str, Any]],
    events: Iterable[Mapping[str, Any]],
    day: date,
    ask: Callable[[str], list[dict[str, Any]]],
) -> str:
    placed = [row for row in companies if row["address"] and not row["left_on"]]
    symbols = [row["ticker"] for row in placed]
    unsure = suspects(symbols, _trades(root, symbols), listings(placed, events))
    return collect(unsure, root, day, ask, MOST_A_NIGHT)
