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
# FINRA's codes, in the SEC's words
EXCHANGES = {"NNM": "Nasdaq", "SC": "Nasdaq", "AMEX": "NYSE American"}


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
    exchange: str | None
    adr: bool = False  # Whether the main ticker is an ADR, which can stand for several shares
    finra_tickers: tuple[str, ...] = ()  # Tickers only FINRA lists
    finra_exchange: bool = False  # Whether the exchange is FINRA's word, not the SEC's


def _plain(symbol: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", symbol.upper())


class Line(NamedTuple):
    symbol: str
    exchange: str | None
    kind: str
    current: bool  # On the SEC's list today. FINRA's file can be two weeks old.
    finra_exchange: bool


def _rank(item: Line) -> tuple[bool, bool, bool, int, str]:
    """Listed before over the counter, then the ADR, which trades more here than foreign shares."""
    over_the_counter = item.exchange == "OTC"
    foreign = item.kind != "adr" and over_the_counter
    stale = not item.current and not over_the_counter
    return (over_the_counter, foreign, stale, len(item.symbol), item.symbol)


def _company(name: str, cik: int | None, items: list[Line]) -> Company:
    items.sort(key=_rank)
    main = items[0]
    symbols = tuple(item.symbol for item in items)
    return Company(
        name,
        cik,
        main.symbol,
        symbols,
        main.exchange,
        main.kind == "adr",
        tuple(item.symbol for item in items if not item.current),
        main.finra_exchange,
    )


def _exchange(row: FinraRow) -> str:
    return EXCHANGES.get(row.market, row.market)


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

    by_cik: dict[int, list[Line]] = defaultdict(list)
    names: dict[int, str] = {}
    for row in sec:
        other = titles.get(_plain(row.symbol))
        kind = kind_of(row.symbol, other.title if other else "", market)
        if kind_of("", row.name) == "fund":
            kind = "fund"
        if kind in ("share", "adr"):
            exchange = row.exchange or (_exchange(other) if other else None)
            by_cik[row.cik].append(Line(row.symbol, exchange, kind, True, not row.exchange))
            names[row.cik] = row.name

    owners: dict[str, set[int]] = defaultdict(set)
    for cik, name in names.items():
        for each in [name, *(former or {}).get(cik, [])]:
            owners[plain_name(each)].add(cik)

    known = {_plain(row.symbol) for row in sec}
    unfiled: dict[str, list[Line]] = defaultdict(list)
    shown: dict[str, set[str]] = defaultdict(set)
    for symbol, row in sorted(titles.items()):
        if symbol in known or row.market in FUND_VENUES:
            continue
        kind = kind_of(row.symbol, row.title, market)
        name = issuer(row.title)
        key = plain_name(name)
        if kind not in ("share", "adr") or not key:
            continue
        line = Line(row.symbol, _exchange(row), kind, False, True)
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
            by_cik[cik].append(line)
            names.setdefault(cik, name)
        else:
            unfiled[key].append(line)
            shown[key].add(name)

    companies = []
    for cik, items in by_cik.items():
        companies.append(_company(names[cik], cik, items))
    for key, items in unfiled.items():
        name = max(sorted(shown[key]), key=len)
        companies.append(_company(name, None, items))
    return sorted(companies, key=lambda company: (company.primary, company.name))
