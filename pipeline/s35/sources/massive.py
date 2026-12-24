"""One day of closes for the whole US market. Licensed: private repo and private job only."""

from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any
from urllib.parse import parse_qs, quote, urlsplit

import polars as pl

from s35.actions import DIVIDENDS, SPLITS
from s35.calendar import new_york_time
from s35.http import BadPayload, Fetched, NotThere, SourceClient

URL = "https://api.massive.com/v2/aggs/grouped/locale/us/market/stocks/{day}"
FIELDS = {
    "T": "symbol",
    "o": "open",
    "h": "high",
    "l": "low",
    "c": "close",
    "v": "volume",
    "vw": "vwap",
    "n": "trades",
}
SCHEMA = {
    "symbol": pl.String,
    "open": pl.Float64,
    "high": pl.Float64,
    "low": pl.Float64,
    "close": pl.Float64,
    "volume": pl.Float64,
    "vwap": pl.Float64,
    "trades": pl.Int64,
    "otc": pl.Boolean,
}
# A normal day has well over 10,000 rows. Far fewer means a broken answer, not a quiet market.
MIN_ROWS = 5_000


def whole_market_day(
    day: date, client: SourceClient, key: str, *, min_rows: int = MIN_ROWS
) -> pl.DataFrame:
    got = client.get(
        URL.format(day=day.isoformat()),
        {"adjusted": "false", "include_otc": "true", "apiKey": key},
        expect="json",
    )
    raw = got.json().get("results") or []
    if len(raw) < min_rows:
        raise BadPayload(f"only {len(raw):,} row(s) for {day}, expected {min_rows:,} or more")
    rows = [
        {name: item.get(short) for short, name in FIELDS.items()} | {"otc": bool(item.get("otc"))}
        for item in raw
    ]
    return pl.DataFrame(rows, schema=SCHEMA, strict=False).with_columns(
        source=pl.lit("Massive"),
        source_url=pl.lit(got.source_url),
        period=pl.lit(day),
        known_at=pl.lit(new_york_time(day, 20, 15)),
        fetched_at=pl.lit(got.fetched_at),
    )


ACTIONS = "https://api.massive.com/v3/reference/{kind}"
MAX_PAGES = 200


def _pages(kind: str, params: dict[str, str], client: SourceClient, key: str) -> list[Fetched]:
    """The next page's link comes back in the answer. Only its cursor is used, so our key can't be
    sent anywhere else."""
    pages: list[Fetched] = []
    cursor: dict[str, str] = {}
    while len(pages) < MAX_PAGES:
        got = client.get(
            ACTIONS.format(kind=kind),
            {**params, **cursor, "limit": "1000", "apiKey": key},
            expect="json",
        )
        pages.append(got)
        found = parse_qs(urlsplit(got.json().get("next_url") or "").query).get("cursor")
        if not found:
            return pages
        cursor = {"cursor": found[0]}
    raise BadPayload(f"more than {MAX_PAGES} pages of {kind}")


def _known(effective: date, fetched_at: datetime) -> datetime:
    """There is no announcement date, so the start of the day it took effect is the latest."""
    return min(fetched_at, new_york_time(effective, 0, 0))


def _actions(
    kind: str,
    day_field: str,
    first: date,
    last: date,
    client: SourceClient,
    key: str,
    read: Callable[[dict[str, Any]], dict[str, Any]],
) -> list[dict[str, Any]]:
    params = {f"{day_field}.gte": first.isoformat(), f"{day_field}.lte": last.isoformat()}
    rows: dict[str, dict[str, Any]] = {}
    for got in _pages(kind, params, client, key):
        for item in got.json().get("results") or []:
            day = date.fromisoformat(item[day_field])
            rows[item["id"]] = {
                "id": item["id"],
                "symbol": item["ticker"],
                "effective_on": day,
                "source": "Massive",
                "source_url": got.source_url,
                "period": day,
                "known_at": _known(day, got.fetched_at),
                "fetched_at": got.fetched_at,
            } | read(item)
    return list(rows.values())


def splits(first: date, last: date, client: SourceClient, key: str) -> pl.DataFrame:
    def read(item: dict[str, Any]) -> dict[str, Any]:
        before, after = item["split_from"], item["split_to"]
        if not (before > 0 and after > 0):
            raise BadPayload(f"a split with no ratio, id {item['id']}")
        return {"split_from": float(before), "split_to": float(after)}

    rows = _actions("splits", "execution_date", first, last, client, key, read)
    return pl.DataFrame(rows, schema=SPLITS)


def dividends(first: date, last: date, client: SourceClient, key: str) -> pl.DataFrame:
    def read(item: dict[str, Any]) -> dict[str, Any]:
        paid = item.get("pay_date")
        return {
            "amount": item["cash_amount"],
            "currency": item.get("currency"),
            "kind": item.get("dividend_type"),
            "pay_date": date.fromisoformat(paid) if paid else None,
        }

    rows = _actions("dividends", "ex_dividend_date", first, last, client, key, read)
    return pl.DataFrame(rows, schema=DIVIDENDS)


EVENTS = "https://api.massive.com/vX/reference/tickers/{symbol}/events"


def ticker_events(symbol: str, client: SourceClient, key: str) -> list[dict[str, Any]]:
    """What Massive says about the tickers this company has used. Some of it is wrong, so it is
    stored as given and checked in s35.tickers. One blank row means it has no answer."""
    url = EVENTS.format(symbol=quote(symbol, safe=""))
    try:
        got = client.get(url, {"apiKey": key}, expect="json")
    except NotThere:
        found: dict[str, Any] = {}
        source_url, fetched_at = url, datetime.now(UTC)
    else:
        found = got.json().get("results") or {}
        source_url, fetched_at = got.source_url, got.fetched_at
    changes: list[tuple[date | None, str | None]] = sorted(
        {
            (date.fromisoformat(event["date"]), event["ticker_change"]["ticker"])
            for event in found.get("events") or []
            if event.get("type") == "ticker_change"
        }
    )
    return [
        {
            "id": f"{symbol}|{ticker or ''}|{on or ''}",
            "symbol": symbol,
            "ticker": ticker,
            "on": on,
            "figi": found.get("composite_figi"),
            "cik": int(found["cik"]) if found.get("cik") else None,
            "source": "Massive",
            "source_url": source_url,
            "period": on,
            "known_at": _known(on, fetched_at) if on else fetched_at,
            "fetched_at": fetched_at,
        }
        for on, ticker in changes or [(None, None)]
    ]
