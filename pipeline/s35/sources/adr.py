"""How many ordinary shares one US-traded share stands for, from the annual report.

A foreign company counts ordinary shares, but its US ticker is often an ADR that stands for several
of them or for part of one. Without this ratio its market value could be a thousand times wrong.
"""

import argparse
import json
import re
import sys
from collections.abc import Iterable
from collections.abc import Set as AbstractSet
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import polars as pl

from s35.calendar import new_york_time
from s35.http import SourceClient, SourceFailed
from s35.settings import load_settings
from s35.sources.bulk import BulkZip
from s35.sources.business import to_text
from s35.sources.sec import sec_client

READER = 1  # Raise this to read every front page again
FOREIGN = ("20-F", "40-F")
US_STATES = frozenset(
    "AL AK AZ AR CA CO CT DE DC FL GA GU HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH "
    "NJ NM NY NC ND OH OK OR PA PR RI SC SD TN TX UT VT VA VI WA WV WI WY".split()
)
SCHEMA = {
    "cik": pl.Int64, "adr": pl.Boolean, "value": pl.Float64, "reason": pl.String,
    "page_adr": pl.Boolean, "page_ratio": pl.Float64, "form": pl.String, "filed": pl.Date,
    "source_url": pl.String, "known_at": pl.Datetime("us", "UTC"),
    "fetched_at": pl.Datetime("us", "UTC"), "reader": pl.Int64,
}  # fmt: skip

ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen"
).split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
WORTH = {w: n for n, w in enumerate(ONES)} | {w: 10 * n for n, w in enumerate(TENS, 2)}
SCALES = {"hundred": 100, "thousand": 1_000}
PARTS = {
    "half": 2, "third": 3, "quarter": 4, "fourth": 4, "fifth": 5, "eighth": 8, "tenth": 10,
    "twentieth": 20, "hundredth": 100,
}  # fmt: skip
WORD = "|".join([*WORTH, *SCALES])
PART = re.compile(
    rf"\b({'|'.join(ONES[1:10])})\s+({'|'.join(PARTS)})s?\b(?:\s+of\s+(?:an?|one)\b)?"
)
SPELLED = re.compile(rf"\b(?:{WORD})(?:\s+(?:and\s+)?(?:{WORD}))*\b")
DIGITS = re.compile(r"\d[\d,]*(?:\.\d+)?")

DEPOSITARY = r"american\s+deposit[ao]ry\s+(?:shares?|receipts?)|\badss?\b|\badrs?\b"
STATED = re.compile(
    rf"(?:{DEPOSITARY})(?P<before>.{{0,160}}?)\brepresent(?:ing|s)?\b(?P<after>.{{0,160}}?)\bshares?\b",
    re.I | re.S,
)
NUMBER_OF_ADRS = re.compile(rf"\beach\s+(?P<count>[\w\s(),-]{{3,40}}?)\s*(?:{DEPOSITARY})", re.I)
# The form's own header names Section 12(b) too, so this needs the whole phrase.
START = re.compile(
    r"registered(?:\s+or\s+to\s+be\s+registered)?,?\s+pursuant\s+to\s+section\s+12\s*\(b\)", re.I
)
# Elsewhere in the report only a plain statement about one ADR counts, not a sale of many of them.
AMOUNT = (
    r"(?P<shares>[\w\s(),.-]{1,60}?)\s*(?:of\s+our\s+)?"
    r"(?:ordinary|common|equity|class\s+\w)?\s*shares?\b"
)
INSIDE = (
    re.compile(
        rf"\b(?:each|one|an)\s+(?:{DEPOSITARY})\W{{1,4}}represent(?:s|ing)\s+{AMOUNT}", re.I
    ),
    re.compile(
        rf"(?:{DEPOSITARY})\W{{1,4}}(?:with\s+)?each(?:\s+of\s+which)?\s+"
        rf"represent(?:s|ing)\s+{AMOUNT}",
        re.I,
    ),
    re.compile(
        rf"\b(?P<adrs>{'|'.join(ONES[2:])}|\d+)\s+(?:{DEPOSITARY})\s+represent(?:ing)?\s+{AMOUNT}",
        re.I,
    ),
)
HISTORY = re.compile(r"\b(?:chang|split|prior|previous|former|from\s+one\b)", re.I)
SENTENCE = re.compile(r"(?<=[.;])\s+(?=[A-Z“\"])")
END = re.compile(r"indicate\s+(?:by|the)\b", re.I)


