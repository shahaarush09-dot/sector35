"""Puts a company in one of the 37 subsectors, with the reasons."""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal

from s35.universe.evidence import rules as evidence_rules
from s35.universe.reading import Text, patterns, rules

PRIOR = 4.0  # A broad code, such as "drugs", is worth about one strong phrase in the opening
NARROW = 8.0  # A code that names one kind of business is worth two
RECORD = 6.0
FEW_DEVICES = 3
Confidence = Literal["high", "review", "not healthcare", "exposure only", "corrected"]


@dataclass(frozen=True)
class Facts:
    text: Text | None
    sic: str | None = None
    revenue: float | None = None
    cost_of_sales: float | None = None
    foreign: bool = False  # Files a 20-F or 40-F, often with no totals in the SEC's data
    generics: int = 0  # Generic drug applications (ANDA)
    brands: int = 0  # New drug and biologic applications (NDA, BLA)
    trials: int = 0
    committees: Mapping[str, int] = field(default_factory=dict)
    funds: tuple[str, ...] = ()
    text_only: bool = False  # Nothing but its own description says it belongs
    share: float | None = None  # Healthcare share of revenue, when segments show it
    segment_group: str | None = None  # The subsector with most of its segment revenue


@dataclass(frozen=True)
class Placement:
    address: str | None
    confidence: Confidence
    reasons: tuple[str, ...]
    runner_up: str | None = None
    theme: str | None = None  # A group that cuts across subsectors, such as psychedelics
    share: float | None = None  # Missing until a filing splits revenue by business


@dataclass(frozen=True)
class Override:
    address: str | None  # None takes the company out
    reason: str
    date: str
    by: str


def read_overrides(path: Path) -> dict[str, Override]:
    saved = json.loads(path.read_text("utf-8"))
    return {key: Override(**fix) for key, fix in saved.items() if not key.startswith("_")}


def _drug(f: Facts) -> tuple[str, list[str]]:
    """Order matters: size, then method, then what brings in the money."""
    r = rules()
    revenue = f.revenue or 0
    enough = r["opening_mentions"]
    first = f.text.first if f.text else dict.fromkeys(r["drug_signs"], 0)
    signs = f.text.scores if f.text else dict.fromkeys(r["drug_signs"], 0.0)
    if f.text is None:
        commercial = f.brands + f.generics > 0
    elif f.revenue is None:
        commercial = (
            f.foreign and f.brands > 0 and f.text.product >= r["commercial_mentions_with_approval"]
        )
    else:
        # Partnership money can pass $25 million, so ask for proof of sales.
        # Costs exactly equal to revenue are the same number tagged twice.
        sells = (f.cost_of_sales or 0) >= r["cost_of_sales"] and f.cost_of_sales != revenue
        own = sells or f.brands + f.generics > 0 or f.text.product >= r["commercial_mentions"]
        enough_money = revenue >= r["commercial_revenue"]
        commercial = enough_money and own and f.text.product >= f.text.partner
    money = [f"${revenue / 1e6:,.0f} million revenue"] if f.revenue is not None else []

    broad = f.brands >= r["large_pharma_brands"]
    if revenue >= r["very_large_pharma_revenue"] or (
        broad
        and (
            revenue >= r["large_pharma_revenue"]
            or (f.revenue is None and f.trials >= r["large_pharma_trials"])
            or (f.text is None and f.brands >= max(r["large_pharma_brands_alone"], f.generics))
        )
    ):
        return "A1", [f"{f.brands} brand-drug approvals", *money]
    copies = f.generics >= r["many_generic_filings"] and f.generics > f.brands
    if copies and (f.text is None or signs["A3"] > 0):
        return "A3", [f"{f.generics} generic-drug approvals"]
    if first["A7"] >= max(enough, first["A6"]):
        return "A7", ["the discovery platform is the main pitch"]
    # A drug seller that also has one gene therapy isn't a gene therapy company.
    rest = max(signs["A2"], signs["A4"], signs["A5"], 5)
    leads = not commercial and signs["A6"] >= r["method_lead"] * rest
    if first["A6"] >= r["method_mentions"] or leads:
        return "A6", ["gene, cell or RNA methods lead the description"]
    if first["A3"] >= enough and first["A3"] > first["A2"] + first["A4"] + first["A5"]:
        return "A3", ["generic drugs lead the description", *money]
    if commercial:
        sold = [*money, "sells its own products" if f.text else "it holds its own drug approvals"]
        return ("A2" if signs["A2"] > signs["A4"] else "A4"), sold
    return "A5", ["no large product sales"]


