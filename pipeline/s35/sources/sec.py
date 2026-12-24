"""The SEC's list of tickers and its bulk file of every company's filings."""

import json
import re
from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from typing import Any

import polars as pl

from s35.http import SourceClient
from s35.settings import Settings
from s35.sources.bulk import BulkZip
from s35.universe.gather import SecRow
from s35.universe.names import plain_name

TICKERS = "https://www.sec.gov/files/company_tickers_exchange.json"
BULK = "https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip"
NAMES = "https://www.sec.gov/Archives/edgar/cik-lookup-data.txt"
ARCHIVE = "https://www.sec.gov/Archives/edgar/data"
YEARLY = ("10-K", "20-F", "40-F", "10-KT")
# Best first: a final prospectus, then its drafts, then a registration without an offering.
PROSPECTUS = (
    "424B4", "S-1/A", "F-1/A", "S-1", "F-1", "20-FR12B", "10-12G/A", "10-12B/A", "10-12G", "10-12B",
)  # fmt: skip
FEE_TABLE = re.compile(r"fee|ex[-_]?107", re.I)  # An amendment can hold nothing else
COMPANY = {
    "cik": pl.Int64, "name": pl.String, "sic": pl.String, "sic_name": pl.String,
    "former_names": pl.List(pl.String), "annual_form": pl.String, "annual_filed": pl.Date,
    "annual_url": pl.String, "backup_form": pl.String, "backup_filed": pl.Date,
    "backup_url": pl.String, "last_filed": pl.Date, "recent_forms": pl.List(pl.String),
}  # fmt: skip


def sec_client(settings: Settings) -> SourceClient:
    """Every job shares one limit of eight requests a second, under the SEC's ten."""
    contact = settings.require("SEC_CONTACT_EMAIL").get_secret_value()
    return SourceClient("sec", 0.125, headers={"User-Agent": f"Sector 35 Terminal {contact}"})


def ticker_list(client: SourceClient) -> list[SecRow]:
    body = client.get(TICKERS, expect="json").json()
    if body["fields"] != ["cik", "name", "ticker", "exchange"]:
        raise ValueError("the SEC changed the columns of its ticker list")
    return [SecRow(*row) for row in body["data"]]


def name_index(text: str) -> dict[str, set[int]]:
    """Every name the SEC has ever filed under, past names included."""
    index: dict[str, set[int]] = defaultdict(set)
    for line in text.splitlines():
        name, _, cik = line.strip().rstrip(":").rpartition(":")
        if name and cik.isdigit():
            index[plain_name(name)].add(int(cik))
    return dict(index)


def _row(cik: int, body: dict[str, Any]) -> dict[str, Any]:
    recent = body["filings"]["recent"]
    forms: list[str] = recent["form"]
    documents: list[str] = recent["primaryDocument"]
    real = [i for i in range(len(forms)) if not FEE_TABLE.search(documents[i])]
    yearly = next((i for i in real if forms[i] in YEARLY), None)
    offers = [i for i in real if forms[i] in PROSPECTUS]
    if yearly is None:
        ranked = sorted(offers, key=lambda i: (PROSPECTUS.index(forms[i]), i))
    else:  # A prospectus from after a merger describes the new business
        ranked = [yearly, *(i for i in offers if i < yearly)]

    def filing(name: str, at: int | None) -> dict[str, Any]:
        if at is None:
            return {f"{name}_form": None, f"{name}_filed": None, f"{name}_url": None}
        folder = recent["accessionNumber"][at].replace("-", "")
        return {
            f"{name}_form": forms[at],
            f"{name}_filed": date.fromisoformat(recent["filingDate"][at]),
            f"{name}_url": f"{ARCHIVE}/{cik}/{folder}/{documents[at]}",
        }

    return {
        "cik": cik,
        "name": body["name"],
        "sic": body.get("sic") or None,
        "sic_name": body.get("sicDescription") or None,
        "former_names": [old["name"] for old in body.get("formerNames") or []],
        **filing("annual", ranked[0] if ranked else None),
        **filing("backup", ranked[1] if len(ranked) > 1 else None),
        "last_filed": date.fromisoformat(max(recent["filingDate"])) if forms else None,
        "recent_forms": sorted(set(forms)),
    }


def main_records(path: Path) -> BulkZip:
    """The SEC's file of filing histories, without the older pages of long ones."""
    return BulkZip(path, lambda name: len(name) == len("CIK0000000001.json"))


def bulk_companies(archive: BulkZip, ciks: Iterable[int]) -> pl.DataFrame:
    rows = []
    with archive:
        for cik in sorted(ciks):
            name = f"CIK{cik:010d}.json"
            if name in archive:
                rows.append(_row(cik, json.loads(archive.read(name))))
    return pl.DataFrame(rows, schema=COMPANY)
