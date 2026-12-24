"""Every company with a US ticker, from the SEC's list and FINRA's file. No typed ticker lists."""

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from typing import NamedTuple

from s35.universe.names import plain_name
from s35.universe.titles import CUT_AT, issuer, kind_of, without_fragment

# These two venues list funds. A real company there still arrives through the SEC's list.
FUND_VENUES = {"ARCA", "BZX"}


class SecRow(NamedTuple):
    cik: int
    name: str
    symbol: str
    exchange: str | None


class FinraRow(NamedTuple):
    symbol: str
    title: str
    market: str


@dataclass(frozen=True)
class Company:
    name: str
    cik: int | None
    primary: str
    symbols: tuple[str, ...]
    exchange: str


def _plain(symbol: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", symbol.upper())


def _rank(item: tuple[str, str, str]) -> tuple[bool, bool, int, str]:
    """Listed before over the counter, then the ADR, which trades more here than foreign shares."""
    symbol, exchange, kind = item
    return (exchange == "OTC", kind != "adr" and exchange == "OTC", len(symbol), symbol)


def gather(
    sec: Iterable[SecRow],
    finra: Iterable[FinraRow],
    former: Mapping[int, list[str]] | None = None,
    name_index: Mapping[str, AbstractSet[int]] | None = None,
) -> list[Company]:
    """`former` holds past names. `name_index` finds filers the SEC's ticker list leaves out."""
    titles = {_plain(row.symbol): row for row in finra}
    sec = sorted(sec, key=lambda row: (row.cik, row.symbol))
    market = set(titles) | {_plain(row.symbol) for row in sec}

    by_cik: dict[int, list[tuple[str, str, str]]] = defaultdict(list)
    names: dict[int, str] = {}
    for row in sec:
        title = titles[_plain(row.symbol)].title if _plain(row.symbol) in titles else ""
        kind = kind_of(row.symbol, title, market)
        if kind in ("share", "adr"):
            by_cik[row.cik].append((row.symbol, row.exchange or "unknown", kind))
            names[row.cik] = row.name

    owners: dict[str, set[int]] = defaultdict(set)
    for cik, name in names.items():
        for each in [name, *(former or {}).get(cik, [])]:
            owners[plain_name(each)].add(cik)

    known = {_plain(row.symbol) for row in sec}
    unfiled: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    shown: dict[str, set[str]] = defaultdict(set)
    for symbol, row in sorted(titles.items()):
        if symbol in known or row.market in FUND_VENUES:
            continue
        kind = kind_of(row.symbol, row.title, market)
        name = issuer(row.title)
        key = plain_name(name)
        if kind not in ("share", "adr") or not key:
            continue
        exchange = "OTC" if row.market == "OTC" else row.market
        # A name decides only when exactly one company has it.
        same = owners.get(key) or set()
        shorter = without_fragment(name)
        if not same and shorter:
            key = plain_name(shorter)
            same = owners.get(key) or set()
        if not same and len(name) < CUT_AT:
            same = (name_index or {}).get(key) or set()
        if len(same) == 1:
            cik = next(iter(same))
            by_cik[cik].append((row.symbol, exchange, kind))
            names.setdefault(cik, name)
        else:
            unfiled[key].append((row.symbol, exchange, kind))
            shown[key].add(name)

    companies = []
    for cik, items in by_cik.items():
        items.sort(key=_rank)
        symbols = tuple(item[0] for item in items)
        companies.append(Company(names[cik], cik, symbols[0], symbols, items[0][1]))
    for key, items in unfiled.items():
        items.sort(key=_rank)
        symbols = tuple(item[0] for item in items)
        name = max(sorted(shown[key]), key=len)
        companies.append(Company(name, None, symbols[0], symbols, items[0][1]))
    return sorted(companies, key=lambda company: (company.primary, company.name))
