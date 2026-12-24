"""The job that touches licensed prices. Runs only in the private repo, and logs only counts."""

import argparse
import json
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from functools import cache
from pathlib import Path

import polars as pl

from s35.actions import store_new
from s35.archive import PartitionConflict, partition_days, read_dataset, write_partition
from s35.calendar import missing_sessions, today_in_new_york
from s35.http import NotThere, SourceClient, SourceFailed
from s35.market_value import store_values
from s35.settings import MissingKey, load_settings
from s35.sources.massive import dividends, splits, ticker_events, whole_market_day
from s35.tickers import ask_about_new_tickers
from s35.trials import fetch_trials, new_or_changed, registry_date

Fetch = Callable[[date], pl.DataFrame]
PRICES, TRIALS, TRIAL_RUNS = "prices/daily", "trials", "trials/runs"
# Massive allows five calls a minute, so a long backlog is worked off over several nights.
MAX_SESSIONS_A_RUN = 20


@dataclass
class Report:
    ok: bool = True
    lines: list[str] = field(default_factory=list)

    def say(self, line: str) -> None:
        self.lines.append(line)
        print(line, flush=True)

    def fail(self, step: str, err: Exception) -> None:
        self.ok = False
        # Only our own errors are known to be free of keys and prices.
        safe = isinstance(err, SourceFailed | PartitionConflict | MissingKey)
        self.say(f"{step}: FAILED, {err if safe else type(err).__name__}")


def _prices(run_date: date, root: Path, fetch: Fetch, report: Report) -> None:
    sessions = missing_sessions(run_date, partition_days(root, PRICES))
    if not sessions:
        report.say("prices: no new session to store")
    for day in sessions[:MAX_SESSIONS_A_RUN]:
        try:
            frame = fetch(day)
            state = write_partition(root, PRICES, day, frame, key="symbol")
            report.say(f"prices {day}: {state}, {frame.height:,} symbols")
        except Exception as err:
            report.fail(f"prices {day}", err)
    left = len(sessions) - MAX_SESSIONS_A_RUN
    if left > 0:
        report.ok = False
        report.say(f"prices: {left} sessions still missing, continuing next run")


def _trials(
    run_date: date,
    today: date,
    root: Path,
    fetch: Fetch,
    report: Report,
    processed: Callable[[], str] | None,
) -> None:
    if run_date != today:
        report.say("trials: skipped, the registry shows only today, never a past date")
        return
    if run_date in partition_days(root, TRIAL_RUNS):
        report.say("trials: tonight is already stored")
        return
    try:
        tonight = fetch(run_date)
        changed = new_or_changed(tonight, read_dataset(root, TRIALS))
        if changed.height:
            write_partition(root, TRIALS, run_date, changed, key="nct_id")
        run = pl.DataFrame(
            {"run_date": [run_date], "checked": [tonight.height], "stored": [changed.height],
             "registry_date": [processed() if processed else None],
             "fetched_at": [datetime.now(UTC)]}
        )  # fmt: skip
        write_partition(root, TRIAL_RUNS, run_date, run, key="run_date")
        report.say(f"trials: checked {tonight.height:,}, {changed.height:,} new or changed")
    except Exception as err:
        report.fail("trials", err)


def _actions(day: date, root: Path, kind: str, fetch: Fetch, report: Report) -> None:
    dataset = f"actions/{kind}"
    if day in partition_days(root, dataset):
        report.say(f"{kind}: tonight is already stored")
        return
    try:
        tonight = fetch(day)
        report.say(
            f"{kind}: checked {tonight.height:,}, {store_new(root, dataset, day, tonight):,} new"
        )
    except Exception as err:
        report.fail(kind, err)


def run_private(
    run_date: date,
    root: Path,
    prices: Fetch,
    trials: Fetch,
    *,
    today: date,
    registry_date: Callable[[], str] | None = None,
    actions: Mapping[str, Fetch] | None = None,
    names: Callable[[Path], str] | None = None,
    value: Callable[[Path], str] | None = None,
) -> Report:
    report = Report()
    # Trials go first. Prices can be fetched again tomorrow, but tonight's registry can't.
    _trials(run_date, today, root, trials, report, registry_date)
    _prices(run_date, root, prices, report)
    if run_date == today:
        for kind, fetch in (actions or {}).items():
            _actions(run_date, root, kind, fetch, report)
    for step, work in (("ticker changes", names), ("market value", value)):
        if work:
            try:
                report.say(f"{step}: {work(root)}")
            except Exception as err:
                report.fail(step, err)
    return report


def public_table(base: str, name: str, client: SourceClient) -> list[dict] | None:
    """Tonight's published table, or None if it has never been built."""
    try:
        got = client.get(f"{base.rstrip('/')}/v0/sources/{name}.json", expect="json")
    except NotThere:
        return None
    body = json.loads(got.body)
    return body["rows"] if body["provenance"] else None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="the private archive folder")
    parser.add_argument("--run-date", type=date.fromisoformat, default=None)
    parser.add_argument("--public-url", help="the live site, for share counts")
    args = parser.parse_args()

    settings = load_settings()
    massive = SourceClient("massive", min_interval_s=12.5, timeout_s=30, max_attempts=2)
    registry = SourceClient("clinicaltrials.gov", min_interval_s=1, timeout_s=60)

    def key() -> str:
        return settings.require("MASSIVE_API_KEY").get_secret_value()

    site = SourceClient("our public site", min_interval_s=1, timeout_s=60)

    @cache
    def table(name: str) -> list[dict]:
        return public_table(args.public_url, name, site) or []

    def names(root: Path) -> str:
        if not table("companies"):
            return "waiting for the public company list"
        return ask_about_new_tickers(
            root,
            table("companies"),
            table("events"),
            today,
            lambda symbol: ticker_events(symbol, massive, key()),
        )

    def value(root: Path) -> str:
        if not (table("companies") and table("figures")):
            return "waiting for the public company list"
        return store_values(
            root, table("companies"), table("figures"), datetime.now(UTC), table("events")
        )

    today = today_in_new_york()
    last_run = max(partition_days(args.root, TRIAL_RUNS), default=None)
    report = run_private(
        args.run_date or today,
        args.root,
        lambda day: whole_market_day(day, massive, key()),
        lambda day: fetch_trials(day, registry, last_run),
        today=today,
        registry_date=lambda: registry_date(registry),
        # Splits are announced weeks ahead and can move, so look back and forward each night.
        actions={
            "splits": lambda day: splits(
                day - timedelta(days=30), day + timedelta(days=400), massive, key()
            ),
            "dividends": lambda day: dividends(
                day - timedelta(days=7), day + timedelta(days=60), massive, key()
            ),
        },
        names=names if args.public_url else None,
        value=value if args.public_url else None,
    )
    sys.exit(0 if report.ok else 1)


if __name__ == "__main__":
    main()
