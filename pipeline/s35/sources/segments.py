"""How each company splits its yearly revenue, from the SEC's Financial Statement and Notes data."""

import json
import re
import zipfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import polars as pl

from s35.calendar import NEW_YORK

WORDS = Path(__file__).parents[3] / "config/segment_words.json"
ARCHIVE = "https://www.sec.gov/Archives/edgar/data"
REVENUE = (
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
    "SalesRevenueNet",
    "Revenue",  # The international accounting standard's name for it
)
ANNUAL = ("10-K", "10-K/A", "10-KT", "20-F", "20-F/A", "40-F")
AXES = ("BusinessSegments", "ProductOrService")
OPERATING = "ConsolidationItems=OperatingSegments"
# Segments often leave out small corporate items, or count sales between segments.
ADDS_UP = (0.9, 1.1)
SPLITS = {
    "cik": pl.Int64, "accession": pl.String, "period_end": pl.Date, "unit": pl.String,
    "axis": pl.String, "segment": pl.String, "value": pl.Float64, "total": pl.Float64,
    "known_at": pl.Datetime("us", "UTC"), "source": pl.String, "source_url": pl.String,
}  # fmt: skip


@dataclass(frozen=True)
class Exposure:
    share: float | None  # None when no segment's name shows whether it's healthcare
    group: str | None  # The subsector with more than half of segment revenue


def _table(archive: zipfile.ZipFile, name: str, columns: list[str]) -> pl.DataFrame:
    return pl.read_csv(
        archive.read(name),
        separator="\t",
        quote_char=None,
        infer_schema=False,
        columns=columns,
        truncate_ragged_lines=True,
        encoding="utf8-lossy",
    )


def _one_axis(segments: str) -> tuple[str, str] | None:
    parts = [part for part in segments.split(";") if part and part != OPERATING]
    axis, _, member = parts[0].partition("=") if len(parts) == 1 else ("", "", "")
    return (axis, member) if axis in AXES and member else None


def annual_splits(path: Path) -> pl.DataFrame:
    """One row per segment, for the newest full year in each annual report."""
    with zipfile.ZipFile(path) as archive:
        sub = _table(archive, "sub.tsv", ["adsh", "cik", "form", "accepted"])
        dim = _table(archive, "dim.tsv", ["dimhash", "segments"])
        num = _table(
            archive, "num.tsv", ["adsh", "tag", "ddate", "qtrs", "uom", "dimh", "value", "coreg"]
        )
    rows = (
        num.filter(
            pl.col("tag").is_in(REVENUE) & (pl.col("qtrs") == "4") & pl.col("coreg").is_null()
        )
        .join(sub.filter(pl.col("form").is_in(ANNUAL)), on="adsh")
        .join(dim, left_on="dimh", right_on="dimhash")
        .with_columns(pl.col("value").cast(pl.Float64), pl.col("segments").fill_null(""))
        .drop_nulls("value")
        .filter(pl.col("ddate") == pl.col("ddate").max().over("adsh"))
    )
    out = []
    for (adsh,), filing in rows.group_by("adsh", maintain_order=True):
        if best := _split(filing):
            unit, axis, values, total = best
            first = filing.row(0, named=True)
            folder = str(adsh).replace("-", "")
            when = pl.Series([first["accepted"][:19]]).str.to_datetime("%Y-%m-%d %H:%M:%S")
            known = when.dt.replace_time_zone(str(NEW_YORK), ambiguous="latest")
            for segment, value in values.items():
                out.append(
                    {
                        "cik": int(first["cik"]),
                        "accession": adsh,
                        "period_end": pl.Series([first["ddate"]]).str.to_date("%Y%m%d").item(),
                        "unit": unit,
                        "axis": axis,
                        "segment": segment,
                        "value": value,
                        "total": total,
                        "known_at": known.dt.convert_time_zone("UTC").item(),
                        "source": "SEC",
                        "source_url": f"{ARCHIVE}/{first['cik']}/{folder}/",
                    }
                )
    return pl.DataFrame(out, schema=SPLITS)


def _split(filing: pl.DataFrame) -> tuple[str, str, dict[str, float], float] | None:
    """The split that comes closest to the company's total. None if none of them does."""
    found: dict[tuple[str, str, str], dict[str, list[float]]] = {}
    totals: dict[tuple[str, str], float] = {}
    for row in filing.iter_rows(named=True):
        place = (row["tag"], row["uom"])
        if not row["segments"]:
            totals[place] = max(row["value"], totals.get(place, 0))
        elif one := _one_axis(row["segments"]):
            axis, member = one
            found.setdefault((*place, axis), {}).setdefault(member, []).append(row["value"])
    best = None
    for (tag, unit, axis), members in found.items():
        total = totals.get((tag, unit), 0)
        values = {name: max(each) for name, each in members.items() if max(each) > 0}
        if total <= 0 or len(values) < 2:
            continue
        ratio = sum(values.values()) / total
        if ADDS_UP[0] <= ratio <= ADDS_UP[1]:
            order = (AXES.index(axis), abs(ratio - 1), REVENUE.index(tag))
            if best is None or order < best[0]:
                best = (order, (unit, axis, values, total))
    return best[1] if best else None


def latest_splits(tables: Iterable[pl.DataFrame]) -> pl.DataFrame:
    every = pl.concat(list(tables))
    newest = every.sort("known_at", "accession").group_by("cik").agg(pl.col("accession").last())
    return every.join(newest, on=["cik", "accession"]).sort("cik", "segment")


@cache
def _words() -> dict[str, re.Pattern[str]]:
    raw = json.loads(WORDS.read_text("utf-8"))
    return {name: re.compile(words, re.I) for name, words in raw.items() if name[0] != "_"}


def exposure(split: Mapping[str, float]) -> Exposure:
    """Reads segment names. "MedSurg" says healthcare. "ElectronicInstruments" says nothing."""
    total = sum(split.values())
    names = _words()
    care = {name: value for name, value in split.items() if names["healthcare"].search(name)}
    if not care or not total:
        return Exposure(None, None)
    groups: dict[str, float] = {}
    for name, value in care.items():
        fits = [group for group, words in names.items() if len(group) == 2 and words.search(name)]
        if len(fits) == 1:
            groups[fits[0]] = groups.get(fits[0], 0) + value
    main = max(groups, key=lambda g: groups[g], default=None)
    return Exposure(sum(care.values()) / total, main if main and groups[main] > total / 2 else None)


def read_folder(folder: Path) -> pl.DataFrame:
    """Reads each month's file once and keeps the small result beside it."""
    tables = []
    for path in sorted(folder.glob("*.zip")):
        saved = path.with_suffix(".parquet")
        if not saved.exists() or saved.stat().st_mtime < path.stat().st_mtime:
            annual_splits(path).write_parquet(saved)
        tables.append(pl.read_parquet(saved))
    return latest_splits(tables) if tables else pl.DataFrame(schema=SPLITS)
