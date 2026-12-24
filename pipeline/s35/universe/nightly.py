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
from typing import NamedTuple

import polars as pl

from s35.calendar import today_in_new_york
from s35.http import SourceClient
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
    """Takes first-seen dates from the live site when the saved list is gone."""
    saved = universe / "companies.parquet"
    if saved.exists() or not published.exists():
        return
    rows = [
        {"key": row["key"], "name": row["name"], "first_seen": date.fromisoformat(first)}
        for row in json.loads(published.read_bytes())["rows"]
        if (first := row["first_seen"])
    ]
    universe.mkdir(parents=True, exist_ok=True)
    pl.DataFrame(rows, schema=COMPANIES).write_parquet(saved)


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
    if args.fetch_trials:
        day = today_in_new_york()
        folder = args.trials / f"trials/date={day}"
        folder.mkdir(parents=True, exist_ok=True)
        fetch_trials(day, SourceClient("ClinicalTrials.gov", 1)).write_parquet(
            folder / "part.parquet"
        )

    def call(module: str) -> int:
        extra = ["--trials", str(args.trials)] if module.endswith(("build", "sort")) else []
        if args.accept and module.endswith("build"):
            extra.append("--accept")
        return subprocess.run([sys.executable, "-u", "-m", module, *extra]).returncode  # noqa: S603

    began = datetime.now(UTC)
    failed = run(call)
    print(f"Finished in {(datetime.now(UTC) - began).total_seconds() / 60:.1f} minutes")
    if failed:
        print(f"Failed: {', '.join(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
