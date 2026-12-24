import json
import zipfile
from datetime import UTC, date, datetime

from s35.figures import METRICS, company_figures, read_company
from s35.financials import parse_facts
from s35.sources.bulk import BulkZip

NOW = datetime(2026, 12, 24, tzinfo=UTC)


def fact(val, start, end, accn, form="10-Q", filed="2026-11-01"):
    row = {"val": val, "end": end, "accn": accn, "form": form, "filed": filed}
    return row | ({"start": start} if start else {})


QUARTERS = [
    ("2025-10-01", "2025-12-31"), ("2026-01-01", "2026-03-31"),
    ("2026-04-01", "2026-06-30"), ("2026-07-01", "2026-09-30"),
]  # fmt: skip


def facts(**tags):
    body = {tag: {"units": {"USD": rows}} for tag, rows in tags.items()}
    return parse_facts({"cik": 1, "facts": {"us-gaap": body}}, {}, NOW)


def sales(value=10):
    return [fact(value, start, end, f"q{n}") for n, (start, end) in enumerate(QUARTERS)]


def by_metric(rows):
    return {row["metric"]: row for row in rows}


def test_flows_are_a_trailing_year_and_balances_are_the_newest():
    got = by_metric(
        company_figures(
            facts(
                Revenues=sales(),
                CashAndCashEquivalentsAtCarryingValue=[
                    fact(3, None, "2026-06-30", "q2"), fact(4, None, "2026-09-30", "q3"),
                ],
            ), NOW,
        )
    )  # fmt: skip
    assert (got["revenue"]["value"], got["revenue"]["basis"]) == (40, "last four quarters")
    assert got["revenue"]["period"] == "2025-10-01/2026-09-30"
    assert (got["cash"]["value"], got["cash"]["period"]) == (4, "2026-09-30")
    assert got["cash"]["source_url"].startswith("https://www.sec.gov/Archives/edgar/data/1/")


def test_a_figure_the_company_stopped_reporting_is_missing_not_old():
    """UnitedHealth last used this equity tag in 2015. Showing it as today's would be wrong."""
    old = [fact(33, None, "2015-06-30", "old", filed="2015-08-01")]
    got = by_metric(company_figures(facts(Revenues=sales(), StockholdersEquity=old), NOW))
    assert got["equity"]["value"] is None
    assert got["equity"]["reason"] == "last reported for 2015-06-30"


def test_a_missing_figure_says_so():
    got = by_metric(company_figures(facts(Revenues=sales()), NOW))
    assert set(got) == set(METRICS)
    assert got["premiums"]["reason"] == "not in this company's SEC data"


def test_a_yearly_filer_gets_its_last_full_year():
    year = [fact(4581, "2025-04-01", "2026-03-31", "a", "20-F", "2026-06-25")]
    got = by_metric(company_figures(facts(Revenues=year), NOW))
    assert (got["revenue"]["value"], got["revenue"]["basis"]) == (4581, "last full year")


def test_a_year_that_ended_long_ago_is_shown_as_late():
    """Takeda's newest year in the SEC's data ended in March 2025."""
    year = [fact(4581, "2024-04-01", "2025-03-31", "a", "20-F", "2025-06-25")]
    got = by_metric(company_figures(facts(Revenues=year), NOW))
    assert got["revenue"]["value"] is None
    assert got["revenue"]["reason"] == "last reported for 2025-03-31"


def test_reads_one_company_out_of_the_bulk_files(tmp_path):
    raw = {"cik": 7, "facts": {"us-gaap": {"Revenues": {"units": {"USD": sales()}}}}}
    with zipfile.ZipFile(tmp_path / "facts.zip", "w") as z:
        z.writestr("CIK0000000007.json", json.dumps(raw))
    recent = {"accessionNumber": ["q3"], "acceptanceDateTime": ["2026-10-30T20:05:00.000Z"]}
    older = {"accessionNumber": ["q0"], "acceptanceDateTime": ["2026-02-01T12:00:00.000Z"]}
    files = [{"name": "CIK0000000007-submissions-001.json"}]
    with zipfile.ZipFile(tmp_path / "subs.zip", "w") as z:
        z.writestr(
            "CIK0000000007.json", json.dumps({"filings": {"recent": recent, "files": files}})
        )
        z.writestr(files[0]["name"], json.dumps(older))
    every = lambda name: True  # noqa: E731
    a, b = (BulkZip(tmp_path / name, every) for name in ("facts.zip", "subs.zip"))
    with a, b:
        table = read_company(7, a, b, NOW)
        assert read_company(8, a, b, NOW) is None
    known = {row["accession"]: row["known_at"] for row in table.to_dicts()}
    assert known["q3"] == datetime(2026, 10, 30, 20, 5, tzinfo=UTC)
    assert known["q0"].date() == date(2026, 2, 1)


