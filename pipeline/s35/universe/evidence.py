"""Which companies are healthcare, and what shows it. A code or a name alone never settles it."""

import json
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any, Literal, NamedTuple

from s35.universe.gather import Company
from s35.universe.names import GENERIC, core_name, plain_name
from s35.universe.titles import CUT_AT

RULES = Path(__file__).parents[3] / "config/healthcare_rules.json"
# Shorter words are shared by too many companies to match on their own.
SHORTEST_CORE = 5
Status = Literal["confirmed", "likely", "review", "blank check", "no"]


@cache
def rules() -> dict[str, Any]:
    return json.loads(RULES.read_text("utf-8"))


@dataclass(frozen=True)
class Signal:
    kind: str
    detail: str


@dataclass(frozen=True)
class Verdict:
    company: Company
    status: Status
    signals: tuple[Signal, ...]


@dataclass(frozen=True)
class Records:
    """Names found in public records, with how often. Funds list the names they hold."""

    trials: Mapping[str, int] = field(default_factory=dict)
    drugs: Mapping[str, int] = field(default_factory=dict)
    devices: Mapping[str, int] = field(default_factory=dict)
    funds: Mapping[str, AbstractSet[str]] = field(default_factory=dict)
    owned: Mapping[str, int] = field(default_factory=dict)  # Subsidiary name -> its parent


class Match(NamedTuple):
    company: Company
    exact: bool  # The company's present, full name. Not a shortened or past one


def _family(name: str, core: Mapping[str, set[Company]]) -> set[Company]:
    """The company a unit is named after: "Kite, a Gilead Company", "Astellas Pharma Global"."""
    config = rules()["families"]
    said = re.search(config["says_so"], name, re.I)
    if said:
        parent = core.get(core_name(next(filter(None, said.groups()))), set())
        if len(parent) == 1:
            return parent
    words = plain_name(name).split()
    for size in range(len(words), 0, -1):
        start = " ".join(words[:size])
        known = config["brands"].get(start)
        if known:
            return core.get(known, set())
        rest = set(words[size:])
        long_enough = len(start) >= SHORTEST_CORE and start not in GENERIC
        if long_enough and start in core and rest and rest <= {*GENERIC, *config["unit_words"]}:
            return core[start]
    return set()


def match_names(
    names: Iterable[str],
    companies: Iterable[Company],
    former: Mapping[int | None, list[str]],
    owned: Mapping[str, int] | None = None,
) -> dict[str, Match]:
    """A name counts only if it can mean one company, or a subsidiary that one company lists."""
    companies = list(companies)
    parents = {c.cik: c for c in companies if c.cik}
    present: dict[str, set[Company]] = defaultdict(set)
    known: dict[str, set[Company]] = defaultdict(set)
    core: dict[str, set[Company]] = defaultdict(set)
    for company in companies:
        full = company.name
        if company.cik is None and len(full) == CUT_AT:
            full = full.rsplit(" ", 1)[0]
        present[plain_name(full)].add(company)
        for name in [full, *(former.get(company.cik, []) if company.cik else [])]:
            known[plain_name(name)].add(company)
            core[core_name(name)].add(company)
    found = {}
    for name in names:
        same = known.get(plain_name(name), set())
        exact = len(same) == 1 and same == present.get(plain_name(name))
        if not same and len(name) == CUT_AT:  # Cut mid-word, so the last word is unreliable
            same = known.get(plain_name(name.rsplit(" ", 1)[0]), set())
        short = core_name(name)
        if not same and len(short) >= SHORTEST_CORE and short not in GENERIC:
            same = core.get(short, set())
        parent = parents.get((owned or {}).get(plain_name(name)))
        if not same and parent:
            same = {parent}
        if not same:
            same = _family(name, core)
        if len(same) == 1:
            found[name] = Match(next(iter(same)), exact)
    return found


