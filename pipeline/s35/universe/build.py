"""Build the list of healthcare companies from public records. Run: python -m s35.universe.build"""

import argparse
import sys
from collections.abc import Iterable, Mapping
from collections.abc import Set as AbstractSet
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

import polars as pl

from s35.calendar import NEW_YORK
from s35.http import SourceClient
from s35.settings import load_settings
from s35.sources.bulk import download
from s35.sources.fda import BULK as FDA_BULK
from s35.sources.fda import DATASETS, applicants
from s35.sources.finra import latest_short_interest
from s35.sources.funds import fund_holdings
from s35.sources.sec import BULK, NAMES, bulk_companies, name_index, sec_client, ticker_list
from s35.sources.subsidiaries import owners, read_lists
from s35.universe.evidence import Records, Signal, Verdict, judge, match_names, rules
from s35.universe.gather import Company, gather
from s35.universe.names import plain_name

EDGAR = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik:010d}"
TRIALS = "https://clinicaltrials.gov/search?spons="
# Forms only a company with public shares files, so a private namesake is never matched.
PUBLIC_FORMS = {
    "10-K", "10-Q", "8-K", "20-F", "40-F", "6-K", "F-6", "F-6EF", "F-6 POS", "10-KT", "15-12G",
    "15F-12B", "15F-12G", "10-K405", "10-KSB", "10-12G", "20-FR12B", "20-FR12G", "424B4",
}  # fmt: skip
COMPANIES = {
    "key": pl.String, "name": pl.String, "cik": pl.Int64, "primary": pl.String,
    "symbols": pl.List(pl.String), "exchange": pl.String, "sic": pl.String, "status": pl.String,
    "first_seen": pl.Date, "last_seen": pl.Date,
}  # fmt: skip
EVERYONE = {
    "name": pl.String, "cik": pl.Int64, "primary": pl.String, "symbols": pl.List(pl.String),
    "exchange": pl.String,
}  # fmt: skip
SIGNALS = {
    "key": pl.String, "kind": pl.String, "detail": pl.String, "source_url": pl.String,
    "seen_on": pl.Date,
}  # fmt: skip


def key_of(company: Company) -> str:
    """The company, not its symbol: a symbol can be handed to someone else later."""
    return f"cik:{company.cik}" if company.cik else f"name:{plain_name(company.name)}"


def _link(signal: Signal, company: Company, links: Mapping[str, str]) -> str | None:
    if signal.kind == "fund holding":
        return links.get(f"fund:{signal.detail.split(', ')[0]}")
    if signal.kind == "trial sponsor":
        return links[signal.kind] + quote(company.name)
    return links.get(signal.kind)


def tables(
    verdicts: Iterable[Verdict],
    sics: Mapping[int | None, str | None],
    links: Mapping[str, str],
    day: date,
) -> tuple[pl.DataFrame, pl.DataFrame]:
    companies: list[dict[str, Any]] = []
    signals: list[dict[str, Any]] = []
    for verdict in verdicts:
        if verdict.status == "no":
            continue
        company, key = verdict.company, key_of(verdict.company)
        own = EDGAR.format(cik=company.cik) if company.cik else links.get("name", "")
        companies.append(
            {
                "key": key,
                "name": company.name,
                "cik": company.cik,
                "primary": company.primary,
                "symbols": list(company.symbols),
                "exchange": company.exchange,
                "sic": sics.get(company.cik) if company.cik else None,
                "status": verdict.status,
                "first_seen": day,
                "last_seen": day,
            }
        )
        for signal in verdict.signals:
            signals.append(
                {
                    "key": key,
                    "kind": signal.kind,
                    "detail": signal.detail,
                    "source_url": _link(signal, company, links) or own,
                    "seen_on": day,
                }
            )
    return pl.DataFrame(companies, schema=COMPANIES), pl.DataFrame(signals, schema=SIGNALS)


def carry_dates(before: pl.DataFrame | None, today: pl.DataFrame) -> pl.DataFrame:
    """Keeps the day each company was first seen. One that disappears is kept, marked gone."""
    if before is None:
        return today
    old = before.select("key", was=pl.col("first_seen"))
    kept = today.join(old, on="key", how="left").with_columns(
        first_seen=pl.min_horizontal("first_seen", "was")
    )
    gone = before.join(today, on="key", how="anti").with_columns(status=pl.lit("gone"))
    return pl.concat([kept.drop("was"), gone.select(today.columns)]).sort("key")


def coverage(
    verdicts: list[Verdict],
    funds: Mapping[str, AbstractSet[str]],
    former: Mapping[int | None, list[str]],
) -> list[dict[str, Any]]:
    """For each fund, how many of its stocks we have, and the names of any we don't."""
    good = {v.company for v in verdicts if v.status in ("confirmed", "likely")}
    out = []
    for fund, names in sorted(funds.items()):
        matched = match_names(names, [v.company for v in verdicts], former)
        missing = sorted(
            name for name in names if name not in matched or matched[name].company not in good
        )
        found = len(names) - len(missing)
        out.append({"fund": fund, "held": len(names), "found": found, "missing": missing})
    return out


