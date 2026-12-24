"""Today's headline figures for every company. Run: python -m s35.figures

Sales, costs and cash flow are the last four quarters added up, or the last full year for companies
that report yearly. Balances are the newest. A figure the company stopped reporting is missing here,
with the date it was last seen, because an old number shown as today's is a wrong number.
"""

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Any

import polars as pl

from s35.financials import (
    FACTS_URL,
    metric_tags,
    parse_facts,
    quarters,
    rolled_forward,
    trailing_year,
    years,
)
from s35.settings import load_settings
from s35.sources.bulk import BulkZip, download

BULK = "https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip"
FILING = "https://www.sec.gov/Archives/edgar/data/{cik}/{folder}/{accession}-index.htm"
METRICS = tuple(metric_tags())
# A quarterly filer's newest figures are at most about six months old: a quarter, plus 90 days to
# file the year-end report, plus slack. A yearly filer's are a year, plus four months to file.
QUARTERLY_LIMIT = timedelta(days=200)
YEARLY_LIMIT = timedelta(days=500)
# Stated once a year in the 10-K, for a date six months before that year ended.
FLOAT_LIMIT = timedelta(days=680)
FIGURES = {
    "cik": pl.Int64, "metric": pl.String, "value": pl.Float64, "unit": pl.String,
    "period": pl.String, "basis": pl.String, "worked_out": pl.Boolean, "tag": pl.String,
    "form": pl.String,
    "known_at": pl.Datetime("us", "UTC"), "source": pl.String, "source_url": pl.String,
    "fetched_at": pl.Datetime("us", "UTC"), "reason": pl.String,
}  # fmt: skip


def _filing(cik: int, accession: str) -> str:
    return FILING.format(cik=cik, folder=accession.replace("-", ""), accession=accession)


def _newest(facts: pl.DataFrame, metric: str) -> tuple[dict[str, Any], str] | None:
    """The best current candidate for one metric, and how it was made."""
    mine = facts.filter(pl.col("metric") == metric, ~pl.col("suspect"))
    if metric in ("shares_outstanding", "public_float"):
        mine = mine.filter(pl.col("value") > 0)  # Nobody has none. A blank was filed as zero.
    if mine["start"].is_null().all():
        # Within one date, the preferred tag. Within one tag, the latest version.
        order = mine.sort("end", "rank", "known_at", descending=[True, False, True])
        return (order.row(0, named=True) | {"derived": False}, "balance") if len(order) else None
    full = years(facts, metric).sort("end").tail(1).to_dicts()
    rolled = rolled_forward(facts, metric)
    if rolled:
        total = rolled[0] if rolled[1] else None
    else:
        # A newly listed company can have four quarters and no full year yet. Quarters under two
        # tags don't add up to a year of anything.
        singles = quarters(facts, metric).sort("end")
        added = trailing_year(singles) if singles.tail(4)["tag"].n_unique() == 1 else None
        total = singles.tail(1).row(0, named=True) | added if added else None
    # A year the company added up itself beats ours.
    if total and not (full and full[0]["end"] >= total["end"]):
        return total, "last four quarters"
    return (full[0], "last full year") if full else None


def _one_currency(facts: pl.DataFrame) -> pl.DataFrame:
    """Some foreign companies add a dollar column for their newest year. The currency with the most
    figures lately is the one they keep their books in."""
    money = (pl.col("unit") != "shares") & (pl.col("metric") != "public_float")
    recent = facts.filter(money, pl.col("end") > pl.col("end").max() - timedelta(days=1100))
    if recent["unit"].n_unique() < 2:
        return facts
    counts = recent.unique(["metric", "start", "end", "unit"]).group_by("unit").len()
    main = counts.sort("len", "unit", descending=True)["unit"][0]
    return facts.filter(~money | (pl.col("unit") == main))


# The dearest US healthcare shares trade far below this.
MOST_A_SHARE = 10_000
# Below this, and about 1,000 times under its own past, a float was typed in thousands. Neither is
# proof alone: real penny stocks exist, and in some companies the older figures are the mistake.
LEAST_A_SHARE = 0.10


def _usual_float(facts: pl.DataFrame) -> float | None:
    """The middle of the three yearly public floats before the newest."""
    if facts.is_empty():
        return None
    stated = facts.filter(pl.col("metric") == "public_float", pl.col("value") > 0)
    yearly = stated.sort("end", "known_at").unique("end", keep="last").sort("end")["value"]
    earlier = yearly[:-1].tail(3)
    return median(earlier) if len(earlier) == 3 else None


def _contradictions(rows: dict[str, dict[str, Any]], usual_float: float | None) -> dict[str, str]:
    """Figures that can't be right next to the company's own others."""
    out = {}
    sales, gross = rows["revenue"], rows["gross_profit"]
    same = sales["period"] == gross["period"] and sales["unit"] == gross["unit"]
    if sales["value"] is not None and gross["value"] is not None and same:
        if gross["value"] > sales["value"] * 1.02:
            out["gross_profit"] = "the filing's figure can't be right: it is more than revenue"
    shares, held = rows["shares_outstanding"]["value"], rows["public_float"]["value"]
    if shares and held and held / shares > MOST_A_SHARE:
        out["public_float"] = (
            f"the filing's figure can't be right: over ${MOST_A_SHARE:,} for each share"
        )
    small = shares and held and held / shares < LEAST_A_SHARE
    if small and usual_float and 500 <= usual_float / held <= 2000:
        out["public_float"] = (
            "the filing's figure can't be right: about 1,000 times under the years before"
        )
    return out