def _status(sic: str | None, kinds: set[str], funds: int, many: bool) -> Status:
    records = kinds - {"name", "industry code", "possible match"}
    # A finished merger often leaves the old code in place, so records outrank it.
    if sic == rules()["blank_check_code"] and not records:
        return "blank check"
    if sic in rules()["core_codes"]:
        return "confirmed" if records else "likely"
    if "fund holding" in kinds:
        if funds == 1 and len(records) == 1 and sic and sic.startswith("6"):
            return "review"  # Often what a biotech became after a merger
        return "confirmed" if len(records) >= 2 else "likely"
    if sic in rules()["check_codes"] and (records - {"FDA device record"} or many):
        return "likely"
    if sic is None or sic == rules()["blank_check_code"]:
        two = len(kinds - {"possible match"}) >= 2
        if records and (two or many):
            return "confirmed" if len(records) >= 2 and "name" in kinds else "likely"
    return "review" if kinds - {"industry code"} else "no"


def judge(
    companies: list[Company],
    sics: Mapping[int | None, str | None],
    former: Mapping[int | None, list[str]],
    records: Records,
) -> list[Verdict]:
    core_codes, check_codes = rules()["core_codes"], rules()["check_codes"]
    codes = {c: sics.get(c.cik) if c.cik else None for c in companies}
    named = {c for c in companies if any(w in c.name.lower() for w in rules()["name_words"])}
    healthcare = named | {c for c in companies if codes[c] in core_codes}

    def matches(names: Iterable[str]) -> dict[str, Company]:
        """'IMPAX' in an FDA file is not Impax the fund manager, so a loose match needs support."""
        found = match_names(names, companies, former, records.owned).items()
        return {name: m.company for name, m in found if m.exact or m.company in healthcare}

    signals: dict[Company, list[Signal]] = defaultdict(list)
    # Funds first: what a healthcare fund holds supports a loose match in the FDA's files.
    holders: dict[Company, list[str]] = defaultdict(list)
    vouched = (None, *rules()["no_business_codes"], *check_codes)
    for fund, names in records.funds.items():
        found = match_names(names, companies, former).values()
        for company in {
            m.company
            for m in found
            if m.exact or m.company in healthcare or codes[m.company] in check_codes
        }:
            holders[company].append(fund)
    healthcare |= {c for c in holders if codes[c] in vouched}

    everything = [*records.trials, *records.drugs, *records.devices]
    for name, m in match_names(everything, companies, former).items():
        unsure = codes[m.company] in (None, *rules()["no_business_codes"])
        if unsure and not m.exact and m.company not in healthcare and not signals[m.company]:
            signals[m.company].append(Signal("possible match", name))
    many: set[Company] = set()
    counted = {
        "trial sponsor": (records.trials, "active or recent industry trials"),
        "FDA drug approval": (records.drugs, "drug applications"),
        "FDA device record": (records.devices, "device clearances and approvals"),
    }
    for kind, (names, unit) in counted.items():
        totals: dict[Company, int] = defaultdict(int)
        for name, company in matches(names).items():
            totals[company] += names[name]
        for company, total in totals.items():
            signals[company].append(Signal(kind, f"{total:,} {unit}"))
        enough = rules()["many_trials" if kind == "trial sponsor" else "many_fda_records"]
        many |= {company for company, total in totals.items() if total >= enough}
    for company, funds in holders.items():
        signals[company].append(Signal("fund holding", ", ".join(sorted(funds))))

    out = []
    for company in companies:
        sic = codes[company]
        mine = signals[company]
        if sic in core_codes or sic in check_codes:
            mine = [Signal("industry code", str(sic)), *mine]
        if company in named:
            mine = [*mine, Signal("name", company.name)]
        if sic in rules()["no_business_codes"]:
            sic = None
        status = _status(
            sic, {signal.kind for signal in mine}, len(holders[company]), company in many
        )
        out.append(Verdict(company, status, tuple(mine)))
    return out
