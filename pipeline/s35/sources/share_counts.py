"""Share counts for companies with more than one class, from the front page of the latest report.

The SEC's data feed leaves out any number that is split by class. Regeneron, AstraZeneca and Novo
Nordisk have no share count there, but their front pages tag every class.
"""

import argparse
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, NamedTuple

import polars as pl

from s35.figures import QUARTERLY_LIMIT, YEARLY_LIMIT
from s35.http import SourceClient, SourceFailed
from s35.settings import load_settings
from s35.sources.bulk import BulkZip
from s35.sources.sec import sec_client

READER = 1  # Raise this to read every front page again
TAG = "EntityCommonStockSharesOutstanding"
QUARTERLY = ("10-K", "10-Q", "10-KT", "10-QT")
YEARLY = ("20-F", "40-F")
FORMS = {form + end for form in QUARTERLY + YEARLY for end in ("", "/A")}
SCHEMA = {
    "cik": pl.Int64, "value": pl.Float64, "counted_on": pl.Date, "reason": pl.String,
    "adr": pl.Boolean, "classes": pl.Int64, "form": pl.String, "source_url": pl.String,
    "known_at": pl.Datetime("us", "UTC"), "fetched_at": pl.Datetime("us", "UTC"),
    "reader": pl.Int64,
}  # fmt: skip

FACT = re.compile(
    rf"<ix:nonFraction\b(?P<about>[^>]*\bdei:{TAG}\b[^>]*)>(?P<said>.*?)</ix:nonFraction>",
    re.I | re.S,
)
ATTRIBUTE = re.compile(r"""([\w:]+)\s*=\s*["']([^"']*)["']""")
MEMBER = re.compile(r"explicitMember\b[^>]*>\s*(?:[\w.-]+:)?([\w.-]+)\s*<", re.I)
INSTANT = re.compile(r"instant>\s*(\d{4}-\d\d-\d\d)", re.I)
NONE_LEFT = {"no", "none", "zero", "nil", "-", "\u2013", "\u2014"}

ADR = re.compile(r"^adrs?member$|^adss?member$|americandeposit", re.I)
NOT_A_SHARE = re.compile(r"warrant|treasury", re.I)
PREFERRED = re.compile(r"preferred|preference", re.I)
SHARE = re.compile(r"share|stock|class|common", re.I)
CONVERTS = re.compile(r"multiple|proportionate|super", re.I)
NOT_CLASS_A = re.compile(r"class[b-z]", re.I)
GENERIC = {"commonstockmember", "ordinarysharesmember", "ordinarysharemember"}
MOST_PREFERRED = 0.25


class Count(NamedTuple):
    value: float
    classes: tuple[str, ...]  # Empty when the page gives one number for the whole company
    on: date


class Total(NamedTuple):
    value: float | None
    on: date | None
    reason: str | None
    adr: bool = False


def _amount(said: str, scale: str) -> float | None:
    text = re.sub(r"<[^>]+>|\s|&#160;|&nbsp;", "", said).lower()
    if text in NONE_LEFT:
        return 0.0
    if not re.fullmatch(r"[\d,]*\d(?:\.\d+)?", text):
        return None
    return round(float(text.replace(",", "")) * 10 ** int(scale or 0), 3)


def tagged_counts(page: str) -> list[Count] | None:
    """Every share count tagged on the page. None if one of them can't be read."""
    found = []
    for fact in FACT.finditer(page):
        about = dict(ATTRIBUTE.findall(fact["about"]))
        about = {name.lower(): value for name, value in about.items()}
        ref = re.escape(about.get("contextref", ""))
        context = re.search(
            rf"""<(?:[\w-]+:)?context\b[^>]*\bid\s*=\s*["']{ref}["'].*?</(?:[\w-]+:)?context>""",
            page,
            re.I | re.S,
        )
        amount = _amount(fact["said"], about.get("scale", "0"))
        on = INSTANT.search(context[0]) if context else None
        if amount is None or not context or not on:
            return None
        members = tuple(MEMBER.findall(context[0]))
        if not any("forecast" in name.lower() for name in members):
            found.append(Count(amount, members, date.fromisoformat(on[1])))
    return found


def _once_each(shares: dict[tuple[str, ...], float]) -> float:
    """The sum, unless the largest line already is the sum of the others."""
    names = sorted(shares, key=lambda name: shares[name])
    largest, rest = names[-1], names[:-1]
    if rest and shares[largest] == sum(shares[name] for name in rest):
        generic = any(len(name) == 1 and name[0].lower() in GENERIC for name in names)
        if len(rest) > 1 or generic:
            return shares[largest]
    return sum(shares.values())


