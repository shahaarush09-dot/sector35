"""Checks that no healthcare company is missing. Run after the sort: python -m s35.universe.gaps

Every fund holding and every active Phase 2 or 3 sponsor must be on the list or have a reason,
taken from the records, for not being there. A gap with no reason fails the check.
"""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path
from typing import Any, NamedTuple

import polars as pl

from s35.calendar import NEW_YORK
from s35.settings import load_settings
from s35.sources.bulk import BulkZip
from s35.sources.filing_text import reader
from s35.sources.sec import main_records, name_index, sec_client
from s35.universe.changes import (
    EDGAR,
    CorporateEvent,
    changes,
    confirm,
    deal_pending,
    exit_of,
    read_filings,
)
from s35.universe.names import plain_name

# Papers a company files only when the public can buy its shares
PUBLIC_REPORTS = ("10-K", "10-Q", "20-F", "40-F", "6-K", "10-KSB", "10-QSB", "8-K")
QUIET_DAYS = 400  # A public company files at least once a year
MOST_MOVED = 0.02
# Lines in a fund's filing that aren't a company's shares
NOT_SHARES = {
    r"^New Issuer: BB Company ID": "the fund's own filing gives no company name",
    r"\bCVR\b|contingent value": "a payment right left over from a finished deal, not a share",
    r"money market": "the fund's own cash, not a company",
}
CLOSED = ("COMPLETED", "TERMINATED", "WITHDRAWN")
EVENTS = {
    "cik": pl.Int64, "kind": pl.String, "announced_at": pl.Datetime("us", "UTC"),
    "effective_on": pl.Date, "detail": pl.String, "source_url": pl.String,
    "until": pl.Datetime("us", "UTC"), "confirmed": pl.Boolean,
}  # fmt: skip


class Gap(NamedTuple):
    name: str
    found_in: str
    reason: str
    source_url: str


def _one(body: Mapping[str, Any], today: date) -> tuple[str, str]:
    filings = read_filings(body)
    page = EDGAR.format(cik=int(body["cik"]))
    gone = exit_of(changes(int(body["cik"]), filings, body["formerNames"], body["name"]))
    if gone:
        return f"left the market on {gone.effective_on}: {gone.detail}", gone.source_url
    public = [f for f in filings if f.form.removesuffix("/A") in PUBLIC_REPORTS]
    if not public:
        return "no public reports at the SEC under this name, and no US ticker", page
    last = max(f.filed for f in public)
    if (today - last).days > QUIET_DAYS:
        return f"stopped filing with the SEC on {last}", page
    return "", page


def explain(name: str, found_in: str, bodies: list[Mapping[str, Any]], today: date) -> Gap:
    """Why a name isn't on the list. An empty reason means nobody knows, which is a failure."""
    for words, why in NOT_SHARES.items():
        if found_in.startswith("fund") and re.search(words, name, re.I):
            return Gap(name, found_in, why, "")
    if not bodies:
        reason = "not registered with the SEC under this name, and no US ticker"
        return Gap(name, found_in, reason, "")
    answers = [_one(body, today) for body in bodies]
    blank = next((answer for answer in answers if not answer[0]), None)
    # An exit says more than "private", so it is the one to show
    best = blank or min(answers, key=lambda a: (not a[0].startswith("left"), a[0]))
    return Gap(name, found_in, *best)


def _everyone(universe: Path) -> Iterable[dict[str, Any]]:
    filers = pl.read_parquet(universe / "filers.parquet").select("cik", "sic", "sic_name")
    table = pl.read_parquet(universe / "everyone.parquet").join(filers, on="cik", how="left")
    for row in table.iter_rows(named=True):
        key = f"cik:{row['cik']}" if row["cik"] else f"name:{plain_name(row['name'])}"
        yield row | {"key": key}


def seen(row: Mapping[str, Any], kept: Mapping[str, Any] | None, company: Any) -> Gap:
    """The company trades here, but was left off. The reason is what it does."""
    name = f"{row['name']}, trading as {company['primary']}" if company else row["name"]
    reason = ""
    if kept and kept["confidence"] in ("not healthcare", "exposure only"):
        reason = f"{kept['confidence']}: {'; '.join(kept['reasons'][:2])}"
    elif kept:
        reason = f"on the list without a subsector: {kept['reasons'][0]}"
    elif company and company["sic"]:
        reason = f"not healthcare: its industry code is {company['sic']} {company['sic_name']}"
    return Gap(name, row["found_in"], reason, row["source_url"])


def unexplained(gaps: Iterable[Gap]) -> list[Gap]:
    return [gap for gap in gaps if not gap.reason]


def count_moved(before: int, after: int, limit: float = MOST_MOVED) -> str | None:
    """A jump this large is far more often a broken source than real news."""
    if not before or abs(after - before) / before <= limit:
        return None
    moved = abs(after - before) / before
    return f"the company count moved {moved:.1%} in one night, {before:,} to {after:,}"