def _leads(address: str, f: Facts, by: float) -> bool:
    """Whether the filing itself puts this device or lab group clearly first."""
    signs = f.text.scores if f.text else {}
    others = [score for name, score in signs.items() if name[0] in "BC" and name != address]
    return signs.get(address, 0) >= by * max(others, default=0) > 0 or not any(others)


def _support(address: str, f: Facts) -> tuple[list[str], list[str], bool]:
    """Evidence from outside the filing: for, against, and whether any of it names the group."""
    r = rules()
    good, bad = [], []
    pillar = address[0]
    devices = sum(f.committees.values())
    if devices >= FEW_DEVICES:
        lead, count = max(f.committees.items(), key=lambda item: (item[1], item[0]))
        points = r["committees"].get(lead)
        note = f"{count} of {devices} FDA device records are {lead}"
        if address == "C7" == points:  # Too broad a match to count when the filing is unsure
            if _leads("C7", f, r["clear_lead"]):
                good.append(note)
        elif points == address or (address == "C3" and points == "C7"):
            good.append(note)
        elif points and pillar in "BC" and points != "C7":
            bad.append(note)
    if pillar == "A" and address != "A8":
        if f.brands + f.generics:
            good.append(f"{f.brands + f.generics} FDA drug approvals")
        if f.trials:
            good.append(f"{f.trials} drug trials")
    if address == "B2" and f.trials:
        good.append(f"{f.trials} trials")
    names_group = bool(good)
    for fund in f.funds:
        pillars = r["fund_pillars"].get(fund)
        if pillars and pillar in pillars:
            good.append(f"held by {fund}")
        elif pillars and pillar not in pillars:
            bad.append(f"held by {fund}")
    return good, bad, names_group


def is_cannabis(text: Text, sic: str | None, text_only: bool) -> bool:
    """Grows or sells cannabis. A drug company that tests cannabinoids isn't one."""
    leaf = rules()["cannabis"]
    if text.cannabis < leaf["per_thousand"] or text.scores["drug"] >= leaf["drug_score_below"]:
        return False
    supplier = (sic or "")[:2] in leaf["supplier_codes"]
    return not text_only or (text.growing >= leaf["grower_mentions"] and not supplier)


