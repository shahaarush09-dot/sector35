"""What a company says it does: the business section of its latest annual report at the SEC."""

import argparse
import html
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from typing import Any

import polars as pl

from s35.http import SourceClient, SourceFailed
from s35.settings import load_settings
from s35.sources.sec import sec_client
from s35.universe.evidence import rules

SHORTEST = 2_000
LONGEST = 400_000
WHOLE = 150_000
COVER = 20_000  # A whole filing shorter than this has no business section to find
LONG_COVER = 60_000  # Forms that keep the business in an exhibit have longer covers
TITLE = 5_000
READER = 2  # Raise this to read again the filings an older version got nothing from
SHELL = re.compile(r"initial\s+business\s+combination", re.I)
SHELL_MENTIONS = 10
XBRL = re.compile(r"R\d+\.html?$")
COVERS = {"40-F": r"annual\s+information\s+form", "10-12": r"information\s+statement"}
HIDDEN = re.compile(r"<(ix:header|style|script|head)\b.*?</\1\s*>", re.I | re.S)
BLOCK = re.compile(r"</?(?:p|div|tr|br|h[1-6]|li|table|td|ul|ol|hr)\b[^>]*>", re.I)
TAG = re.compile(r"<[^>]+>")
DASH = r"[\s.:\-\u2013\u2014|]*"
SECTIONS = {
    "10-K": (
        rf"^\s*item{DASH}1{DASH}(?:description\s+of\s+)?(?:our\s+)?business\b",
        rf"^\s*item{DASH}(?:1a{DASH}risk|1b{DASH}unres|1c{DASH}cyber|2{DASH}(?:description\s+of\s+)?propert)",
    ),
    "20-F": (
        rf"^\s*item{DASH}4{DASH}information\s+on\s+the\s+company",
        rf"^\s*item{DASH}(?:4a{DASH}unres|5{DASH}operating)",
    ),
    "S-1": (r"^\s*(?:our\s+)?business\s*$", r"^\s*(?:management|regulation|directors.*)\s*$"),
}


OVERVIEW = re.compile(r"\s*(?:(?:company|business|corporate)\s+)?overview\b", re.I)


def to_text(raw: str) -> str:
    text = HIDDEN.sub(" ", raw)
    text = TAG.sub("", BLOCK.sub("\n", text))
    text = html.unescape(text).replace("\u00a0", " ")
    lines = (re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in text.split("\n"))
    return "\n".join(line for line in lines if line)


def _kind(form: str) -> str:
    if form.startswith(("20-F", "40-F")):
        return "20-F"
    return "10-K" if form.startswith("10-") else "S-1"


def business_section(raw: str, form: str) -> tuple[str, str]:
    """The longest stretch between the two headings, since a contents page has them too."""
    text = to_text(raw)
    first, last = (re.compile(p, re.I | re.M) for p in SECTIONS[_kind(form)])
    prospectus = _kind(form) == "S-1"
    ends = [found.start() for found in last.finditer(text)]
    best = ""
    for start in first.finditer(text):
        end = next((at for at in ends if at > start.end()), None)
        if not end:
            continue
        stretch = text[start.end() : end]
        # In a prospectus the real section opens with an overview. A risk factor doesn't.
        if prospectus and len(stretch) >= SHORTEST and OVERVIEW.match(stretch):
            best = stretch
            break
        if len(stretch) > len(best):
            best = stretch
    if len(best) >= SHORTEST:
        return best[:LONGEST].strip(), "business section"
    return text[:WHOLE], "whole filing"


def usable(text: str, how: str, form: str = "") -> bool:
    """False for a cover page, a fee table, or a shell that has since bought a real business."""
    shortest = LONG_COVER if form.startswith(tuple(COVERS)) else COVER
    if how == "whole filing" and len(text) < shortest:
        return False
    return len(SHELL.findall(text)) < SHELL_MENTIONS


