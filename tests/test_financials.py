from datetime import UTC, date, datetime

import httpx
import polars as pl
import pytest

from s35.financials import (
    acceptance_times,
    as_of,
    parse_facts,
    quarters,
    trailing_year,
    years,
)
from s35.http import SourceClient

FETCHED = datetime(2026, 12, 23, tzinfo=UTC)
D = date.fromisoformat


def fact(val, start, end, accn="a1", form="10-Q", filed=None):
    row = {"val": val, "end": end, "accn": accn, "form": form, "filed": filed or end}
    return row | ({"start": start} if start else {})


def company(tags, taxonomy="us-gaap", unit="USD"):
    facts = {tag: {"units": {unit: rows}} for tag, rows in tags.items()}
    return {"cik": 1, "entityName": "TEST", "facts": {taxonomy: facts}}


def parse(raw, accepted=None):
    return parse_facts(raw, accepted or {}, FETCHED)


CFO = "NetCashProvidedByUsedInOperatingActivities"
YEAR_OF_CASH_FLOW = [
    fact(-22, "2025-01-01", "2025-03-31", "q1", filed="2025-05-01"),
    fact(-50, "2025-01-01", "2025-06-30", "q2", filed="2025-08-01"),
    fact(-81, "2025-01-01", "2025-09-30", "q3", filed="2025-11-01"),
    fact(-120, "2025-01-01", "2025-12-31", "fy", "10-K", filed="2026-02-20"),
]


def by_end(frame):
    return {row["end"]: row for row in frame.iter_rows(named=True)}


def test_second_quarter_cash_flow_is_six_months_minus_the_first_quarter():
    q = by_end(quarters(parse(company({CFO: YEAR_OF_CASH_FLOW})), "operating_cash_flow"))
    assert q[D("2025-03-31")]["value"] == -22
    assert q[D("2025-06-30")]["value"] == -28
    assert q[D("2025-06-30")]["derived"]
    assert not q[D("2025-03-31")]["derived"]


def test_fourth_quarter_is_the_year_minus_nine_months():
    q = by_end(quarters(parse(company({CFO: YEAR_OF_CASH_FLOW})), "operating_cash_flow"))
    assert q[D("2025-12-31")]["value"] == -39
    assert q[D("2025-12-31")]["start"] == D("2025-10-01")


def test_a_worked_out_quarter_is_known_only_when_its_last_input_is():
    q = by_end(quarters(parse(company({CFO: YEAR_OF_CASH_FLOW})), "operating_cash_flow"))
    assert q[D("2025-12-31")]["known_at"].date() >= D("2026-02-20")


def test_a_missing_quarter_is_not_papered_over():
    # Six months and the full year, but no nine months: the last two quarters can't be split.
    rows = [YEAR_OF_CASH_FLOW[0], YEAR_OF_CASH_FLOW[1], YEAR_OF_CASH_FLOW[3]]
    q = quarters(parse(company({CFO: rows})), "operating_cash_flow")
    assert q["end"].to_list() == [D("2025-03-31"), D("2025-06-30")]


def test_a_reported_quarter_beats_a_worked_out_one():
    rows = [
        fact(100, "2025-01-01", "2025-03-31"),
        fact(210, "2025-01-01", "2025-06-30"),
        fact(111, "2025-04-01", "2025-06-30"),
    ]
    q = by_end(quarters(parse(company({"Revenues": rows})), "revenue"))
    assert q[D("2025-06-30")]["value"] == 111
    assert not q[D("2025-06-30")]["derived"]


def test_restatement_keeps_both_versions():
    rows = [
        fact(100, "2025-01-01", "2025-12-31", "first", "10-K", "2026-02-20"),
        fact(90, "2025-01-01", "2025-12-31", "fixed", "10-K/A", "2026-06-01"),
    ]
    facts = parse(company({"Revenues": rows}))
    assert facts["value"].to_list() == [100, 90]
    assert as_of(facts, datetime(2026, 3, 1, tzinfo=UTC))["value"].to_list() == [100]
    assert as_of(facts, datetime(2026, 7, 1, tzinfo=UTC))["value"].to_list() == [90]