def _number(words: str) -> float | None:
    """One clear number, in words, digits or both. None when there is none, or two that differ."""
    words = re.sub(r"(?<=[a-z])\s*-\s*(?=[a-z])", " ", words.lower())
    parts = [WORTH[found[1]] / PARTS[found[2]] for found in PART.finditer(words)]
    words = PART.sub(" ", words)
    whole = set()
    for found in SPELLED.finditer(words):
        total = group = 0
        for word in re.findall(WORD, found[0]):
            if word in WORTH:
                group += WORTH[word]
            elif word == "hundred":
                group = max(group, 1) * 100
            else:
                total, group = total + max(group, 1) * SCALES[word], 0
        whole.add(float(total + group))
    whole |= {float(found.replace(",", "")) for found in DIGITS.findall(words)}
    if len(whole) > 1 or len(parts) > 1 or not (whole or parts):
        return None
    return sum(whole) + sum(parts) or None


def ratio(page: str) -> float | None:
    found = STATED.search(page)
    if not found:
        return None
    shares = _number(found["after"])
    several = NUMBER_OF_ADRS.search(page, found.start(), found.start("after"))
    adrs = _number(several["count"]) if several else 1.0
    return shares / adrs if shares and adrs else None


def front_page(text: str) -> str:
    """The list of registered shares. Below it, the contents page always names ADRs."""
    start = START.search(text)
    if not start:
        return ""
    end = END.search(text, start.end())
    return text[start.end() : min(end.start() if end else len(text), start.end() + 6_000)]


def ratio_inside(text: str) -> float | None:
    """The ratio the rest of the report gives, if every plain statement of it agrees."""
    found = set()
    for sentence in SENTENCE.split(text):
        if "represent" not in sentence or HISTORY.search(sentence):
            continue
        for pattern in INSIDE:
            for match in pattern.finditer(sentence):
                shares = _number(match["shares"])
                adrs = _number(match["adrs"]) if "adrs" in pattern.groupindex else 1.0
                if shares and adrs:
                    found.add(shares / adrs)
    return found.pop() if len(found) == 1 else None


def reading(text: str) -> tuple[bool, float | None] | None:
    """Whether the front page lists an ADR, and its ratio. None when there's no such list."""
    page = re.sub(r"[\s\u200b]+", " ", front_page(text))
    if not page:
        return None
    if not re.search(DEPOSITARY, page, re.I):
        return False, None
    return True, ratio(page) or ratio_inside(re.sub(r"[\s\u200b]+", " ", text))


def shares_behind(
    title_says_adr: bool, listed: bool, page: tuple[bool, float | None]
) -> tuple[bool, float | None, str | None]:
    """Whether the ticker is an ADR, how many shares it stands for, and why that's missing."""
    page_says_adr, stated = page
    if title_says_adr or (listed and page_says_adr):
        if not page_says_adr:
            return True, None, "its annual report doesn't mention its ADR"
        why = "its annual report doesn't say clearly how many shares one ADR stands for"
        return True, stated, None if stated else why
    if page_says_adr:
        return False, None, "its ticker isn't marked as an ADR, so we can't tell what it stands for"
    return False, 1.0, None


def known_at(filed: date) -> datetime:
    return new_york_time(filed, 23, 59).replace(second=59)