def exhibit_choices(files: dict[str, int], main: str) -> list[str]:
    """Where the business is when the filing is only a cover: the likely names, then the biggest."""
    pages = [
        name
        for name in files
        if name.lower().endswith((".htm", ".html")) and name != main and not XBRL.match(name)
    ]
    likely = [n for n in pages if re.search(r"aif|annualinfo|99[-_.x]*[1-3](?!\d)", n.lower())]
    likely.sort(key=lambda n: (not re.search(r"aif|annualinfo", n.lower()), n))
    rest = sorted(set(pages) - set(likely[:3]), key=lambda n: (-files[n], n))
    return likely[:3] + rest[:2]


def _fetch(client: SourceClient, form: str, url: str) -> str:
    old = url.lower().endswith(".txt")  # Plain text, from before about 2010
    page = client.get(url, expect="text" if old else "html").text()
    kind = next((name for start, name in COVERS.items() if form.startswith(start)), None)
    if not kind:
        return page
    folder, main = url.rsplit("/", 1)
    listing = client.get(f"{folder}/index.json", expect="json").json()
    files = {item["name"]: int(item["size"] or 0) for item in listing["directory"]["item"]}
    for name in exhibit_choices(files, main):
        exhibit = client.get(f"{folder}/{name}", expect="html").text()
        if re.search(kind, to_text(exhibit)[:TITLE], re.I):
            return exhibit
    return page


def collect(rows: list[dict[str, Any]], store: Path, client: SourceClient) -> dict[str, int]:
    """One small file per filing, so a stopped run picks up where it left off."""
    store.mkdir(parents=True, exist_ok=True)
    counts = {"kept": 0, "new": 0, "failed": 0}

    def one(row: dict[str, Any], pool: ProcessPoolExecutor) -> str:
        target = store / f"{row['cik']}.json"
        choices = [name for name in ("annual", "backup") if row.get(f"{name}_url")]
        if target.exists():
            old = json.loads(target.read_text("utf-8"))
            same = old["url"] in [row[f"{name}_url"] for name in choices]
            read = old.get("reader") == READER or usable(old["text"], old["how"], old["form"])
            if same and read:
                return "kept"
        body = None
        for name in choices:
            form, url = row[f"{name}_form"], row[f"{name}_url"]
            try:
                page = _fetch(client, form, url)
            except SourceFailed as err:
                print(f"{row['cik']}: {err}")
                continue
            text, how = pool.submit(business_section, page, form).result()
            good = usable(text, how, form)
            if good or body is None:
                body = {
                    "cik": row["cik"], "url": url, "form": form, "reader": READER,
                    "filed": row[f"{name}_filed"].isoformat(), "how": how, "text": text,
                }  # fmt: skip
            if good:
                break
        if body is None:
            return "failed"
        part = target.with_suffix(".part")
        part.write_text(json.dumps(body), "utf-8")
        part.replace(target)
        return "new"

    with ProcessPoolExecutor(4) as pool, ThreadPoolExecutor(6) as threads:
        for done, result in enumerate(threads.map(lambda row: one(row, pool), rows), 1):
            counts[result] += 1
            if done % 200 == 0:
                print(f"{done:,} of {len(rows):,}: {counts}", flush=True)
    return counts


def reading_order(filers: pl.DataFrame, found: set[int]) -> list[dict[str, Any]]:
    """Likely healthcare first, then mixed industry codes, then everyone else."""
    rows = filers.filter(pl.col("annual_url").is_not_null()).to_dicts()
    mixed = rules()["check_codes"]
    return sorted(rows, key=lambda r: (r["cik"] not in found, r["sic"] not in mixed, r["cik"]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--universe", type=Path, default=Path("data/universe"))
    parser.add_argument("--store", type=Path, default=Path("data/cache/business"))
    args = parser.parse_args()
    found = pl.read_parquet(args.universe / "companies.parquet").filter(pl.col("status") != "gone")
    filers = pl.read_parquet(args.universe / "filers.parquet")
    rows = reading_order(filers, set(found["cik"].drop_nulls()))
    print(f"{len(rows):,} yearly reports and prospectuses to read", flush=True)
    print(collect(rows, args.store, sec_client(load_settings())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
