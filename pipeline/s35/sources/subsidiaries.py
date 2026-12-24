"""The companies each filer owns, from the list it attaches to its yearly report at the SEC."""

import argparse
import json
import re
import sys
from collections import defaultdict
from collections.abc import Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import polars as pl

from s35.http import SourceClient, SourceFailed
from s35.settings import load_settings
from s35.sources.business import to_text
from s35.sources.sec import sec_client
from s35.universe.names import GENERIC, plain_name

SITE = "https://www.sec.gov"
ROW = re.compile(r"<tr.*?</tr>", re.I | re.S)
LINK = re.compile(r'href="(/Archives/[^"]+)"', re.I)
LONGEST_NAME = 120
SHORTEST_NAME = 6
# Words that appear in the table but aren't a company by themselves
NOT_NAMES = {"delaware", "name", "jurisdiction", "subsidiary", "germany", "canada", "united states"}


def exhibit_url(index: str, form: str) -> str | None:
    """A foreign filer's list is exhibit 8. Everyone else's is exhibit 21."""
    kind = r"EX-8(?:\.\d+)?" if form.startswith("20-F") else r"EX-21(?:\.\d+)?"
    for row in ROW.findall(index):
        link = LINK.search(row)
        if link and re.search(rf">\s*{kind}\s*<", row, re.I):
            return SITE + link.group(1)
    return None


def listed_names(page: str) -> list[str]:
    """Every line short enough to be a name. Places and headings never match a real sponsor."""
    lines = (re.sub(r"\s*[(\[]?\*?\d{0,2}\*?[)\]]?\s*$", "", x) for x in to_text(page).split("\n"))
    return sorted({plain_name(x) for x in lines if 0 < len(x) <= LONGEST_NAME} - {""})


def owners(lists: Mapping[int, Iterable[str]]) -> dict[str, int]:
    """Plain name -> the one filer that lists it. A joint venture belongs to nobody."""
    holders: dict[str, set[int]] = defaultdict(set)
    for cik, names in lists.items():
        for name in names:
            if len(name) >= SHORTEST_NAME and name not in GENERIC and name not in NOT_NAMES:
                holders[name].add(cik)
    return {name: next(iter(ciks)) for name, ciks in holders.items() if len(ciks) == 1}


def collect(rows: list[dict[str, Any]], store: Path, client: SourceClient) -> dict[str, int]:
    """One small file per company, so a stopped run picks up where it left off."""
    store.mkdir(parents=True, exist_ok=True)
    counts = {"kept": 0, "new": 0, "none": 0, "failed": 0}

    def one(row: dict[str, Any]) -> str:
        target = store / f"{row['cik']}.json"
        report = row["annual_url"]
        if target.exists() and json.loads(target.read_text("utf-8"))["report"] == report:
            return "kept"
        folder = report.rsplit("/", 1)[0]
        number = folder.rsplit("/", 1)[1]
        index = f"{folder}/{number[:10]}-{number[10:12]}-{number[12:]}-index.htm"
        try:
            url = exhibit_url(client.get(index, expect="html").text(), row["annual_form"])
            names = listed_names(client.get(url, expect="html").text()) if url else []
        except SourceFailed as err:
            print(f"{row['cik']}: {err}")
            return "failed"
        part = target.with_suffix(".part")
        body = {"cik": row["cik"], "report": report, "url": url, "names": names}
        part.write_text(json.dumps(body), "utf-8")
        part.replace(target)
        return "new" if url else "none"

    with ThreadPoolExecutor(6) as threads:
        for done, result in enumerate(threads.map(one, rows), 1):
            counts[result] += 1
            if done % 200 == 0:
                print(f"{done:,} of {len(rows):,}: {counts}", flush=True)
    return counts


def read_lists(store: Path) -> dict[int, list[str]]:
    saved = (json.loads(path.read_text("utf-8")) for path in sorted(store.glob("*.json")))
    return {body["cik"]: body["names"] for body in saved if body["names"]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--universe", type=Path, default=Path("data/universe"))
    parser.add_argument("--store", type=Path, default=Path("data/cache/subsidiaries"))
    args = parser.parse_args()
    mine = pl.read_parquet(args.universe / "placements.parquet")["key"].to_list()
    ciks = {int(key[4:]) for key in mine if key.startswith("cik:")}
    filers = pl.read_parquet(args.universe / "filers.parquet").filter(
        pl.col("cik").is_in(list(ciks))
        & pl.col("annual_form").str.contains(r"^(10-K|20-F)").fill_null(False)
    )
    print(collect(filers.to_dicts(), args.store, sec_client(load_settings())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
