"""Turns the newest stored closes into the one file Owner Mode reads. Stays in private/."""

import argparse
import json
from pathlib import Path

import polars as pl

from s35.archive import partition_days
from s35.calendar import session_close

PRICES = "prices/daily"


class NoPrices(Exception):
    def __init__(self) -> None:
        super().__init__("the archive holds no closing prices yet")


def export_closes(archive: Path, out: Path) -> int:
    days = partition_days(archive, PRICES)
    if not days:
        raise NoPrices
    day = max(days)
    frame = pl.read_parquet(archive / PRICES / f"date={day}" / "part.parquet")
    frame = frame.filter(pl.col("close") > 0)
    body = {
        "date": day.isoformat(),
        "closed_at": f"{session_close(day):%Y-%m-%dT%H:%M:%SZ}",
        "source": frame["source"][0],
        "closes": dict(zip(frame["symbol"], frame["close"], strict=True)),
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "closes.json").write_text(json.dumps(body), encoding="utf-8", newline="\n")
    return frame.height


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(f"owner closes: {export_closes(args.archive, args.out):,} symbols")
    except NoPrices as err:
        print(f"owner closes: {err}")


if __name__ == "__main__":
    main()
