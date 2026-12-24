"""Sort every healthcare company into a subsector. Run: python -m s35.universe.sort"""

import argparse
import json
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from collections.abc import Set as AbstractSet
from pathlib import Path
from typing import Any

import polars as pl

from s35.http import SourceClient, SourceFailed
from s35.settings import load_settings
from s35.sources.fda import grouped
from s35.sources.sec import sec_client
from s35.sources.segments import exposure, read_folder
from s35.sources.subsidiaries import owners, read_lists
from s35.universe.evidence import match_names
from s35.universe.gather import Company
from s35.universe.names import plain_name
from s35.universe.place import Facts, Placement, is_cannabis, place, read_overrides
from s35.universe.reading import Reading, read_all, rules

FRAMES = "https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/USD/CY{year}.json"
OVERRIDES = Path(__file__).parents[3] / "config/overrides.json"
REVENUE_TAGS = (
    "Revenues",
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
)
COST_TAGS = ("CostOfGoodsAndServicesSold", "CostOfRevenue", "CostOfGoodsSold")
COMMITTEE = "advisory_committee_description"
PLACEMENTS = {
    "key": pl.String, "name": pl.String, "primary": pl.String, "found_by": pl.String,
    "address": pl.String, "confidence": pl.String, "reasons": pl.List(pl.String),
    "runner_up": pl.String, "theme": pl.String, "healthcare_share": pl.Float64,
    "revenue": pl.Float64, "revenue_year": pl.Int64,
    "healthcare_words": pl.Float64, "source_url": pl.String, "filed": pl.String,
}  # fmt: skip


def drug_filings(raw: Mapping[str, Mapping[str, int]]) -> dict[str, dict[str, int]]:
    return {
        name: {
            "brands": sum(1 for a in filings if not a.startswith("ANDA")),
            "generics": sum(1 for a in filings if a.startswith("ANDA")),
        }
        for name, filings in raw.items()
    }


def per_company(
    raw: Mapping[str, Mapping[str, int]],
    companies: list[Company],
    former: Mapping[int | None, list[str]],
    trusted: AbstractSet[Company],
    owned: Mapping[str, int] | None = None,
) -> dict[Company, Counter[str]]:
    """Adds up records filed under every spelling. A loose match needs a healthcare company."""
    out: dict[Company, Counter[str]] = defaultdict(Counter)
    for name, match in match_names(raw, companies, former, owned).items():
        if match.exact or match.company in trusted:
            out[match.company].update(raw[name])
    return dict(out)


def candidates(
    everyone: Iterable[Company],
    found: pl.DataFrame,
    density: Mapping[int, float],
    enough: float,
    growers: AbstractSet[int] = frozenset(),
) -> list[tuple[Company, str]]:
    """The companies already found, plus any whose own description reads like healthcare."""
    status = dict(zip(found["key"], found["status"], strict=True))
    out = []
    for company in everyone:
        known = status.get(key_of(company))
        if known in ("confirmed", "likely", "review"):
            out.append((company, known))
        elif (
            known in (None, "gone")  # One that left can come back
            and company.cik
            and (density.get(company.cik, 0) >= enough or company.cik in growers)
        ):
            out.append((company, "business text"))
    return out


def belongs(how: str, result: Placement) -> bool:
    """A company found only by its own words needs a subsector, or a stated reason for none."""
    explained = result.confidence in ("exposure only", "corrected")
    return how != "business text" or result.address is not None or explained


def key_of(company: Company) -> str:
    return f"cik:{company.cik}" if company.cik else f"name:{plain_name(company.name)}"


def annual_totals(
    client: SourceClient, tags: tuple[str, ...], year: int
) -> dict[int, tuple[float, int]]:
    """The newest calendar year each company has. Its largest tag is the total."""
    out: dict[int, tuple[float, int]] = {}
    for each in (year, year - 1):
        best: dict[int, float] = {}
        for tag in tags:
            try:
                body = client.get(FRAMES.format(tag=tag, year=each), expect="json").json()
            except SourceFailed:
                continue
            for row in body["data"]:
                best[row["cik"]] = max(row["val"], best.get(row["cik"], row["val"]))
        for cik, value in best.items():
            out.setdefault(cik, (value, each))
    return out


def fda_records(cache: Path) -> dict[str, dict[str, Counter[str]]]:
    """Device records by specialty and drug approvals by number. Reused until a file changes."""
    parts = {
        "510k": ("applicant", COMMITTEE),
        "pma": ("applicant", COMMITTEE),
        "drugs": ("sponsor_name", "application_number"),
    }
    out = {}
    for name, fields in parts.items():
        source = cache / f"fda-{name}.zip"
        saved = cache / f"fda-{name}-by-company.json"
        stamp = [source.stat().st_mtime_ns, source.stat().st_size, *fields]
        old = json.loads(saved.read_text("utf-8")) if saved.exists() else {}
        if old.get("stamp") != stamp:
            old = {"stamp": stamp, "records": grouped(source, *fields)}
            saved.write_text(json.dumps(old), "utf-8")
        out[name] = {company: Counter(kinds) for company, kinds in old["records"].items()}
    return out


def load_everyone(path: Path) -> list[Company]:
    return [
        Company(
            r["name"], r["cik"], r["primary"], tuple(r["symbols"]), r["exchange"], bool(r["adr"])
        )
        for r in pl.read_parquet(path).iter_rows(named=True)
    ]