def trial_sponsors(root: Path) -> dict[str, int]:
    paths = sorted(root.glob("trials/date=*/part.parquet"))
    if not paths:
        raise FileNotFoundError(f"no trial snapshot under {root}")
    counts = pl.read_parquet(paths[-1])["sponsor"].drop_nulls().value_counts()
    return dict(counts.iter_rows())


def read_names(path: Path) -> dict[str, set[int]]:
    return name_index(path.read_text("latin-1"))


def build(cache: Path, trials: Path, out: Path, day: date) -> list[dict[str, Any]]:
    settings = load_settings()
    sec = sec_client(settings)
    week = timedelta(days=6)
    contact = settings.require("SEC_CONTACT_EMAIL").get_secret_value()
    identify = {"User-Agent": f"Sector 35 Terminal {contact}"}
    bulk = download("sec", BULK, cache / "submissions.zip", headers=identify, keep_for=week)
    names = download("sec", NAMES, cache / "cik-lookup.txt", headers=identify, keep_for=week)
    fda_files = {
        name: download("fda", FDA_BULK.format(path=path), cache / f"fda-{name}.zip", keep_for=week)
        for name, (path, _, _) in DATASETS.items()
    }
    listed = ticker_list(sec)
    # Each of these reads one large file and shares nothing, so they run side by side.
    with ProcessPoolExecutor(5) as pool:
        counting = {
            name: pool.submit(applicants, path, DATASETS[name][1])
            for name, path in fda_files.items()
        }
        filing = pool.submit(bulk_companies, bulk, {row.cik for row in listed})
        naming = pool.submit(read_names, names)
        _, otc, finra_url = latest_short_interest(SourceClient("finra", 1))
        holdings = fund_holdings(sec, rules()["reference_funds"])
        fda = {name: count.result() for name, count in counting.items()}
        filers, index = filing.result(), naming.result()

    # Read each filer's record, then look again at names the ticker list left out.
    former = dict(zip(filers["cik"], filers["former_names"].to_list(), strict=True))
    first = gather(listed, otc, former)
    asked = {plain_name(c.name) for c in first if c.cik is None}
    single = {k: next(iter(index[k])) for k in asked if len(index.get(k, ())) == 1}
    extra = bulk_companies(bulk, set(single.values()) - set(former))
    public = {
        row["cik"] for row in extra.iter_rows(named=True) if PUBLIC_FORMS & set(row["recent_forms"])
    }
    companies = gather(listed, otc, former, {k: {c} for k, c in single.items() if c in public})
    filers = pl.concat([filers, extra.filter(pl.col("cik").is_in(list(public)))])

    past: dict[int | None, list[str]] = dict(
        zip(filers["cik"], filers["former_names"].to_list(), strict=True)
    )
    sics: dict[int | None, str | None] = dict(zip(filers["cik"], filers["sic"], strict=True))
    funds = {held.fund: held.names for held in holdings}
    devices = dict(fda["510k"])
    for name, count in fda["pma"].items():
        devices[name] = devices.get(name, 0) + count
    owned = owners(read_lists(cache / "subsidiaries"))
    records = Records(trial_sponsors(trials), fda["drugs"], devices, funds, owned)
    verdicts = judge(companies, sics, past, records)
    links = {
        "trial sponsor": TRIALS,
        "FDA drug approval": DATASETS["drugs"][2],
        "FDA device record": DATASETS["510k"][2],
        "name": finra_url,
    } | {f"fund:{held.fund}": held.url for held in holdings}
    table, signals = tables(verdicts, sics, links, day)
    out.mkdir(parents=True, exist_ok=True)
    stored = out / "companies.parquet"
    table = carry_dates(pl.read_parquet(stored) if stored.exists() else None, table)
    table.write_parquet(stored)
    pl.DataFrame(
        [(c.name, c.cik, c.primary, list(c.symbols), c.exchange) for c in companies],
        schema=EVERYONE,
        orient="row",
    ).write_parquet(out / "everyone.parquet")
    filers.unique("cik").sort("cik").write_parquet(out / "filers.parquet")
    signals.write_parquet(out / "signals.parquet")
    print(f"{len(companies):,} companies with a US ticker")
    for status, count in sorted(table["status"].value_counts().iter_rows()):
        print(f"  {status}: {count:,}")
    return coverage(verdicts, funds, past)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path("data/cache"))
    parser.add_argument("--trials", type=Path, default=Path("private/sector35-data"))
    parser.add_argument("--out", type=Path, default=Path("data/universe"))
    args = parser.parse_args()
    today = datetime.now(NEW_YORK).date()
    for row in build(args.cache, args.trials, args.out, today):
        print(f"{row['fund']}: {row['found']} of {row['held']}. Missing: {row['missing']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