def total_shares(counts: list[Count]) -> Total:
    newest: dict[tuple[str, ...], Count] = {}
    for count in counts:
        if count.classes not in newest or count.on > newest[count.classes].on:
            newest[count.classes] = count
    adr = any(ADR.search(name) for classes in newest for name in classes)

    def missing(reason: str) -> Total:
        return Total(None, None, reason, adr)

    kinds: dict[str, dict[tuple[str, ...], float]] = {"share": {}, "preferred": {}}
    for classes, count in newest.items():
        words = " ".join(classes)
        if any(ADR.search(name) for name in classes) or NOT_A_SHARE.search(words):
            continue
        if classes and not SHARE.search(words):
            return missing("one of its share classes isn't clear")
        kinds["preferred" if PREFERRED.search(words) else "share"][classes] = count.value
    shares = {classes: value for classes, value in kinds["share"].items() if value > 0}
    if not shares:
        return missing("no share count on the front page of its latest report")
    if () in shares:
        shares = {(): shares[()]}  # One number for the whole company beats its parts
    if any(CONVERTS.search(" ".join(classes)) for classes in shares):
        return missing("one of its share classes converts at a ratio we don't read")
    if all(classes and NOT_CLASS_A.search(classes[-1]) for classes in shares):
        return missing("only one of its share classes is on the front page")
    total = _once_each(shares)
    if sum(kinds["preferred"].values()) > total * MOST_PREFERRED:
        return missing("a large part of it is preferred shares, which we don't value")
    return Total(total, min(newest[classes].on for classes in shares), None, adr)


def _read(page: str) -> tuple[Total, int]:
    counts = tagged_counts(page)
    if counts is None:
        return Total(None, None, "a share count on the front page couldn't be read"), 0
    return total_shares(counts), len(counts)


def latest_report(filings: dict[str, Any], cik: int) -> dict[str, Any] | None:
    """The newest annual or quarterly report. The SEC lists the newest first."""
    recent = filings["filings"]["recent"]
    for n, form in enumerate(recent["form"]):
        if form in FORMS and recent["primaryDocument"][n].lower().endswith((".htm", ".html")):
            folder = recent["accessionNumber"][n].replace("-", "")
            name = recent["primaryDocument"][n].rsplit("/", 1)[-1]
            return {
                "cik": cik,
                "form": form,
                "source_url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{folder}/{name}",
                "known_at": datetime.fromisoformat(recent["acceptanceDateTime"][n]),
            }
    return None


def limit_for(form: str) -> timedelta:
    return YEARLY_LIMIT if form.startswith(YEARLY) else QUARTERLY_LIMIT


def read_all(
    reports: list[dict[str, Any]], old: dict[int, dict[str, Any]], client: SourceClient
) -> list[dict[str, Any]]:
    """Reads each new report once. A failed read keeps the last good one."""

    def one(report: dict[str, Any], pool: ProcessPoolExecutor) -> dict[str, Any] | None:
        kept = old.get(report["cik"])
        if kept and (kept["source_url"], kept["reader"]) == (report["source_url"], READER):
            return kept
        try:
            page = client.get(report["source_url"], expect="html").text()
        except SourceFailed as err:
            print(f"{report['cik']}: {err}")
            return kept
        total, classes = pool.submit(_read, page).result()
        return report | {
            "value": total.value, "counted_on": total.on, "reason": total.reason, "adr": total.adr,
            "classes": classes, "fetched_at": datetime.now(UTC), "reader": READER,
        }  # fmt: skip

    with ProcessPoolExecutor(4) as pool, ThreadPoolExecutor(6) as threads:
        return [row for row in threads.map(lambda r: one(r, pool), reports) if row]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--universe", type=Path, default=Path("data/universe"))
    parser.add_argument("--cache", type=Path, default=Path("data/cache"))
    args = parser.parse_args()
    target = args.universe / "share_counts.parquet"
    old = {r["cik"]: r for r in pl.read_parquet(target).to_dicts()} if target.exists() else {}
    without = pl.read_parquet(args.universe / "figures.parquet").filter(
        pl.col("metric") == "shares_outstanding", pl.col("value").is_null()
    )
    names = {f"CIK{cik:010d}.json": cik for cik in without["cik"]}
    today, reports = datetime.now(UTC), []
    with BulkZip(args.cache / "submissions.zip", names.keys()) as filings:
        for name, cik in names.items():
            found = latest_report(json.loads(filings.read(name)), cik) if name in filings else None
            if found and today - found["known_at"] < limit_for(found["form"]):
                reports.append(found)
    rows = read_all(reports, old, sec_client(load_settings()))
    pl.DataFrame(rows, schema=SCHEMA).sort("cik").write_parquet(target)
    good = sum(row["value"] is not None for row in rows)
    print(f"{len(names):,} companies with no count in the SEC's feed, {len(rows):,} with a recent "
          f"report, {good:,} counted from its front page")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
