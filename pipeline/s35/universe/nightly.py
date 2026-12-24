"""Rebuilds the company list, its subsectors and its figures. Run: python -m s35.universe.nightly

Every source here is open. Each step keeps what it read, so a night only fetches what is new.
"""

import argparse
import json
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, NamedTuple

import polars as pl

from s35.calendar import today_in_new_york
from s35.http import SourceClient, SourceFailed
from s35.nightly_public import download_last_good
from s35.trials import fetch_trials
from s35.universe.build import COMPANIES


class Step(NamedTuple):
    module: str
    needed: bool  # Without it, later steps would work from a wrong list


STEPS = (
    Step("s35.universe.build", needed=True),
    Step("s35.sources.business", needed=False),
    Step("s35.sources.segments", needed=False),
    Step("s35.universe.sort", needed=True),
    Step("s35.sources.subsidiaries", needed=False),  # Used from the next night on
    Step("s35.universe.gaps", needed=False),
    Step("s35.figures", needed=False),
    Step("s35.sources.share_counts", needed=False),  # Fills in what the figures lack
    Step("s35.sources.adr", needed=False),
)


def run(call: Callable[[str], int]) -> list[str]:
    """Runs each step and returns the ones that failed."""
    failed = []
    for step in STEPS:
        started = time.monotonic()
        code = call(step.module)
        print(
            f"{step.module}: {'ok' if code == 0 else 'FAILED'}, {time.monotonic() - started:.0f}s"
        )
        if code:
            failed.append(step.module)
            if step.needed:
                break
    return failed


def remember(published: Path, universe: Path) -> None:
    """Takes the list, with its dates and exits, from the live site when the saved one is lost."""
    saved = universe / "companies.parquet"
    if saved.exists() or not published.exists():
        return
    body = json.loads(published.read_bytes())
    if not body["provenance"]:
        return  # The site has never had a list

    def kind(row: dict[str, Any]) -> str:
        if row["status"] == "gone":
            return "gone"
        taken_out = row["status"] == "corrected" and not row["address"]
        return "review" if taken_out or row["status"] == "one weak clue" else "published"

    rows = [
        {
            "key": row["key"],
            "name": row["name"],
            "primary": row["ticker"],
            "symbols": [row["ticker"], *row["other_tickers"]],
            "exchange": row["exchange"],
            "status": kind(row),
            "first_seen": date.fromisoformat(row["first_seen"]),
            "last_seen": date.fromisoformat(row["left_on"] or body["provenance"]["period"]),
        }
        for row in body["rows"]
        if row["first_seen"]
    ]
    universe.mkdir(parents=True, exist_ok=True)
    pl.DataFrame(rows, schema=COMPANIES).write_parquet(saved)


def refresh_trials(root: Path, day: date, fetch: Callable[[date], pl.DataFrame]) -> bool:
    """Saves tonight's sponsors. If the registry is down, the last snapshot still serves."""
    try:
        table = fetch(day)
    except SourceFailed as error:
        print(f"trials: FAILED, using the last snapshot. {error}")
        return False
    folder = root / f"trials/date={day}"
    folder.mkdir(parents=True, exist_ok=True)
    table.write_parquet(folder / "part.parquet")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=Path, default=Path("private/sector35-data"))
    parser.add_argument("--fetch-trials", action="store_true", help="read tonight's sponsors first")
    parser.add_argument("--last-good", type=Path, default=Path("data/last-good"))
    parser.add_argument("--last-good-url", help="the live site, for first-seen dates")
    parser.add_argument("--accept", action="store_true", help="keep a list that was held")
    args = parser.parse_args()
    if args.last_good_url:
        download_last_good(args.last_good_url, args.last_good)
    remember(args.last_good / "v0/sources/companies.json", Path("data/universe"))
    read = True
    if args.fetch_trials:
        registry = SourceClient("ClinicalTrials.gov", 1)
        read = refresh_trials(
            args.trials, today_in_new_york(), lambda day: fetch_trials(day, registry)
        )

    def call(module: str) -> int:
        extra = ["--trials", str(args.trials)] if module.endswith(("build", "sort")) else []
        if args.accept and module.endswith("build"):
            extra.append("--accept")
        return subprocess.run([sys.executable, "-u", "-m", module, *extra]).returncode  # noqa: S603

    began = datetime.now(UTC)
    failed = run(call) + ([] if read else ["trials"])
    print(f"Finished in {(datetime.now(UTC) - began).total_seconds() / 60:.1f} minutes")
    if failed:
        print(f"Failed: {', '.join(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
