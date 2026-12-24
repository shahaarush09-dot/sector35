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
from s35.sources.sec import (
    BULK,
    NAMES,
    bulk_companies,
    main_records,
    name_index,
    sec_client,
    ticker_list,
)
from s35.sources.subsidiaries import owners, read_lists
from s35.universe.evidence import Records, Signal, Verdict, judge, match_names, rules
from s35.universe.gaps import CLOSED, MOST_MOVED, count_moved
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
    "exchange": pl.String, "adr": pl.Boolean, "finra_tickers": pl.List(pl.String),
    "finra_exchange": pl.Boolean,
}  # fmt: skip
SIGNALS = {
    "key": pl.String, "kind": pl.String, "detail": pl.String, "source_url": pl.String,
    "seen_on": pl.Date,
}  # fmt: skip


# Companies with real evidence. "published" ones came back from the live site after a lost cache.
COUNTED = ("confirmed", "likely", "published")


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


def carry_dates(
    before: pl.DataFrame | None, today: pl.DataFrame, trading: AbstractSet[str]
) -> pl.DataFrame:
    """Keeps the day each company was first seen. One whose ticker is gone from every list is kept,
    marked gone. A company that still trades hasn't left, whatever became of our evidence for it."""
    if before is None:
        return today
    old = before.select("key", was=pl.col("first_seen"))
    # A company listed by name alone gets a new key once it files with the SEC.
    unfiled = before.filter(pl.col("key").str.starts_with("name:"), pl.col("status") != "gone")
    renamed = unfiled.select("primary", named=pl.col("first_seen")).unique("primary")
    kept = (
        today.join(old, on="key", how="left")
        .join(renamed, on="primary", how="left")
        .with_columns(first_seen=pl.min_horizontal("first_seen", "was", "named"))
        .drop("named")
    )
    gone = before.filter(
        pl.col("status").is_in([*COUNTED, "gone"]), ~pl.col("primary").is_in(list(trading))
    )
    gone = gone.join(today, on="key", how="anti").with_columns(status=pl.lit("gone"))
    return pl.concat([kept.drop("was"), gone.select(today.columns)]).sort("key")


def expected(
    names: Mapping[str, tuple[str, AbstractSet[str]]],
    companies: list[Company],
    former: Mapping[int | None, list[str]],
    owned: Mapping[str, int],
) -> pl.DataFrame:
    """Every name that should be on the list, and the company it matched. s35.universe.gaps
    explains the rest."""
    rows = []
    for found_in, (url, wanted) in names.items():
        matched = match_names(wanted, companies, former, owned)
        for name in sorted(wanted):
            match = matched.get(name)
            rows.append((name, found_in, url, key_of(match.company) if match else None))
    schema = {column: pl.String for column in ("name", "found_in", "source_url", "key")}
    return pl.DataFrame(rows, schema=schema, orient="row")


# The site leaves out the companies whose filings turned out not to be healthcare.
FROM_SITE = 0.25


def save(out: Path, frames: Mapping[str, pl.DataFrame], accept: bool) -> str | None:
    """Replaces the saved list, unless its size jumped. Then the new one waits in `held`."""
    stored = out / "companies.parquet"

    def count(table: pl.DataFrame) -> int:
        return table["status"].is_in(list(COUNTED)).sum()

    last = pl.read_parquet(stored) if stored.exists() else pl.DataFrame(schema=COMPANIES)
    limit = FROM_SITE if (last["status"] == "published").any() else MOST_MOVED
    held = None if accept else count_moved(count(last), count(frames["companies"]), limit)
    folder = out / "held" if held else out
    folder.mkdir(parents=True, exist_ok=True)
    for name, frame in frames.items():
        frame.write_parquet(folder / f"{name}.parquet")
    return held


def _latest_trials(root: Path) -> pl.DataFrame:
    paths = sorted(root.glob("trials/date=*/part.parquet"))
    if not paths:
        raise FileNotFoundError(f"no trial snapshot under {root}")
    return pl.read_parquet(paths[-1])


def trial_sponsors(root: Path) -> dict[str, int]:
    return dict(_latest_trials(root)["sponsor"].drop_nulls().value_counts().iter_rows())


def active_sponsors(root: Path) -> set[str]:
    """Sponsors of Phase 2 and 3 trials that haven't finished or stopped."""
    running = _latest_trials(root).filter(~pl.col("status").is_in(CLOSED))
    return set(running["sponsor"].drop_nulls())


def read_names(path: Path) -> dict[str, set[int]]:
    return name_index(path.read_text("latin-1"))


def build(cache: Path, trials: Path, out: Path, day: date, accept: bool = False) -> str | None:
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
    archive = main_records(bulk)
    # Each of these reads one large file and shares nothing, so they run side by side.
    with ProcessPoolExecutor(6) as pool:
        counting = {
            name: pool.submit(applicants, path, DATASETS[name][1])
            for name, path in fda_files.items()
        }
        ciks = sorted({row.cik for row in listed})
        records = archive.only({f"CIK{cik:010d}.json" for cik in ciks})
        filing = [pool.submit(bulk_companies, records, ciks[n::6]) for n in range(6)]
        naming = pool.submit(read_names, names)
        _, otc, finra_url = latest_short_interest(SourceClient("finra", 1))
        holdings = fund_holdings(sec, rules()["reference_funds"])
        fda = {name: count.result() for name, count in counting.items()}
        filers, index = pl.concat([f.result() for f in filing]), naming.result()

    # Read each filer's record, then look again at names the ticker list left out.
    former = dict(zip(filers["cik"], filers["former_names"].to_list(), strict=True))
    first = gather(listed, otc, former)
    asked = {plain_name(c.name) for c in first if c.cik is None}
    single = {k: next(iter(index[k])) for k in asked if len(index.get(k, ())) == 1}
    extra = bulk_companies(archive, set(single.values()) - set(former))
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
    stored = out / "companies.parquet"
    trading = {symbol for c in companies for symbol in c.symbols}
    table = carry_dates(pl.read_parquet(stored) if stored.exists() else None, table, trading)
    everyone = [
        (c.name, c.cik, c.primary, list(c.symbols), c.exchange, c.adr, list(c.finra_tickers),
         c.finra_exchange)
        for c in companies
    ]  # fmt: skip
    sponsors = active_sponsors(trials)
    wanted = {f"fund {held.fund}": (held.url, held.names) for held in holdings}
    wanted["trial sponsor"] = (TRIALS, sponsors)
    frames = {
        "companies": table,
        "everyone": pl.DataFrame(everyone, schema=EVERYONE, orient="row"),
        "filers": filers.unique("cik").sort("cik"),
        "signals": signals,
        "expected": expected(wanted, companies, past, owned),
    }
    print(f"{len(companies):,} companies with a US ticker")
    for status, count in sorted(table["status"].value_counts().iter_rows()):
        print(f"  {status}: {count:,}")
    return save(out, frames, accept)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path("data/cache"))
    parser.add_argument("--trials", type=Path, default=Path("private/sector35-data"))
    parser.add_argument("--out", type=Path, default=Path("data/universe"))
    parser.add_argument("--accept", action="store_true", help="keep a list that was held")
    args = parser.parse_args()
    today = datetime.now(NEW_YORK).date()
    held = build(args.cache, args.trials, args.out, today, args.accept)
    if held:
        print(f"Held, and the last good list kept: {held}. Use --accept after checking it.")
    return 1 if held else 0


if __name__ == "__main__":
    sys.exit(main())
