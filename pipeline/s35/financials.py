"""Company financials, each with the moment it became public. Built from the SEC's XBRL facts."""

import itertools
import json
from collections import Counter
from collections.abc import Mapping
from datetime import date, datetime, timedelta
from functools import cache
from pathlib import Path
from statistics import median
from typing import Any

import polars as pl

from s35.calendar import new_york_time
from s35.http import SourceClient

TAGS = Path(__file__).parents[2] / "config/financial_tags.json"
SUBMISSIONS = "https://data.sec.gov/submissions"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
# EDGAR takes filings until 10 p.m. in New York, so a filing was public by then on its filing date.
LATEST_FILING_HOUR = 22
# Twelve to fifteen weeks. A 53-week year puts fourteen weeks in one quarter.
QUARTER_DAYS = range(80, 106)
YEAR_DAYS = range(350, 379)
SCHEMA = {
    "cik": pl.Int64, "metric": pl.String, "tag": pl.String, "rank": pl.Int64, "unit": pl.String,
    "start": pl.Date, "end": pl.Date, "value": pl.Float64, "form": pl.String,
    "accession": pl.String, "period": pl.String, "known_at": pl.Datetime("us", "UTC"),
    "known_at_exact": pl.Boolean, "suspect": pl.Boolean, "source": pl.String,
    "source_url": pl.String, "fetched_at": pl.Datetime("us", "UTC"),
}  # fmt: skip
QUARTER_SCHEMA = {
    "cik": pl.Int64, "metric": pl.String, "tag": pl.String, "unit": pl.String, "start": pl.Date,
    "end": pl.Date, "value": pl.Float64, "derived": pl.Boolean,
    "known_at": pl.Datetime("us", "UTC"), "accession": pl.String, "form": pl.String,
}  # fmt: skip
SAME_FIGURE = ["metric", "tag", "unit", "start", "end"]
# Audited or reviewed reports, and prospectuses. Never a proxy statement: its pay table tags net
# income too, often in the wrong scale or sign, and it is filed after the annual report.
REPORTS = (
    "10-K",
    "10-Q",
    "10-KT",
    "10-QT",
    "20-F",
    "40-F",
    "6-K",
    "8-K",
    "10-12",
    "S-",
    "F-",
    "424B",
)
# (total, part, share). The total is wrong if it is below this share of the part. The gap allows for
# small differences, and for excise tax, which can take a third of a cannabis company's sales.
PARTS = (
    (
        "ResearchAndDevelopmentExpense",
        "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost",
        0.9,
    ),
    ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", 0.9),
    ("Revenues", "RevenueFromContractWithCustomerIncludingAssessedTax", 0.5),
)


@cache
def metric_tags() -> dict[str, list[str]]:
    raw = json.loads(TAGS.read_text("utf-8"))
    return {name: tags for name, tags in raw.items() if not name.startswith("_")}


def parse_facts(
    raw: Mapping[str, Any], accepted: Mapping[str, datetime], fetched_at: datetime
) -> pl.DataFrame:
    """Every version of every figure. A later filing adds a row only if the value changed."""
    cik = int(raw["cik"])
    by_tag = {tag: body["units"] for group in raw["facts"].values() for tag, body in group.items()}
    rows = []
    for metric, tags in metric_tags().items():
        for rank, tag in enumerate(tags):
            for unit, items in by_tag.get(tag, {}).items():
                for item in items:
                    if not item["form"].startswith(REPORTS):
                        continue
                    exact = accepted.get(item["accn"])
                    filed = date.fromisoformat(item["filed"])
                    start = item.get("start")
                    rows.append(
                        {
                            "cik": cik,
                            "metric": metric,
                            "tag": tag,
                            "rank": rank,
                            "unit": unit,
                            "start": date.fromisoformat(start) if start else None,
                            "end": date.fromisoformat(item["end"]),
                            "value": float(item["val"]),
                            "form": item["form"],
                            "accession": item["accn"],
                            "period": f"{start}/{item['end']}" if start else item["end"],
                            "known_at": exact or new_york_time(filed, LATEST_FILING_HOUR),
                            "known_at_exact": exact is not None,
                            "suspect": False,
                            "source": "SEC",
                            "source_url": FACTS_URL.format(cik=cik),
                            "fetched_at": fetched_at,
                        }
                    )
    ordered = pl.DataFrame(rows, schema=SCHEMA).sort(*SAME_FIGURE, "known_at", "accession")
    before = pl.col("value").shift(1).over(SAME_FIGURE, order_by=["known_at", "accession"])
    versions = ordered.filter(before.is_null() | (before != pl.col("value")))
    found = _set_aside_wrong_units(_set_aside_pieces(_wrong_period(versions)))
    wrong = pl.col("accession").is_in(_wrong_scale(ordered))
    return found.with_columns(suspect=pl.col("suspect") | wrong)