def test_the_public_float_is_only_reported_once_a_year():
    """A December filer states its June 2025 float in February 2026, and not again until 2027."""
    row = fact(900, None, "2025-06-30", "a", "10-K", "2026-02-20")
    body = {"dei": {"EntityPublicFloat": {"units": {"USD": [row]}}}}
    got = by_metric(company_figures(parse_facts({"cik": 1, "facts": body}, {}, NOW), NOW))
    assert got["public_float"]["value"] == 900


def test_a_share_count_set_aside_is_not_shown():
    rows = [fact(36_000_000 + n, None, f"2026-0{n}-01", f"a{n}") for n in (3, 5, 8)]
    rows.append(fact(36_710, None, "2026-10-30", "z", filed="2026-11-10"))
    rows = [row | {"filed": row["end"]} for row in rows]
    dei = {"EntityCommonStockSharesOutstanding": {"units": {"shares": rows}}}
    got = by_metric(company_figures(parse_facts({"cik": 1, "facts": {"dei": dei}}, {}, NOW), NOW))
    assert (got["shares_outstanding"]["value"], got["shares_outstanding"]["period"]) == (
        36_000_008, "2026-08-01",
    )  # fmt: skip


FY = ("2025-01-01", "2025-12-31")
NINE = ("2025-01-01", "2025-09-30")
NINE_NOW = ("2026-01-01", "2026-09-30")
CONTRACT = "RevenueFromContractWithCustomerExcludingAssessedTax"


def year_so_far(full, before, now, before_later=None):
    """A 10-K, last year's nine months as filed then, and this year's with its comparison."""
    again = before if before_later is None else before_later
    return [
        fact(before, *NINE, "q3-25", filed="2025-11-01"),
        fact(full, *FY, "k25", "10-K", "2026-02-20"),
        fact(now, *NINE_NOW, "q3-26", filed="2026-11-01"),
        fact(again, *NINE, "q3-26", filed="2026-11-01"),
    ]


def test_a_trailing_year_is_the_full_year_plus_this_year_so_far_minus_the_same_time_last_year():
    """Alnylam doesn't tag its first quarter, so four single quarters never line up."""
    got = by_metric(company_figures(facts(Revenues=year_so_far(100, 70, 90)), NOW))["revenue"]
    assert (got["value"], got["period"]) == (120, "2025-10-01/2026-09-30")
    assert (got["basis"], got["worked_out"]) == ("last four quarters", True)
    assert got["known_at"].date() == date(2026, 11, 2)  # 10 p.m. in New York


def test_one_piece_tagged_as_the_total_doesnt_shrink_the_year():
    """Teva tags one $1,500 million line of its fourth quarter as total revenue."""
    piece = fact(1_500, "2025-10-01", "2025-12-31", "k25", "10-K", "2026-02-20")
    singles = [
        fact(4_200, *QUARTERS[1], "q1"), fact(4_100, *QUARTERS[2], "q2"),
        fact(4_220, "2026-07-01", "2026-09-30", "q3"),
    ]  # fmt: skip
    table = facts(Revenues=[piece], **{CONTRACT: year_so_far(17_258, 12_547, 12_520) + singles})
    assert by_metric(company_figures(table, NOW))["revenue"]["value"] == 17_231


def test_a_full_year_ending_today_beats_adding_quarters():
    """BD restated its year for a sold business. The four quarters still include it."""
    year = fact(35, "2025-10-01", "2026-09-30", "k", "10-K", "2026-11-20")
    got = by_metric(company_figures(facts(Revenues=[*sales(), year]), NOW))["revenue"]
    assert (got["value"], got["basis"]) == (35, "last full year")


def test_when_last_year_was_restated_the_last_full_year_is_shown_instead():
    """LifeMD sold a business. Its nine months were first 187 and later 147, against a full year of
    194, so the year between can't be worked out."""
    got = by_metric(company_figures(facts(Revenues=year_so_far(194, 187, 142, 147)), NOW))
    assert (got["revenue"]["value"], got["revenue"]["basis"]) == (194, "last full year")