def place(f: Facts, override: Override | None = None) -> Placement:
    r = rules()
    if override:
        note = f"corrected by {override.by} on {override.date}: {override.reason}"
        return Placement(override.address, "corrected", (note,), share=f.share)
    # A lab calls its segments "Testing" and "Product", so names say little about a clear
    # healthcare company. They matter for one whose filing is mostly about something else.
    thin = f.text is None or f.text.per_thousand < r["healthcare_per_thousand"]
    broad = thin and f.sic not in evidence_rules()["core_codes"]
    if not broad:
        f = replace(f, share=None)
    if f.share is not None and f.share < 0.2:
        note = f"{f.share:.0%} of revenue is healthcare"
        return Placement(None, "exposure only", (note,), share=f.share)
    if f.text and is_cannabis(f.text, f.sic, f.text_only):
        leaf = r["cannabis"]
        note = f"grows or sells cannabis: {f.text.cannabis} cannabis words per thousand"
        return Placement(leaf["address"], "review", (note,), share=f.share)
    backed = f.funds or f.brands + f.generics + f.trials or sum(f.committees.values())
    backed = backed or f.sic in evidence_rules()["core_codes"]
    strong = r["strong_match"]
    vague = f.text and max(f.text.scores[name] for name in r["phrases"]) < strong
    if f.text and f.text_only and vague and f.text.per_thousand < r["mostly_healthcare"]:
        return Placement(None, "not healthcare", ("healthcare isn't the main business",))
    landlord = f.text and f.sic == r["landlord_code"] and f.text.scores["G3"] >= strong
    floor = r["healthcare_per_thousand"]
    if backed or landlord:
        floor = r["backed_per_thousand" if backed else "landlord_per_thousand"]
    if f.text and f.text.per_thousand < floor:
        note = f"{f.text.per_thousand} healthcare words per thousand"
        return Placement(None, "not healthcare", (note,))

    signs = f.text.scores if f.text else dict.fromkeys(patterns(), 0.0)
    scores = {name: signs[name] for name in r["phrases"]}
    records = f.brands + f.generics + f.trials
    if not f.text and records + sum(f.committees.values()) < r["records_alone"]:
        return Placement(None, "review", ("no filing to read, and too few records to tell",))
    if not f.text:
        scores["drug"] += RECORD * bool(records)
    for name, codes in r["codes"].items():
        if f.sic in codes and (f.text is None or name in ("drug", "device") or scores[name] > 0):
            scores[name] += PRIOR if name in ("drug", "device") else NARROW
    devices = sum(f.committees.values())
    for committee, count in f.committees.items():
        address = r["committees"].get(committee)
        if address and devices >= FEW_DEVICES:
            scores[address] += RECORD * count / devices
    if not any(scores.values()):
        return Placement(None, "review", ("nothing says what it does",))

    device = scores.pop("device")
    # Clinics, insurers and software firms name devices and record systems they only use.
    code = f.sic or ""
    ruled_out = ""
    if code[:2] in r["service_codes"] and devices < FEW_DEVICES:
        ruled_out += "C"
    if code[:2] == "80":
        ruled_out += "F"
        if (f.revenue or 0) >= r["commercial_revenue"]:
            ruled_out += "d"  # Drug: a lab or clinic with real revenue isn't a drug developer
    if any(score for name, score in scores.items() if name[0] not in ruled_out):
        scores = {name: score for name, score in scores.items() if name[0] not in ruled_out}
    giant = (f.revenue or 0) >= r["very_large_pharma_revenue"]
    if giant and f.sic in r["codes"]["drug"] and devices < FEW_DEVICES:
        scores = {"drug": max(scores["drug"], 1.0)}
    ranked = sorted(scores, key=lambda name: (-scores[name], name))
    best = ranked[0]
    # A device company whose own specialty is unclear belongs with other devices.
    if device > scores[best] and best[0] not in "BC" and "C7" in scores:
        best = max((a for a in scores if a[0] == "C"), key=lambda a: (scores[a], a == "C7"))
    # A drug maker's filing also names the devices its patients use.
    if best[0] == "C" and f.sic in r["codes"]["drug"] and not devices and signs["drug"] > 0:
        best = "drug"
    reasons = []
    group = f.segment_group
    if group and group != best:
        # Between two kinds of device its revenue decides. Otherwise the industry code must agree.
        if group[0] == best[0] == "C" or f.sic in r["codes"].get(group, ()):
            best = group
            kind = "drugs" if group == "drug" else r["names"][group].lower()
            reasons.append(f"most of its revenue comes from {kind}")
    if best == "drug":
        address, why = _drug(f)
        reasons += why
        words = f.text.top.get(address) or f.text.top["drug"] if f.text else ()
    else:
        address = best
        words = f.text.top[address] if f.text else ()
    second = next((name for name in ranked if name != best), None)
    lead = scores[best] / max(scores[second], 1) if second else 9
    if words:
        reasons.append("the filing says: " + ", ".join(words))
    if f.sic and any(f.sic in codes for codes in r["codes"].values()):
        reasons.append(f"industry code {f.sic}")
    good, bad, names_group = _support(address, f)
    if f.text and address in ("A2", "A4"):
        low, high = sorted((f.text.scores["A2"], f.text.scores["A4"]))
        if high < r["fund_lead"] * low:
            bad.append("specialty and biotech are too close to call")
    if f.text and address == "A4" and f.text.scores["A6"] > f.text.scores["A4"]:
        bad.append("its main method is gene, cell or RNA")
    if address == "A5" and f.foreign and f.revenue is None and f.brands:
        bad.append("it has an approved drug, and its sales aren't in the SEC's data")
    if f.text and address == "A5" and (f.revenue or 0) >= r["commercial_revenue"]:
        if f.text.partner <= f.text.product:
            bad.append("the filing doesn't make clear where its revenue comes from")
    if f.text and f.text.per_thousand < r["healthcare_per_thousand"] and address != "G3":
        bad.append("healthcare looks like a small part of the business")
    reasons += good + [f"but {note}" for note in bad]
    reasons = reasons or ["the closest match, with little to go on"]
    enough = r["clear_lead"] if names_group else r["fund_lead"]
    sure = bool(f.text) and bool(good) and not bad and lead >= enough
    themes = f.text.themes if f.text else ()
    theme = next((name for name in themes if r["themes"][name]["pillar"] == address[0]), None)
    return Placement(
        address, "high" if sure else "review", tuple(reasons), second, theme, share=f.share
    )
