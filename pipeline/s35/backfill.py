"""Saves older closes before Massive drops them. Licensed: private folders only."""

import argparse
import sys
from collections.abc import Callable
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import polars as pl

from s35.archive import partition_days, write_partition
from s35.calendar import is_trading_day, today_in_new_york
from s35.http import BlockedBySource, SourceClient, SourceFailed
from s35.nightly_private import PRICES
from s35.settings import load_settings
from s35.sources.massive import dividends, splits, whole_market_day

# Start a little before the two years Massive promises, to find the true first day.
HISTORY = timedelta(days=740)
# Refusals at the start mean "too old". This many in a row means the key itself is refused.
MAX_TOO_OLD = 30


@dataclass
class Result:
    stored: int = 0
    too_old: int = 0
    stopped: bool = False
    missing: list[date] = field(default_factory=list)


def backfill_prices(
    first: date,
    last: date,
    root: Path,
    fetch: Callable[[date], pl.DataFrame],
    *,
    have: AbstractSet[date] = frozenset(),
    say: Callable[[str], None] = print,
) -> Result:
    """Oldest first, because the oldest day is the next to disappear. Safe to stop and restart."""
    done = partition_days(root, PRICES) | have
    span = (first + timedelta(days=n) for n in range((last - first).days + 1))
    todo = [day for day in span if is_trading_day(day) and day not in done]
    say(f"{len(todo)} sessions to fetch")
    result = Result()
    for day in todo:
        try:
            frame = fetch(day)
            write_partition(root, PRICES, day, frame, key="symbol")
        except BlockedBySource as err:
            result.too_old += 1
            if result.stored or result.too_old >= MAX_TOO_OLD:
                result.stopped = True
                say(f"stopped at {day}: {err}")
                break
        except SourceFailed as err:
            result.missing.append(day)
            say(f"{day}: missing, {err}")
        else:
            result.stored += 1
            if result.stored == 1 or result.stored % 25 == 0:
                say(f"{day}: stored, {frame.height:,} symbols ({result.stored} done)")
    say(f"{result.stored} stored, {result.too_old} refused, {len(result.missing)} missing")
    return result


def backfill_actions(
    kind: str,
    first: date,
    last: date,
    root: Path,
    fetch: Callable[[date, date], pl.DataFrame],
    *,
    say: Callable[[str], None] = print,
) -> None:
    """One month at a time, each saved under its last day. Dividends take over an hour in all, so a
    stop must not lose the months already read."""
    while first <= last:
        end = min(last, (first.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(1))
        if end not in partition_days(root, f"actions/{kind}"):
            table = fetch(first, end)
            write_partition(root, f"actions/{kind}", end, table, key="id")
            say(f"{kind} to {end}: {table.height:,}")
        first = end + timedelta(days=1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="a private folder")
    parser.add_argument(
        "--archive", type=Path, required=True, help="the nightly archive, read only"
    )
    parser.add_argument("--actions", action="store_true", help="only splits and dividends")
    args = parser.parse_args()
    key = load_settings().require("MASSIVE_API_KEY").get_secret_value()
    client = SourceClient("massive", min_interval_s=12.5, timeout_s=60, max_attempts=3)
    today = today_in_new_york()
    if args.actions:
        for kind, fetch in (("splits", splits), ("dividends", dividends)):
            backfill_actions(
                kind,
                today - HISTORY,
                today - timedelta(days=1),
                args.root,
                lambda start, end, fetch=fetch: fetch(start, end, client, key),
                say=lambda line: print(line, flush=True),
            )
        return
    result = backfill_prices(
        today - HISTORY,
        today - timedelta(days=1),
        args.root,
        lambda day: whole_market_day(day, client, key),
        have=partition_days(args.archive, PRICES),
        say=lambda line: print(line, flush=True),
    )
    sys.exit(1 if result.stopped or result.missing else 0)


if __name__ == "__main__":
    main()