def test_a_quarterly_filers_year_end_balance_is_old_by_autumn():
    """Baxter's September report leaves out its long-term debt line, which it gives in December."""
    table = facts(
        Revenues=sales(),
        LongTermDebtNoncurrent=[fact(9_473, None, "2025-12-31", "k25", "10-K", "2026-02-20")],
        StockholdersEquity=[fact(7, None, "2026-09-30", "q3")],
    )
    got = by_metric(company_figures(table, NOW))
    assert got["long_term_debt"]["reason"] == "last reported for 2025-12-31"
    assert got["equity"]["value"] == 7


def test_one_company_keeps_one_currency():
    """Burning Rock reports in yuan and adds a dollar column for the newest year only."""

    def year(value, n, filed="2026-04-20"):
        return fact(value, f"{n}-01-01", f"{n}-12-31", f"a{n}", "20-F", filed)

    raw = {
        "Revenues": {"units": {
            "CNY": [year(500, 2023), year(510, 2024), year(530, 2025)], "USD": [year(76, 2025)]}},
        "StockholdersEquity": {"units": {
            "CNY": [fact(700, None, "2025-12-31", "a2025", "20-F", "2026-04-20")]}},
    }  # fmt: skip
    table = parse_facts({"cik": 1, "facts": {"us-gaap": raw}}, {}, NOW)
    got = by_metric(company_figures(table, NOW))
    assert (got["revenue"]["value"], got["revenue"]["unit"]) == (530, "CNY")
    assert got["equity"]["unit"] == "CNY"


def cover(shares, public_float):
    front = {
        "EntityCommonStockSharesOutstanding": {
            "units": {"shares": [fact(shares, None, "2026-10-30", "q3")]}},
        "EntityPublicFloat": {
            "units": {"USD": [fact(public_float, None, "2025-06-30", "k", "10-K", "2026-02-20")]}},
    }  # fmt: skip
    return by_metric(
        company_figures(parse_facts({"cik": 1, "facts": {"dei": front}}, {}, NOW), NOW)
    )


def test_no_company_has_zero_shares():
    got = cover(0, 5e8)
    assert got["shares_outstanding"]["value"] is None


def test_a_float_worth_thousands_of_dollars_a_share_is_a_typing_mistake():
    """Novanta's filing says $3.5 trillion for 37.8 million shares."""
    got = cover(37_800_000, 3.5e12)
    assert got["public_float"]["value"] is None
    assert "can't be right" in got["public_float"]["reason"]
    assert cover(37_800_000, 3.5e9)["public_float"]["value"] == 3.5e9


def floats(shares, *values):
    """One public float a year, the newest last."""
    days = ("2022-06-30", "2023-06-30", "2024-06-28", "2025-06-30")
    dei = {
        "EntityCommonStockSharesOutstanding": {
            "units": {"shares": [fact(shares, None, "2026-10-30", "z")]}
        },
        "EntityPublicFloat": {
            "units": {"USD": [
                fact(value, None, day, f"f{n}", "10-K", f"{int(day[:4]) + 1}-02-20")
                for n, (day, value) in enumerate(zip(days, values, strict=True))
            ]}
        },
    }  # fmt: skip
    raw = {"cik": 1, "facts": {"dei": dei}}
    return by_metric(company_figures(parse_facts(raw, {}, NOW), NOW))["public_float"]


def test_a_float_typed_in_thousands_is_a_mistake():
    """PTC Therapeutics' 2025 report says outsiders hold $3,350,589 of it, not $3.35 billion."""
    got = floats(82_000_000, 2_129_532_394, 2_330_616_515, 1_733_690_074, 3_350_589)
    assert got["value"] is None
    assert "can't be right" in got["reason"]


def test_a_good_float_is_kept_when_the_older_ones_were_the_mistake():
    """Accuray's older reports say hundreds of billions. $87 million is 83 cents a share."""
    got = floats(105_000_000, 163_066_791_000, 194_140_524_000, 194_140_524_000, 86_940_088)
    assert got["value"] == 86_940_088


def test_a_real_penny_stock_keeps_its_float():
    got = floats(11_000_000_000, 2_000_000, 1_500_000, 1_200_000, 1_100_000)
    assert got["value"] == 1_100_000


def test_gross_profit_above_revenue_is_not_shown():
    """Healthcare Triangle filed $1,235 million of gross profit on $31 million of revenue."""
    got = by_metric(company_figures(facts(Revenues=sales(10), GrossProfit=sales(400)), NOW))
    assert got["revenue"]["value"] == 40
    assert "can't be right" in got["gross_profit"]["reason"]