def read_all(
    rows: list[dict[str, Any]], old: dict[int, dict[str, Any]], client: SourceClient
) -> list[dict[str, Any]]:
    """Reads each new annual report once. A failed read keeps the last good one."""

    def one(row: dict[str, Any], pool: ProcessPoolExecutor) -> dict[str, Any] | None:
        kept = old.get(row["cik"])
        same = kept and (kept["source_url"], kept["reader"]) == (row["annual_url"], READER)
        if not same:
            try:
                raw = client.get(row["annual_url"], expect="html").text()
            except SourceFailed as err:
                print(f"{row['cik']}: {err}")
            else:
                page = pool.submit(_read, raw).result() or (None, None)
                kept = {
                    "cik": row["cik"], "page_adr": page[0], "page_ratio": page[1],
                    "form": row["annual_form"], "filed": row["annual_filed"],
                    "source_url": row["annual_url"], "known_at": known_at(row["annual_filed"]),
                    "fetched_at": datetime.now(UTC), "reader": READER,
                }  # fmt: skip
        if not kept:
            return None
        if kept["page_adr"] is None:
            adr, value, why = row["adr"], None, "its annual report has no list of registered shares"
        else:
            page = (kept["page_adr"], kept["page_ratio"])
            adr, value, why = shares_behind(row["adr"], row["listed"], page)
        return kept | {"adr": adr, "value": value, "reason": why}

    with ProcessPoolExecutor(4) as pool, ThreadPoolExecutor(6) as threads:
        return [row for row in threads.map(lambda r: one(r, pool), rows) if row]


def _read(raw: str) -> tuple[bool, float | None] | None:
    return reading(to_text(raw))


def incorporated_abroad(submissions: Path, ciks: Iterable[int]) -> set[int]:
    """Anyone the SEC doesn't show as incorporated in the US, blanks included."""
    names = {f"CIK{cik:010d}.json": cik for cik in ciks}
    with BulkZip(submissions, names.keys()) as filings:
        return {
            cik
            for name, cik in names.items()
            if name in filings
            and json.loads(filings.read(name)).get("stateOfIncorporation") not in US_STATES
        }


def to_read(universe: Path, abroad: AbstractSet[int] = frozenset()) -> list[dict[str, Any]]:
    """Every placed company that is foreign, files as one, or trades as an ADR."""
    placed = pl.read_parquet(universe / "placements.parquet").filter(
        pl.col("address").is_not_null() & pl.col("key").str.starts_with("cik:")
    )
    markets = pl.read_parquet(universe / "everyone.parquet").select(
        "cik",
        pl.col("adr").fill_null(False),
        (pl.col("exchange").is_not_null() & (pl.col("exchange") != "OTC")).alias("listed"),
    )
    filers = pl.read_parquet(universe / "filers.parquet")
    # Amarin files like an American company, and only its class list names its ADR.
    counted = universe / "share_counts.parquet"
    named = pl.read_parquet(counted).filter("adr")["cik"].to_list() if counted.exists() else []
    maybe = [*named, *abroad]
    foreign = pl.col("annual_form").str.starts_with(FOREIGN[0]) | pl.col(
        "annual_form"
    ).str.starts_with(FOREIGN[1])
    return (
        placed.select(pl.col("key").str.slice(4).cast(pl.Int64).alias("cik"))
        .join(markets.unique("cik"), on="cik")
        .join(filers.select("cik", "annual_form", "annual_filed", "annual_url"), on="cik")
        .filter(
            pl.col("annual_url").is_not_null(), foreign | pl.col("adr") | pl.col("cik").is_in(maybe)
        )
        .sort("cik")
        .to_dicts()
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--universe", type=Path, default=Path("data/universe"))
    parser.add_argument("--cache", type=Path, default=Path("data/cache"))
    args = parser.parse_args()
    keys = pl.read_parquet(args.universe / "placements.parquet").filter(
        pl.col("address").is_not_null() & pl.col("key").str.starts_with("cik:")
    )["key"]
    abroad = incorporated_abroad(args.cache / "submissions.zip", [int(key[4:]) for key in keys])
    target = args.universe / "adr.parquet"
    old = {r["cik"]: r for r in pl.read_parquet(target).to_dicts()} if target.exists() else {}
    found = read_all(to_read(args.universe, abroad), old, sec_client(load_settings()))
    table = pl.DataFrame(found, schema=SCHEMA)
    table.write_parquet(target)
    adrs = table.filter("adr")
    print(f"{table.height:,} foreign companies, {adrs.height:,} with an ADR, "
          f"{adrs['value'].count():,} of those with a ratio")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