def _wrong_scale(filings: pl.DataFrame) -> list[str]:
    """Filings whose amounts are exactly 1,000 or 1,000,000 times off what the company had already
    said about the same periods. It takes two kinds of figure, each said at least twice before, and
    only earlier filings count. A company that fixes its own early mistake is believed."""
    money = filings.filter(pl.col("unit").str.len_chars() == 3, pl.col("value") != 0)
    said: dict[tuple[Any, ...], Counter[float]] = {}
    wrong = []
    order = ["known_at", "accession"]
    for (_, accession), rows in money.sort(order).group_by(order, maintain_order=True):
        off, same = set(), set()
        figures = [((*row[:4],), row[4]) for row in rows.select(*SAME_FIGURE[1:], "value").rows()]
        for figure, value in figures:
            before = said.get(figure, Counter())
            for old, times in before.items():
                if old == value:
                    same.add(figure[0])
                elif times >= 2 and times > before[value] and _scaled(old, value):
                    off.add(figure[0])
        if len(off) >= 2 and len(off) > len(same - off):
            wrong.append(accession)
        for figure, value in figures:
            said.setdefault(figure, Counter())[value] += 1
    return wrong


def _scaled(one: float, other: float) -> bool:
    small, large = sorted((abs(one), abs(other)))
    return large in (small * 1_000, small * 1_000_000)


def _set_aside_pieces(facts: pl.DataFrame) -> pl.DataFrame:
    """A total can't be smaller than its part. When one filing says it is, the total's tag was put
    on some smaller line, such as one customer or one project."""
    same = ["metric", "unit", "start", "end"]
    parts = pl.concat(
        facts.filter(pl.col("tag") == part, ~pl.col("suspect")).select(
            *same, "accession", least=pl.col("value") * share, total=pl.lit(total)
        )
        for total, part, share in PARTS
    )
    small = (
        facts.join(parts, left_on=[*same, "accession", "tag"],
                   right_on=[*same, "accession", "total"], nulls_equal=True)
        .filter(pl.col("value") < pl.col("least"))
        .select(*SAME_FIGURE, "accession")
        .unique()
        .with_columns(piece=pl.lit(True))
    )  # fmt: skip
    found = facts.join(small, on=[*SAME_FIGURE, "accession"], how="left", nulls_equal=True,
                       maintain_order="left")  # fmt: skip
    piece = pl.col("piece").fill_null(False)
    return found.with_columns(suspect=pl.col("suspect") | piece).drop("piece")


def _set_aside_wrong_units(facts: pl.DataFrame) -> pl.DataFrame:
    """A share count about 1,000 times off the company's own last few counts was typed in the wrong
    units. Only earlier filings are used, and a real change is accepted once later counts agree."""
    counts = facts.with_row_index("row").filter(pl.col("metric") == "shares_outstanding")
    seen: list[float] = []
    wrong = []
    for row, value in counts.sort("known_at", "end").select("row", "value").iter_rows():
        usual = median(seen[-3:]) if len(seen) >= 3 else 0
        if usual and value and 500 <= max(value / usual, usual / value) <= 2000:
            wrong.append(row)
        seen.append(value)
    numbers = pl.int_range(pl.len())
    return facts.with_columns(suspect=pl.col("suspect") | numbers.is_in(wrong))