def test_a_number_repeated_in_next_years_report_keeps_its_first_date():
    rows = [
        fact(100, "2025-01-01", "2025-12-31", "first", "10-K", "2026-02-20"),
        fact(100, "2025-01-01", "2025-12-31", "again", "10-K", "2027-02-20"),
    ]
    facts = parse(company({"Revenues": rows}))
    assert facts["accession"].to_list() == ["first"]


def test_as_of_date_returns_only_what_was_public():
    facts = parse(company({CFO: YEAR_OF_CASH_FLOW}))
    seen = as_of(facts, datetime(2025, 9, 1, tzinfo=UTC))
    assert seen["end"].max() == D("2025-06-30")


def test_known_at_is_the_acceptance_time_when_we_have_it():
    accepted = {"q1": datetime(2025, 4, 30, 21, 55, tzinfo=UTC)}
    facts = parse(company({CFO: YEAR_OF_CASH_FLOW[:1]}), accepted)
    assert facts["known_at"].to_list() == [accepted["q1"]]
    assert facts["known_at_exact"].to_list() == [True]


def test_without_an_acceptance_time_known_at_is_late_never_early():
    # EDGAR takes filings until 10 p.m. New York time, so that is the latest it can have been.
    facts = parse(company({CFO: YEAR_OF_CASH_FLOW[:1]}))
    assert facts["known_at"].to_list() == [datetime(2025, 5, 2, 2, 0, tzinfo=UTC)]
    assert facts["known_at_exact"].to_list() == [False]


def test_tag_change_mid_history_keeps_one_series_and_records_the_tag():
    old = "ResearchAndDevelopmentExpense"
    new = "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"
    raw = company(
        {
            old: [fact(10, "2023-01-01", "2023-03-31")],
            new: [fact(12, "2023-04-01", "2023-06-30")],
        }
    )
    q = quarters(parse(raw), "research_and_development")
    assert q["value"].to_list() == [10, 12]
    assert q["tag"].to_list() == [old, new]


def test_total_revenue_beats_the_customer_contract_part():
    # CVS reports both. Contract revenue leaves out insurance premiums.
    raw = company(
        {
            "RevenueFromContractWithCustomerExcludingAssessedTax": [
                fact(70, "2025-01-01", "2025-03-31")
            ],
            "Revenues": [fact(100, "2025-01-01", "2025-03-31")],
        }
    )
    assert quarters(parse(raw), "revenue")["value"].to_list() == [100]


def test_quarters_never_mix_two_tags_in_one_subtraction():
    raw = company(
        {
            "Revenues": [fact(100, "2025-01-01", "2025-03-31")],
            "RevenueFromContractWithCustomerExcludingAssessedTax": [
                fact(150, "2025-01-01", "2025-06-30")
            ],
        }
    )
    assert quarters(parse(raw), "revenue")["end"].to_list() == [D("2025-03-31")]


def test_52_and_53_week_years_align_by_period_end():
    rows = [
        fact(10, "2025-12-29", "2026-03-29", "1"),
        fact(21, "2025-12-29", "2026-06-28", "2"),
        fact(33, "2025-12-29", "2026-09-27", "3"),
        fact(47, "2025-12-29", "2027-01-03", "4", "10-K"),  # 53 weeks, 14 in the last quarter
    ]
    q = quarters(parse(company({"Revenues": rows})), "revenue")
    assert q["value"].to_list() == [10, 11, 12, 14]
    total = trailing_year(q)
    assert total["value"] == 47
    assert total["end"] == D("2027-01-03")


def test_trailing_year_needs_four_quarters_in_a_row():
    rows = [
        fact(10, "2025-01-01", "2025-03-31"),
        fact(11, "2025-04-01", "2025-06-30"),
        fact(13, "2025-10-01", "2025-12-31"),
        fact(14, "2026-01-01", "2026-03-31"),
    ]
    assert trailing_year(quarters(parse(company({"Revenues": rows})), "revenue")) is None


def test_foreign_filer_keeps_its_currency():
    raw = company({"Revenue": [fact(5, "2025-01-01", "2025-12-31")]}, "ifrs-full", "DKK")
    facts = parse(raw)
    assert facts["unit"].to_list() == ["DKK"]
    assert facts["metric"].to_list() == ["revenue"]


def test_balances_have_no_start_and_never_become_quarters():
    raw = company({"StockholdersEquity": [fact(9, None, "2025-03-31")]})
    facts = parse(raw)
    assert facts["start"].to_list() == [None]
    assert quarters(facts, "equity").is_empty()


