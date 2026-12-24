"""What the large healthcare funds hold, from their own SEC filings (Form N-PORT)."""

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date

from s35.http import SourceClient, SourceFailed

FUNDS = "https://www.sec.gov/files/company_tickers_mf.json"
FILINGS = "https://www.sec.gov/cgi-bin/browse-edgar"
SPACE = {"n": "http://www.sec.gov/edgar/nport"}


@dataclass(frozen=True)
class Holdings:
    fund: str
    period: date
    url: str
    names: frozenset[str]


def parse_holdings(body: bytes) -> tuple[date, set[str]]:
    root = ET.fromstring(body)  # noqa: S314 (from sec.gov, and this parser loads no outside files)
    period = root.findtext(".//n:repPdDate", None, SPACE)
    if not period:
        raise ValueError("fund filing has no period")
    names = set()
    for item in root.iterfind(".//n:invstOrSec", SPACE):
        name = item.findtext("n:name", "", SPACE).strip()
        if item.findtext("n:assetCat", None, SPACE) == "EC" and name not in ("", "N/A"):
            names.add(name)
    return date.fromisoformat(period), names


def fund_holdings(client: SourceClient, tickers: list[str]) -> list[Holdings]:
    series = {row[3]: row[1] for row in client.get(FUNDS, expect="json").json()["data"]}
    out = []
    for ticker in tickers:
        query = {"action": "getcompany", "CIK": series[ticker], "type": "NPORT-P"}
        feed = client.get(FILINGS, {**query, "count": "10", "output": "atom"}, expect="xml").text()
        link = re.search(r"<filing-href>(.*?)</filing-href>", feed)
        if not link:
            raise SourceFailed(f"no holdings filing for {ticker}")
        folder = link[1].rsplit("/", 1)[0]
        period, names = parse_holdings(client.get(f"{folder}/primary_doc.xml", expect="xml").body)
        out.append(Holdings(ticker, period, link[1], frozenset(names)))
    return out