def _wrong_period(versions: pl.DataFrame) -> pl.DataFrame:
    """A revision that lands exactly on the total for another period was filed under wrong dates.
    Only what was public by then counts, so a later filing never changes an earlier view."""
    same = ["metric", "tag", "unit", "start", "value"]
    first = versions.group_by(*same, "end").agg(seen=pl.col("known_at").min())
    others = (
        versions.with_row_index("row")
        .filter(pl.col("start").is_not_null(), pl.col("value") != 0)
        .filter(pl.col("known_at") > pl.col("known_at").min().over(SAME_FIGURE))
        .join(first, on=same, suffix="_other")
        .filter(pl.col("end") != pl.col("end_other"), pl.col("seen") <= pl.col("known_at"))
    )
    numbers = pl.int_range(pl.len())
    return versions.with_columns(suspect=numbers.is_in(others["row"].unique().to_list()))


def as_of(facts: pl.DataFrame, when: datetime) -> pl.DataFrame:
    """What a reader could have known at that moment: the newest version of each figure by then."""
    seen = facts.filter(~pl.col("suspect") & (pl.col("known_at") <= when)).sort(
        "known_at", "accession"
    )
    return seen.unique(SAME_FIGURE, keep="last").sort("metric", "end", "rank")


def _worked_out(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Splits year-to-date totals that share a start date into single quarters."""
    out = []
    ends = sorted({row["end"] for row in rows})
    for shorter_end, longer_end in itertools.pairwise(ends):
        if (longer_end - shorter_end).days not in QUARTER_DAYS:
            continue
        longer = max((r for r in rows if r["end"] == longer_end), key=lambda r: r["known_at"])
        versions = sorted((r for r in rows if r["end"] == shorter_end), key=lambda r: r["known_at"])
        # Subtract the version that stood when the longer total came out. Mixing a restated total
        # with one that isn't would invent a quarter that never happened.
        by_then = [r for r in versions if r["known_at"] <= longer["known_at"]]
        shorter = by_then[-1] if by_then else versions[0]
        out.append(
            longer
            | {
                "start": shorter_end + timedelta(days=1),
                "value": longer["value"] - shorter["value"],
                "known_at": max(longer["known_at"], shorter["known_at"]),
                "derived": True,
            }
        )
    return out


def _best(by_tag: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """The preferred tag for one quarter, unless it is smaller than its own part."""
    pieces = {
        total
        for total, part, share in PARTS
        if total in by_tag
        and part in by_tag
        and by_tag[total]["value"] < by_tag[part]["value"] * share
    }
    return min((r for tag, r in by_tag.items() if tag not in pieces), key=lambda r: r["rank"])


def quarters(facts: pl.DataFrame, metric: str, when: datetime | None = None) -> pl.DataFrame:
    """Single quarters, oldest first. Gaps stay gaps."""
    metric_tags()[metric]  # An unknown name is a mistake, not missing data
    mine = facts.filter(
        (pl.col("metric") == metric) & pl.col("start").is_not_null() & ~pl.col("suspect")
    )
    if when is not None:
        mine = mine.filter(pl.col("known_at") <= when)
    found: dict[tuple[str, date], dict[str, dict[str, Any]]] = {}
    for _, group in mine.group_by("tag", "unit", "start", maintain_order=True):
        rows = [row | {"derived": False} for row in group.iter_rows(named=True)]
        newest = {row["end"]: row for row in sorted(rows, key=lambda r: r["known_at"])}
        whole = [r for r in newest.values() if (r["end"] - r["start"]).days + 1 in QUARTER_DAYS]
        for row in whole + _worked_out(rows):
            by_tag = found.setdefault((row["unit"], row["end"]), {})
            if row["tag"] not in by_tag or by_tag[row["tag"]]["derived"] > row["derived"]:
                by_tag[row["tag"]] = row
    chosen = [{name: _best(tags)[name] for name in QUARTER_SCHEMA} for tags in found.values()]
    return pl.DataFrame(chosen, schema=QUARTER_SCHEMA).sort("unit", "end")


def trailing_year(series: pl.DataFrame) -> dict[str, Any] | None:
    """The last four quarters added up, or None if they aren't four in a row in one currency."""
    if series.is_empty():
        return None
    last = series.sort("end").tail(1)["unit"].item()
    rows = series.filter(pl.col("unit") == last).sort("end").tail(4).to_dicts()
    joined = all((b["start"] - a["end"]).days == 1 for a, b in itertools.pairwise(rows))
    if len(rows) < 4 or not joined:
        return None
    return {
        "value": sum(row["value"] for row in rows),
        "unit": last,
        "start": rows[0]["start"],
        "end": rows[-1]["end"],
        "known_at": max(row["known_at"] for row in rows),
        "derived": any(row["derived"] for row in rows),
    }


# Last year's total to date, as first filed and as repeated this year, may differ by this much.
SETTLED = 0.02


def rolled_forward(facts: pl.DataFrame, metric: str) -> tuple[dict[str, Any], bool] | None:
    """The last full year, plus this year so far, minus the same months of last year. One tag
    throughout. The flag is False when last year was restated since, because then the full year and
    the months taken out of it may not describe the same business."""
    metric_tags()[metric]
    mine = facts.filter(
        (pl.col("metric") == metric) & pl.col("start").is_not_null() & ~pl.col("suspect")
    )
    found = []
    for _, group in mine.group_by("tag", "unit", maintain_order=True):
        rows = group.sort("known_at", "accession").to_dicts()

        def days(row: dict[str, Any]) -> int:
            return (row["end"] - row["start"]).days + 1

        fulls = [r for r in rows if days(r) in YEAR_DAYS]
        if not fulls:
            continue
        last = max(r["end"] for r in fulls)
        full = [r for r in fulls if r["end"] == last][-1]
        since = [r for r in rows if r["start"] == last + timedelta(days=1)]
        if not since:
            continue
        end = max(r["end"] for r in since)
        now = [r for r in since if r["end"] == end][-1]
        before = [
            r for r in rows if r["start"] == full["start"] and abs(days(r) - days(now)) <= 8
        ]  # A 53-week year moves the dates by a week
        if not before or days(now) in YEAR_DAYS:
            continue
        then = ([r for r in before if r["known_at"] <= full["known_at"]] or before[:1])[-1]
        size = max(abs(full["value"]), abs(now["value"]))
        settled = abs(then["value"] - before[-1]["value"]) <= SETTLED * size
        total = now | {
            "value": full["value"] + now["value"] - then["value"],
            "start": then["end"] + timedelta(days=1),
            "known_at": max(r["known_at"] for r in (full, now, then)),
            "derived": True,
        }
        found.append((total, settled))
    return min(found, key=lambda f: (-f[0]["end"].toordinal(), f[0]["rank"]), default=None)


def years(facts: pl.DataFrame, metric: str, when: datetime | None = None) -> pl.DataFrame:
    """Full years as reported. Many foreign companies file nothing shorter in this format."""
    metric_tags()[metric]
    mine = facts.filter(
        (pl.col("metric") == metric) & pl.col("start").is_not_null() & ~pl.col("suspect")
    )
    if when is not None:
        mine = mine.filter(pl.col("known_at") <= when)
    length = (pl.col("end") - pl.col("start")).dt.total_days() + 1
    return (
        mine.filter(length.is_between(YEAR_DAYS.start, YEAR_DAYS.stop - 1))
        .with_columns(derived=pl.lit(False))
        .sort("rank", pl.col("known_at"), descending=[False, True])
        .unique(["unit", "end"], keep="first", maintain_order=True)
        .select(list(QUARTER_SCHEMA))
        .sort("unit", "end")
    )


def acceptance_times(cik: int, client: SourceClient) -> dict[str, datetime]:
    """When EDGAR accepted each filing, in UTC. Checked against 28 original filing headers."""
    filings = client.get(f"{SUBMISSIONS}/CIK{cik:010d}.json", expect="json").json()["filings"]
    blocks = [filings["recent"]]
    for older in filings["files"]:
        blocks.append(client.get(f"{SUBMISSIONS}/{older['name']}", expect="json").json())
    return {
        accession: datetime.fromisoformat(accepted)
        for block in blocks
        for accession, accepted in zip(
            block["accessionNumber"], block["acceptanceDateTime"], strict=True
        )
    }