def test_every_fact_carries_its_origin():
    [row] = parse(company({CFO: YEAR_OF_CASH_FLOW[:1]})).to_dicts()
    assert row["source"] == "SEC"
    assert row["source_url"].startswith("https://data.sec.gov/api/xbrl/companyfacts/CIK0000000001")
    assert row["fetched_at"] == FETCHED
    assert row["period"] == "2025-01-01/2025-03-31"


def test_a_company_with_no_usable_facts_gives_an_empty_table():
    empty = parse({"cik": 1, "entityName": "SHELL", "facts": {"dei": {}}})
    assert empty.is_empty()
    assert quarters(empty, "revenue").is_empty()
    with pytest.raises(KeyError):
        quarters(empty, "made_up_metric")


def test_a_recast_total_is_never_mixed_with_the_original():
    # A business is sold, and next year's reports recast nine months of the old year without it.
    rows = [
        fact(90, "2025-01-01", "2025-09-30", "q3", filed="2025-11-01"),
        fact(120, "2025-01-01", "2025-12-31", "fy", "10-K", filed="2026-02-20"),
        fact(60, "2025-01-01", "2025-09-30", "q3-next", filed="2026-11-01"),
    ]
    facts = parse(company({"Revenues": rows}))
    assert quarters(facts, "revenue")["value"].to_list() == [30]
    recast = [*rows, fact(80, "2025-01-01", "2025-12-31", "fy-next", "10-K", filed="2027-02-20")]
    facts = parse(company({"Revenues": recast}))
    assert quarters(facts, "revenue")["value"].to_list() == [20]
    then = datetime(2026, 12, 1, tzinfo=UTC)
    assert quarters(facts, "revenue", then)["value"].to_list() == [30]


def test_yearly_filers_get_years_when_there_are_no_quarters():
    rows = [
        fact(5, "2024-01-01", "2024-12-31", "a", "20-F", "2025-02-05"),
        fact(6, "2025-01-01", "2025-12-31", "b", "20-F", "2026-02-05"),
        fact(3, "2025-01-01", "2025-06-30", "c", "6-K", "2025-08-05"),
    ]
    facts = parse(company({"Revenue": rows}, "ifrs-full", "DKK"))
    assert years(facts, "revenue")["value"].to_list() == [5, 6]
    assert years(facts, "revenue", datetime(2026, 1, 1, tzinfo=UTC))["value"].to_list() == [5]


def test_acceptance_times_come_from_the_recent_list_and_the_older_files():
    def block(accession, accepted):
        return {"accessionNumber": [accession], "acceptanceDateTime": [accepted]}

    pages = {
        "/submissions/CIK0000000001.json": {
            "filings": {
                "recent": block("new", "2026-07-01T21:00:00.000Z"),
                "files": [{"name": "CIK0000000001-submissions-001.json"}],
            }
        },
        "/submissions/CIK0000000001-submissions-001.json": block("old", "2010-01-05T14:00:00.000Z"),
    }
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json=pages[r.url.path]))
    got = acceptance_times(1, SourceClient("sec", 0, transport=transport))
    assert got == {
        "new": datetime(2026, 7, 1, 21, tzinfo=UTC),
        "old": datetime(2010, 1, 5, 14, tzinfo=UTC),
    }


MISLABELED = [
    fact(92, "2018-01-01", "2018-06-30", "q2", filed="2018-08-08"),
    fact(194, "2018-01-01", "2018-12-31", "fy", "10-K", filed="2019-02-28"),
    fact(194, "2018-01-01", "2018-06-30", "oops", "8-K", filed="2019-08-08"),
]


def test_a_full_year_filed_under_a_six_month_label_is_set_aside_not_used():
    # CVS did this in August 2019 with its 2018 revenue.
    facts = parse(company({"Revenues": MISLABELED}))
    assert facts.filter("suspect")["accession"].to_list() == ["oops"]
    seen = as_of(facts, datetime(2020, 1, 1, tzinfo=UTC)).filter(end=D("2018-06-30"))
    assert seen["value"].to_list() == [92]


def test_an_ordinary_restatement_is_not_suspect():
    rows = [*MISLABELED[:2], fact(95, "2018-01-01", "2018-06-30", "fix", filed="2019-08-08")]
    assert not parse(company({"Revenues": rows}))["suspect"].any()