def _names(ciks: Iterable[int]) -> set[str]:
    return {f"CIK{cik:010d}.json" for cik in ciks}


def _read(records: BulkZip, ciks: Iterable[int]) -> list[dict[str, Any]]:
    with records:
        return [json.loads(records.read(name)) for name in sorted(_names(ciks)) if name in records]


def _events(records: BulkZip, ciks: list[int]) -> list[CorporateEvent]:
    return [
        event
        for body in _read(records, ciks)
        for event in changes(
            int(body["cik"]), read_filings(body), body["formerNames"], body["name"]
        )
    ]


def all_events(records: BulkZip, ciks: list[int]) -> dict[int, list[CorporateEvent]]:
    out: dict[int, list[CorporateEvent]] = defaultdict(list)
    with ProcessPoolExecutor(4) as pool:
        for part in pool.map(_events, [records] * 8, [ciks[n::8] for n in range(8)]):
            for event in part:
                out[event.cik].append(event)
    return dict(out)


def _explain_all(
    records: BulkZip, wanted: list[tuple[str, str, list[int]]], today: date
) -> list[Gap]:
    ciks = sorted({cik for _, _, same in wanted for cik in same})
    bodies = {int(body["cik"]): body for body in _read(records, ciks)}
    return [
        explain(name, where, [bodies[cik] for cik in same if cik in bodies], today)
        for name, where, same in wanted
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--universe", type=Path, default=Path("data/universe"))
    parser.add_argument("--cache", type=Path, default=Path("data/cache"))
    args = parser.parse_args()
    now = datetime.now(NEW_YORK)
    archive = main_records(args.cache / "submissions.zip")
    placed = pl.read_parquet(args.universe / "placements.parquet")
    status = {row["key"]: row for row in placed.iter_rows(named=True)}
    names = {row["key"]: row for row in _everyone(args.universe)}

    ciks = [int(key[4:]) for key, row in status.items() if row["address"] and key[:4] == "cik:"]
    read = reader(sec_client(load_settings()), args.cache / "filing-text")
    history = all_events(archive.only(_names(ciks)), sorted(ciks))
    with ThreadPoolExecutor(4) as threads:
        checked = threads.map(lambda events: confirm(events, now, read), history.values())
        events = dict(zip(history, checked, strict=True))
    rows = [asdict(event) for company in events.values() for event in company]
    table = pl.DataFrame(rows, schema=EVENTS).sort("cik", "announced_at", "kind")
    table.write_parquet(args.universe / "events.parquet")
    pending = [cik for cik, company in events.items() if deal_pending(company, now)]
    gone = [cik for cik, company in events.items() if exit_of(company)]
    print(f"{len(rows):,} events. {len(pending)} deals pending, {len(gone)} companies left")

    wanted = pl.read_parquet(args.universe / "expected.parquet")
    index = name_index((args.cache / "cik-lookup.txt").read_text("latin-1"))
    gaps: list[Gap] = []
    lost: list[tuple[str, str, list[int]]] = []
    have: Counter[str] = Counter()
    for row in wanted.iter_rows(named=True):
        kept = status.get(row["key"])
        if kept and kept["address"]:
            have[row["found_in"]] += 1
        elif row["key"]:
            gaps.append(seen(row, kept, names.get(row["key"])))
        else:
            same = sorted(index.get(plain_name(row["name"]), ()))
            if any((status.get(f"cik:{cik}") or {}).get("address") for cik in same):
                have[row["found_in"]] += 1  # On the list under a newer or older name
                continue
            lost.append((row["name"], row["found_in"], same))
    with ProcessPoolExecutor(4) as pool:
        few = archive.only(_names(cik for _, _, same in lost for cik in same))
        parts = [pool.submit(_explain_all, few, lost[n::4], now.date()) for n in range(4)]
        gaps += [gap for part in parts for gap in part.result()]
    schema = {name: pl.String for name in Gap._fields}
    pl.DataFrame(gaps, schema=schema, orient="row").sort("found_in", "name").write_parquet(
        args.universe / "gaps.parquet"
    )
    found = wanted.group_by("found_in").agg(pl.len().alias("expected"), pl.first("source_url"))
    counts = [
        {**row, "on_list": have[row["found_in"]]}
        for row in found.sort("found_in").iter_rows(named=True)
    ]
    for row in counts:
        print(f"{row['found_in']}: {row['on_list']:,} of {row['expected']:,} on the list")
    pl.DataFrame(counts).write_parquet(args.universe / "coverage.parquet")
    bad = unexplained(gaps)
    print(f"{len(gaps):,} names not on the list, {len(bad)} with no reason")
    for gap in bad:
        print(f"  no reason: {gap.name} ({gap.found_in}) {gap.source_url}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