def company_figures(facts: pl.DataFrame, now: datetime) -> list[dict[str, Any]]:
    out = []
    empty = dict.fromkeys(FIGURES)
    quarterly = False
    if not facts.is_empty():
        facts = _one_currency(facts)
        lately = pl.col("known_at") > now - timedelta(days=290)
        quarterly = not facts.filter(lately, pl.col("form").str.starts_with("10-Q")).is_empty()
    for metric in METRICS:
        row = empty | {"metric": metric, "source": "SEC"}
        if facts.is_empty():
            out.append(row | {"reason": "not in this company's SEC data"})
            continue
        cik = facts["cik"][0]
        row |= {"cik": cik, "source_url": FACTS_URL.format(cik=cik)}
        found = _newest(facts, metric)
        if not found:
            out.append(row | {"reason": "not in this company's SEC data"})
            continue
        best, basis = found
        yearly = basis == "last full year" or not quarterly
        limit = YEARLY_LIMIT if yearly else QUARTERLY_LIMIT
        if metric == "public_float":
            limit = FLOAT_LIMIT
        if now.date() - best["end"] > limit:
            out.append(row | {"reason": f"last reported for {best['end']}"})
            continue
        start = best["start"]
        out.append(
            row
            | {
                "value": best["value"],
                "unit": best["unit"],
                "period": f"{start}/{best['end']}" if start else str(best["end"]),
                "basis": basis,
                "worked_out": best["derived"],
                "tag": best["tag"],
                "form": best["form"],
                "known_at": best["known_at"],
                "source_url": _filing(cik, best["accession"]),
                "fetched_at": facts["fetched_at"][0],
            }
        )
    by_metric = {row["metric"]: row for row in out}
    for metric, why in _contradictions(by_metric, _usual_float(facts)).items():
        n = METRICS.index(metric)
        kept = {name: out[n][name] for name in ("metric", "source", "cik", "source_url")}
        out[n] = empty | kept | {"reason": why}
    return out


def read_company(
    cik: int, facts: BulkZip, filings: BulkZip, fetched_at: datetime
) -> pl.DataFrame | None:
    """One company from the SEC's two bulk files. None when it has no figures in this format."""
    name = f"CIK{cik:010d}.json"
    if name not in facts:
        return None
    raw = json.loads(facts.read(name))
    accepted: dict[str, datetime] = {}
    if name in filings:
        body = json.loads(filings.read(name))["filings"]
        older = [f["name"] for f in body["files"] if f["name"] in filings]
        for block in [body["recent"], *(json.loads(filings.read(name)) for name in older)]:
            times = zip(block["accessionNumber"], block["acceptanceDateTime"], strict=True)
            accepted |= {number: datetime.fromisoformat(when) for number, when in times}
    return parse_facts(raw, accepted, fetched_at)


def _batch(
    facts: BulkZip, filings: BulkZip, ciks: list[int], now: datetime
) -> list[dict[str, Any]]:
    fetched = datetime.fromtimestamp(facts.path.stat().st_mtime, UTC)
    out = []
    with facts as a, filings as b:
        for cik in ciks:
            table = read_company(cik, a, b, fetched)
            if table is None or table.is_empty():
                table = parse_facts({"cik": cik, "facts": {}}, {}, fetched)
            out += [row | {"cik": cik} for row in company_figures(table, now)]
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--universe", type=Path, default=Path("data/universe"))
    parser.add_argument("--cache", type=Path, default=Path("data/cache"))
    parser.add_argument("--workers", type=int, default=5)
    args = parser.parse_args()
    contact = load_settings().require("SEC_CONTACT_EMAIL").get_secret_value()
    identify = {"User-Agent": f"Sector 35 Terminal {contact}"}
    facts = download(
        "sec", BULK, args.cache / "companyfacts.zip", headers=identify, keep_for=timedelta(days=6)
    )
    placed = pl.read_parquet(args.universe / "placements.parquet").filter(
        pl.col("address").is_not_null() & pl.col("key").str.starts_with("cik:")
    )
    ciks = sorted(int(key[4:]) for key in placed["key"])
    now = datetime.now(UTC)
    size = args.workers * 4
    mine = {f"CIK{cik:010d}" for cik in ciks}
    amounts = BulkZip(facts, lambda name: name[:13] in mine)
    filings = BulkZip(args.cache / "submissions.zip", lambda name: name[:13] in mine)
    with ProcessPoolExecutor(args.workers) as pool:
        parts = [pool.submit(_batch, amounts, filings, ciks[n::size], now) for n in range(size)]
        rows = [row for part in parts for row in part.result()]
    table = pl.DataFrame(rows, schema=FIGURES).sort("cik", "metric")
    table.write_parquet(args.universe / "figures.parquet")
    print(f"{len(ciks):,} companies")
    for metric in METRICS:
        mine = table.filter(pl.col("metric") == metric)
        have = mine["value"].is_not_null().sum()
        late = mine["reason"].str.starts_with("last reported").sum()
        print(f"  {metric}: {have:,} have it, {late:,} too old to show")
    return 0


if __name__ == "__main__":
    sys.exit(main())