def test_a_company_with_no_sales_all_year_is_not_suspect():
    rows = [
        fact(3, "2025-01-01", "2025-06-30", "a", filed="2025-08-01"),
        fact(0, "2025-01-01", "2025-06-30", "b", filed="2025-09-01"),
        fact(0, "2025-01-01", "2025-12-31", "c", "10-K", filed="2026-02-01"),
    ]
    assert not parse(company({"Revenues": rows}))["suspect"].any()


def test_a_company_number_sent_as_text_still_works():
    """The SEC sends some newer companies' numbers as "0002062583"."""
    raw = {"cik": "0002062583", "facts": {}} | {
        "facts": {"us-gaap": {"Assets": {"units": {}}, "Revenues": {"units": {"USD": [
            {"start": "2026-01-01", "end": "2026-03-31", "val": 5, "accn": "a", "form": "10-Q",
             "filed": "2026-05-01"}]}}}}
    }  # fmt: skip
    assert parse_facts(raw, {}, datetime(2026, 5, 2, tzinfo=UTC))["cik"].to_list() == [2062583]


def said(val, start, end, accn, form, filed):
    return {"val": val, "start": start, "end": end, "accn": accn, "form": form, "filed": filed}


def filer(**tags):
    units = {tag: {"units": {"USD": rows}} for tag, rows in tags.items()}
    body = {"cik": 1, "facts": {"us-gaap": units}}
    return parse_facts(body, {}, datetime(2026, 12, 24, tzinfo=UTC))


YEAR = ("2025-04-26", "2026-04-24")


@pytest.mark.parametrize("form", ["DEF 14A", "PRE 14A", "DEFM14A", "DEF 14C", "ARS"])
def test_a_proxy_statement_never_changes_a_financial_figure(form):
    """Medtronic's proxy tags net income as 4,801 in its pay table, meaning millions, two months
    after the 10-K said 4,801,000,000."""
    facts = filer(NetIncomeLoss=[
        said(4_801_000_000, *YEAR, "k", "10-K", "2026-06-18"),
        said(4_801, *YEAR, "p", form, "2026-08-20"),
    ])  # fmt: skip
    assert years(facts, "net_income")["value"].to_list() == [4_801_000_000]


def test_a_small_piece_tagged_as_the_total_is_set_aside():
    """J&J tags $109 million in a note as research spending. The income statement says $14,665
    million, under a tag that by definition can't be larger than the total."""
    facts = filer(
        ResearchAndDevelopmentExpense=[said(109, *YEAR, "k", "10-K", "2026-06-18")],
        ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost=[
            said(14_665, *YEAR, "k", "10-K", "2026-06-18")
        ],
    )
    assert years(facts, "research_and_development")["value"].to_list() == [14_665]


def test_a_real_total_still_wins_over_its_part():
    facts = filer(
        ResearchAndDevelopmentExpense=[said(120, *YEAR, "k", "10-K", "2026-06-18")],
        ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost=[
            said(100, *YEAR, "k", "10-K", "2026-06-18")
        ],
        Revenues=[said(500, *YEAR, "k", "10-K", "2026-06-18")],
        RevenueFromContractWithCustomerExcludingAssessedTax=[
            said(450, *YEAR, "k", "10-K", "2026-06-18")
        ],
    )
    assert years(facts, "research_and_development")["value"].to_list() == [120]
    assert years(facts, "revenue")["value"].to_list() == [500]


def test_net_revenue_after_excise_tax_is_not_mistaken_for_a_piece():
    """Cronos reports 147 net of cannabis excise tax and 193 before it. The net one is revenue."""
    facts = filer(
        RevenueFromContractWithCustomerExcludingAssessedTax=[
            said(147, *YEAR, "k", "10-K", "2026-06-18")
        ],
        RevenueFromContractWithCustomerIncludingAssessedTax=[
            said(193, *YEAR, "k", "10-K", "2026-06-18")
        ],
    )
    assert years(facts, "revenue")["value"].to_list() == [147]


def test_the_piece_rule_doesnt_look_ahead():
    """A part that became public later can't change what an earlier reader saw."""
    facts = filer(
        Revenues=[said(5, *YEAR, "a", "10-K", "2026-06-18")],
        RevenueFromContractWithCustomerExcludingAssessedTax=[
            said(9, *YEAR, "b", "10-K/A", "2026-09-18")
        ],
    )
    july = datetime(2026, 7, 1, tzinfo=UTC)
    assert years(facts, "revenue", july)["value"].to_list() == [5]