def sort(universe: Path, cache: Path, trials: Path, client: SourceClient) -> pl.DataFrame:
    texts = read_all(cache / "business", cache / "business-read.json")
    fda = fda_records(cache)

    everyone = load_everyone(universe / "everyone.parquet")
    found = pl.read_parquet(universe / "companies.parquet")
    filers = pl.read_parquet(universe / "filers.parquet")
    former: dict[int | None, list[str]] = dict(
        zip(filers["cik"], filers["former_names"].to_list(), strict=True)
    )
    forms = dict(zip(filers["cik"], filers["annual_form"], strict=True))
    sics = dict(zip(filers["cik"], filers["sic"], strict=True))
    density = {cik: text.per_thousand for cik, (text, _, _) in texts.items() if text}
    growers = {
        cik
        for cik, (text, _, _) in texts.items()
        if text and is_cannabis(text, sics.get(cik), True)
    }
    chosen = candidates(everyone, found, density, rules()["landlord_per_thousand"], growers)
    trusted = {company for company, how in chosen if how in ("confirmed", "likely")}

    owned = owners(read_lists(cache / "subsidiaries"))
    splits: dict[int, dict[str, float]] = defaultdict(dict)
    segments = read_folder(cache / "notes")
    segments.write_parquet(universe / "segments.parquet")
    for cik, name, value in segments.select("cik", "segment", "value").iter_rows():
        splits[cik][name] = value

    devices = device_owners(owned, sics)

    def gather_records(
        raw: Mapping[str, Mapping[str, int]], links: Mapping[str, int]
    ) -> dict[Company, Counter[str]]:
        return per_company(raw, everyone, former, trusted, links)

    latest = max(trials.glob("trials/date=*/part.parquet"))
    sponsors = pl.read_parquet(latest)["sponsor"].drop_nulls().value_counts()
    ran = gather_records({name: {"n": count} for name, count in sponsors.iter_rows()}, owned)
    cleared, approved = gather_records(fda["510k"], devices), gather_records(fda["pma"], devices)
    drugs = gather_records(drug_filings(fda["drugs"]), owned)
    signals = pl.read_parquet(universe / "signals.parquet").filter(pl.col("kind") == "fund holding")
    held = {key: tuple(d.split(", ")) for key, d in signals.select("key", "detail").iter_rows()}
    year = latest_year(texts)
    revenue = annual_totals(client, REVENUE_TAGS, year)
    costs = annual_totals(client, COST_TAGS, year)

    fixes = read_overrides(OVERRIDES)
    rows: list[dict[str, Any]] = []
    for company, how in chosen:
        text, url, filed = texts.get(company.cik or 0, (None, None, None))
        money = revenue.get(company.cik) if company.cik else None
        drug = drugs.get(company, Counter())
        part = exposure(splits.get(company.cik or 0, {}))
        facts = Facts(
            text=text,
            sic=sics.get(company.cik),
            revenue=money[0] if money else None,
            cost_of_sales=costs.get(company.cik or 0, (None,))[0],
            generics=drug["generics"],
            brands=drug["brands"],
            trials=ran.get(company, Counter())["n"],
            committees=cleared.get(company, Counter()) + approved.get(company, Counter()),
            funds=held.get(key_of(company), ()),
            text_only=how == "business text",
            share=part.share,
            segment_group=part.group,
            foreign=(forms.get(company.cik) or "").startswith(("20-F", "40-F")),
        )
        result: Placement = place(facts, fixes.get(key_of(company)))
        if not belongs(how, result):
            continue
        rows.append(
            {
                "key": key_of(company),
                "name": company.name,
                "primary": company.primary,
                "found_by": how,
                "address": result.address,
                "confidence": result.confidence,
                "reasons": list(result.reasons),
                "runner_up": result.runner_up,
                "theme": result.theme,
                "healthcare_share": result.share,
                "revenue": facts.revenue,
                "revenue_year": money[1] if money else None,
                "healthcare_words": text.per_thousand if text else None,
                "source_url": url,
                "filed": filed,
            }
        )
    return pl.DataFrame(rows, schema=PLACEMENTS).sort("key")


def device_owners(
    owned: Mapping[str, int], sics: Mapping[int | None, str | None]
) -> dict[str, int]:
    """A dental unit doesn't make Merck a device company, nor a scanner an imaging chain.

    So a subsidiary's device records count only for parents that aren't drugmakers or clinics.
    """
    r = rules()
    skip = (*r["codes"]["drug"], *r["service_codes"])
    return {
        name: cik for name, cik in owned.items() if not (sics.get(cik) or skip[0]).startswith(skip)
    }


def latest_year(texts: Mapping[int, Reading]) -> int:
    """The last full calendar year most annual reports cover."""
    return max(int(filed[:4]) for _, _, filed in texts.values()) - 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--universe", type=Path, default=Path("data/universe"))
    parser.add_argument("--cache", type=Path, default=Path("data/cache"))
    parser.add_argument("--trials", type=Path, default=Path("private/sector35-data"))
    args = parser.parse_args()
    table = sort(args.universe, args.cache, args.trials, sec_client(load_settings()))
    table.write_parquet(args.universe / "placements.parquet")
    print(dict(table["confidence"].value_counts().iter_rows()))
    names = rules()["names"]
    counts = dict(table["address"].drop_nulls().value_counts().iter_rows())
    for address, name in names.items():
        print(f"{address} {name}: {counts.get(address, 0)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
