from datetime import UTC, date, datetime

import httpx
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