def counts(*rows):
    """(date, shares, filed) rows from the front page of each report."""
    items = [
        {"val": val, "end": end, "accn": f"a{n}", "form": "10-Q", "filed": filed}
        for n, (end, val, filed) in enumerate(rows)
    ]
    dei = {"EntityCommonStockSharesOutstanding": {"units": {"shares": items}}}
    now = datetime(2026, 12, 24, tzinfo=UTC)
    return parse_facts({"cik": 1, "facts": {"dei": dei}}, {}, now)


HISTORY = [
    ("2025-08-01", 36_200_000, "2025-08-10"), ("2025-11-01", 36_300_000, "2025-11-10"),
    ("2026-03-01", 36_400_000, "2026-03-10"),
]  # fmt: skip


def good(facts):
    return facts.filter(~pl.col("suspect")).sort("end")["value"].to_list()


def test_a_share_count_typed_in_thousands_is_set_aside():
    """Armata's May 2026 report says 36,710 shares. It has 36.7 million."""
    facts = counts(*HISTORY, ("2026-05-08", 36_710, "2026-05-12"))
    assert good(facts) == [36_200_000, 36_300_000, 36_400_000]


def test_a_real_share_sale_or_reverse_split_is_kept():
    facts = counts(*HISTORY, ("2026-05-08", 150_000_000, "2026-05-12"),
                   ("2026-08-08", 1_500_000, "2026-08-12"))  # fmt: skip
    assert good(facts)[-2:] == [150_000_000, 1_500_000]


def test_an_old_figure_repeated_in_the_wrong_units_is_not_a_restatement():
    """Zura's 2026 report repeats 2025's nine-month loss as 51,475 instead of 51,475,000."""
    nine = ("2025-01-01", "2025-09-30")
    facts = filer(NetIncomeLoss=[
        said(-40_000_000, "2024-01-01", "2024-09-30", "a", "10-Q", "2024-11-01"),
        said(-52_000_000, "2024-01-01", "2024-12-31", "b", "10-K", "2025-03-01"),
        said(-16_000_000, "2025-01-01", "2025-03-31", "c", "10-Q", "2025-05-01"),
        said(-51_475_000, *nine, "d", "10-Q", "2025-11-01"),
        said(-51_475, *nine, "e", "10-Q", "2026-11-01"),
        said(-68_650_000, "2025-01-01", "2025-12-31", "f", "10-K", "2026-03-01"),
    ])  # fmt: skip
    [last] = quarters(facts, "net_income").filter(pl.col("end") == date(2025, 12, 31)).to_dicts()
    assert last["value"] == -17_175_000


def test_a_small_real_quarter_is_not_called_a_mistake():
    """Healthcare Realty lost only 56,000 in one quarter. With no second version saying otherwise,
    a small number is just a small number."""
    facts = filer(NetIncomeLoss=[
        said(-50_000_000, "2025-01-01", "2025-03-31", "a", "10-Q", "2025-05-01"),
        said(-60_000_000, "2025-04-01", "2025-06-30", "b", "10-Q", "2025-08-01"),
        said(-55_000_000, "2025-07-01", "2025-09-30", "c", "10-Q", "2025-11-01"),
        said(-56_000, "2026-01-01", "2026-03-31", "d", "10-Q", "2026-05-01"),
    ])  # fmt: skip
    assert quarters(facts, "net_income")["value"].to_list()[-1] == -56_000


def test_minority_owners_profit_is_not_counted_when_the_filing_separates_it():
    """Tenet tags its bottom line only as profit for common shareholders. The larger total includes
    what belongs to the doctors who co-own its surgery centers."""
    facts = filer(
        ProfitLoss=[said(2_300, *YEAR, "k", "10-K", "2026-06-18")],
        NetIncomeLossAvailableToCommonStockholdersBasic=[
            said(1_400, *YEAR, "k", "10-K", "2026-06-18")
        ],
    )
    assert years(facts, "net_income")["value"].to_list() == [1_400]


