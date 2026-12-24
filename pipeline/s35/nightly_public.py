"""The public job: open government sources only. Its logs and output are visible to everyone."""

import argparse
import json
import os
import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from functools import partial
from pathlib import Path

import httpx

from s35 import public_tables
from s35.calendar import today_in_new_york
from s35.http import SourceClient, SourceFailed
from s35.provenance import Provenance
from s35.publish.check import require_clean
from s35.publish.schemas import ROW_TYPES, Manifest, SourceFile, SourceStatus
from s35.sources import federal_register, treasury

SECRET_NAMES = ("OPENFDA_API_KEY", "BLS_API_KEY", "CONGRESS_API_KEY", "SEC_CONTACT_EMAIL")


@dataclass(frozen=True)
class PublicSource:
    id: str
    title: str
    call: Callable[[date], tuple[list[dict], Provenance]]
    # The longest normal gap between updates. Beyond it, the source has quietly stopped.
    max_age_days: int = 14

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-z0-9_]+", self.id):
            raise ValueError("a source id must be a plain name")


def _load(path: Path) -> SourceFile | None:
    return SourceFile.model_validate_json(path.read_bytes()) if path.is_file() else None


def _save(path: Path, model: SourceFile | Manifest) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = model.model_dump(mode="json", by_alias=True)
    # A big table on many lines is twice the download for the reader.
    small = isinstance(model, Manifest) or len(model.rows) < 500
    text = json.dumps(body, ensure_ascii=False, indent=1 if small else None)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def _fetch(source: PublicSource, day: date, last: SourceFile | None) -> SourceFile:
    try:
        rows, provenance = source.call(day)
    except Exception as err:
        reason = str(err) if isinstance(err, SourceFailed) else f"unexpected {type(err).__name__}"
        if last and last.provenance:
            return last.model_copy(update={"state": "stale", "reason": reason})
        return SourceFile(
            source=source.title, state="failed", as_of=None, reason=reason, provenance=None, rows=[]
        )
    if last and last.provenance and last.rows == rows:
        # Nothing new, so keep the record of when we first had it.
        provenance = last.provenance
    age = (day - date.fromisoformat(provenance.period)).days
    old = age > source.max_age_days
    return SourceFile(
        source=source.title,
        state="stale" if old else "fresh",
        as_of=provenance.period,
        reason=f"newest data is from {provenance.period}, {age} days ago" if old else None,
        provenance=provenance,
        rows=rows,
    )


def run_public(run_date: date, out: Path, last_good: Path, sources: list[PublicSource]) -> Manifest:
    started = datetime.now(UTC)
    statuses = []
    for source in sources:
        name = f"v0/sources/{source.id}.json"
        result = _fetch(source, run_date, _load(last_good / name))
        _save(out / name, result)
        statuses.append(
            SourceStatus(
                id=source.id,
                source=source.title,
                state=result.state,
                as_of=result.as_of,
                rows=len(result.rows),
                reason=result.reason,
            )
        )
        print(f"{source.id}: {result.state}, {len(result.rows):,} rows, as of {result.as_of}")
    manifest = Manifest(
        run_id=os.environ.get("GITHUB_RUN_ID", "local"),
        run_date=run_date,
        started_at=started,
        finished_at=datetime.now(UTC),
        sources=statuses,
    )
    _save(out / "v0/manifest.json", manifest)
    return manifest


def already_done(log: Path, today: date) -> bool:
    """True when tonight was published with every source fresh, so a second start can stop."""
    try:
        last = Manifest.model_validate_json(log.read_bytes())
    except OSError, ValueError:
        return False
    return last.run_date == today and all(s.state == "fresh" for s in last.sources)


def download_last_good(base_url: str, into: Path) -> None:
    """Fetches what is live now. Only a clean 404 means "first run". Anything else stops the job,
    because publishing without the last good data could blank a page."""
    with httpx.Client(timeout=30, follow_redirects=True) as http:
        for name in ("v0/manifest.json", *(f"v0/sources/{i}.json" for i in ROW_TYPES)):
            response = http.get(f"{base_url.rstrip('/')}/{name}")
            if response.status_code == 404:
                continue
            response.raise_for_status()
            path = into / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(response.content)


def universe_sources(universe: Path) -> list[PublicSource]:
    """The company list and its figures, built earlier tonight by s35.universe.nightly."""
    titles = {
        "companies": "Healthcare companies and subsectors",
        "figures": "Reported financials",
        "events": "Deals, exits, listings and name changes",
        "gaps": "Names not on the list, and why",
        "coverage": "Check against funds and trial sponsors",
    }
    return [
        # Rebuilt nightly, and a night that isn't raises. So unchanged rows aren't old ones.
        PublicSource(name, title, partial(getattr(public_tables, name), universe), 400)
        for name, title in titles.items()
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--already-done", type=Path, help="does this log cover tonight?")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--last-good", type=Path)
    parser.add_argument("--universe", type=Path, default=Path("data/universe"))
    parser.add_argument("--last-good-url", default=None)
    parser.add_argument("--run-date", type=date.fromisoformat, default=None)
    args = parser.parse_args()
    if args.already_done:
        print("true" if already_done(args.already_done, today_in_new_york()) else "false")
        return
    if not (args.out and args.last_good):
        parser.error("--out and --last-good are needed")

    if args.last_good_url:
        download_last_good(args.last_good_url, args.last_good)
    # Only ever clears our own subfolder, whatever path is passed in.
    shutil.rmtree(args.out / "v0", ignore_errors=True)

    us_treasury = SourceClient("US Treasury", 1)
    register = SourceClient("Federal Register", 1)
    run_public(
        args.run_date or today_in_new_york(),
        args.out,
        args.last_good,
        [
            PublicSource(
                "treasury_real_yields",
                "Treasury real yields",
                lambda day: treasury.real_yields(day, us_treasury),
                max_age_days=6,
            ),
            PublicSource(
                "health_rules",
                "CMS and FDA rules",
                lambda day: federal_register.health_rules(day, register),
            ),
            *universe_sources(args.universe),
        ],
    )
    require_clean(args.out, [os.environ.get(name, "") for name in SECRET_NAMES])
    print("publish check passed")


if __name__ == "__main__":
    main()
