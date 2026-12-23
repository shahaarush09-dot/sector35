"""One day of closes for the whole US market. Licensed: private repo and private job only."""

from datetime import date

import polars as pl

from s35.calendar import new_york_time
from s35.http import BadPayload, SourceClient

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
