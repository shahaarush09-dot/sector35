from datetime import date

import polars as pl

from s35.universe.build import COMPANIES, carry_dates, expected, save, tables
from s35.universe.evidence import Records, judge
from s35.universe.gather import Company

ACME = Company("Acme Bio Inc", 1, "ACME", ("ACME",), "Nasdaq")
DAY = date(2026, 12, 23)


def built():
    funds = {"FUNDA": {"Acme Bio Inc", "Gone Health Inc"}}
    verdicts = judge([ACME], {1: "2834"}, {}, Records(trials={"Acme Bio": 2}, funds=funds))
    links = {"trial sponsor": "https://t.test?q=", "fund:FUNDA": "https://f.test"}
    return verdicts, funds, tables(verdicts, {1: "2834"}, links, DAY)


def test_every_signal_keeps_its_link():
    _, _, (companies, signals) = built()
    assert companies["status"].to_list() == ["confirmed"]
    assert signals["source_url"].null_count() == 0
    by_kind = dict(zip(signals["kind"], signals["source_url"], strict=True))
    assert by_kind["trial sponsor"] == "https://t.test?q=Acme%20Bio%20Inc"
    assert by_kind["fund holding"] == "https://f.test"
    assert by_kind["industry code"].endswith("CIK=0000000001")


def test_companies_that_are_not_healthcare_are_not_published():
    other = Company("Plain Steel Inc", 2, "STL", ("STL",), "NYSE")
    companies, _ = tables(judge([other], {2: "3312"}, {}, Records()), {2: "3312"}, {}, DAY)
    assert companies.is_empty()


def test_first_seen_is_kept_and_a_reused_symbol_is_a_new_company():
    _, _, (today, _) = built()
    before = today.with_columns(first_seen=pl.lit(date(2026, 1, 5)))
    assert carry_dates(before, today)["first_seen"].to_list() == [date(2026, 1, 5)]
    reused = before.with_columns(key=pl.lit("cik:999"))
    both = carry_dates(reused, today).sort("key")
    assert both.filter(pl.col("key") == "cik:1")["first_seen"].to_list() == [DAY]
    gone = both.filter(pl.col("key") == "cik:999")
    assert gone["last_seen"].to_list() == [DAY]
    assert gone["status"].to_list() == ["gone"]


def frame(count, status="confirmed"):
    row = {"cik": 1, "primary": "A", "symbols": ["A"], "exchange": "NYSE", "sic": None}
    day = {"first_seen": DAY, "last_seen": DAY}
    rows = [{"key": f"cik:{n}", "name": f"C{n}", "status": status, **row, **day}
            for n in range(count)]  # fmt: skip
    return pl.DataFrame(rows, schema=COMPANIES)


def test_held_update_keeps_last_good_universe(tmp_path):
    assert save(tmp_path, {"companies": frame(100)}, accept=False) is None
    held = save(tmp_path, {"companies": frame(110)}, accept=False)
    assert held.startswith("the company count moved 10.0%")
    assert pl.read_parquet(tmp_path / "companies.parquet").height == 100
    assert pl.read_parquet(tmp_path / "held" / "companies.parquet").height == 110
    assert save(tmp_path, {"companies": frame(110)}, accept=True) is None
    assert pl.read_parquet(tmp_path / "companies.parquet").height == 110


def test_companies_that_only_might_be_healthcare_do_not_hold_the_update(tmp_path):
    save(tmp_path, {"companies": frame(100)}, accept=False)
    more = pl.concat([frame(100), frame(50, "review")])
    assert save(tmp_path, {"companies": more}, accept=False) is None


def test_every_expected_name_is_listed_with_the_company_it_matched():
    company = Company("Acme Inc", 7, "ACME", ("ACME",), "NYSE")
    names = {"fund XBI": ("https://x", {"Acme Inc", "Lost Co"})}
    rows = expected(names, [company], {}, {}).sort("name").to_dicts()
    assert [(r["name"], r["found_in"], r["key"]) for r in rows] == [
        ("Acme Inc", "fund XBI", "cik:7"),
        ("Lost Co", "fund XBI", None),
    ]
