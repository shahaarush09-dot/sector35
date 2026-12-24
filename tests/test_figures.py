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