@pytest.mark.parametrize(
    ("metric", "tag"),
    [
        ("equity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"),
        ("cash", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"),
        ("cash", "Cash"),
    ],
)
def test_a_wider_line_is_used_only_when_the_exact_one_is_missing(metric, tag):
    row = {"val": 90, "end": "2026-09-30", "accn": "q", "form": "10-Q", "filed": "2026-11-01"}
    facts = filer(**{tag: [row]})
    assert as_of(facts, datetime(2026, 12, 1, tzinfo=UTC)).select("metric", "value").rows() == [
        (metric, 90.0)
    ]
    exact = {"equity": "StockholdersEquity", "cash": "CashAndCashEquivalentsAtCarryingValue"}
    both = filer(**{tag: [row], exact[metric]: [row | {"val": 80}]})
    assert as_of(both, datetime(2026, 12, 1, tzinfo=UTC))["value"][0] == 80


def test_a_quarter_uses_the_total_not_one_line_of_it():
    """Teva: the fourth quarter worked out from the contract tag is 4,711. The line tagged as
    total revenue for that quarter says 1,500."""
    nine = ("2025-01-01", "2025-09-30")
    facts = filer(
        Revenues=[said(1_500, "2025-10-01", "2025-12-31", "k", "10-K", "2026-02-20")],
        RevenueFromContractWithCustomerExcludingAssessedTax=[
            said(12_547, *nine, "q", "10-Q", "2025-11-01"),
            said(17_258, "2025-01-01", "2025-12-31", "k", "10-K", "2026-02-20"),
        ],
    )
    assert quarters(facts, "revenue")["value"].to_list() == [4_711]


def test_a_later_filing_cannot_set_aside_an_earlier_revision():
    """Otherwise what a reader saw in September would change in November."""
    half = ("2025-01-01", "2025-06-30")
    first = said(9, *half, "a", "10-Q", "2025-08-01")
    revised = said(10, *half, "b", "10-Q/A", "2025-09-01")
    nine = said(10, "2025-01-01", "2025-09-30", "c", "10-Q", "2025-11-01")
    september = datetime(2025, 9, 15, tzinfo=UTC)
    for rows in ([first, revised], [first, revised, nine]):
        assert as_of(filer(Revenues=rows), september)["value"].to_list() == [10]


def test_a_whole_filing_in_the_wrong_scale_is_set_aside():
    """Universe Pharmaceuticals' 2025 report tags every amount 1,000 times too large."""
    y23, y24, y25 = (("2022-10-01", "2023-09-30"), ("2023-10-01", "2024-09-30"),
                     ("2024-10-01", "2025-09-30"))  # fmt: skip
    facts = filer(
        Revenues=[
            said(32_308_735, *y23, "a", "20-F", "2024-01-30"),
            said(32_308_735, *y23, "b", "20-F", "2025-04-29"),
            said(23_024_458, *y24, "b", "20-F", "2025-04-29"),
            said(32_308_735_000, *y23, "c", "20-F", "2026-01-29"),
            said(23_024_458_000, *y24, "c", "20-F", "2026-01-29"),
            said(17_858_732_000, *y25, "c", "20-F", "2026-01-29"),
        ],
        NetIncomeLoss=[
            said(-6_161_000, *y23, "a", "20-F", "2024-01-30"),
            said(-6_161_000, *y23, "b", "20-F", "2025-04-29"),
            said(-6_161_000_000, *y23, "c", "20-F", "2026-01-29"),
        ],
    )
    good = facts.filter(~pl.col("suspect"))
    assert set(good["accession"]) == {"a", "b"}
    assert good["value"].max() == 32_308_735


def test_a_company_that_fixes_its_own_scale_is_believed():
    """One early filing in thousands is the mistake, not the correct ones after it."""
    y22, y23 = ("2022-01-01", "2022-12-31"), ("2023-01-01", "2023-12-31")
    facts = filer(
        Revenues=[
            said(5_000, *y22, "a", "10-K", "2023-03-01"),
            said(5_000_000, *y22, "b", "10-K", "2024-03-01"),
            said(7_000_000, *y23, "b", "10-K", "2024-03-01"),
        ],
        NetIncomeLoss=[
            said(-9_000, *y22, "a", "10-K", "2023-03-01"),
            said(-9_000_000, *y22, "b", "10-K", "2024-03-01"),
        ],
    )
    assert not facts.filter(pl.col("accession") == "b")["suspect"].any()
