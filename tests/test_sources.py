from datetime import UTC, date, datetime

import httpx
import pytest

from s35.http import BadPayload, SourceClient, SourceFailed
from s35.sources import federal_register, treasury

CSV = b'Date,"5 YR","7 YR","10 YR"\n12/22/2026,2.70,2.77,2.86\n12/21/2026,2.73,N/A,2.87\n'
RULES = {
    "count": 2,
    "results": [
        {
            "document_number": "2026-1",
            "title": "New rule",
            "type": "Rule",
            "publication_date": "2026-12-22",
            "html_url": "https://www.federalregister.gov/d/2026-1",
            "agencies": [{"name": "Centers for Medicare & Medicaid Services"}, {"raw_name": "X"}],
        },
    ],
}


def client(body, seen=None):
    def handler(request):
        if seen is not None:
            seen.append(request)
        return httpx.Response(200, **body)

    return SourceClient("t", 0, transport=httpx.MockTransport(handler))


def test_treasury_rows_are_dated_and_missing_values_are_left_out():
    rows, prov = treasury.real_yields(date(2026, 12, 23), client({"content": CSV}))
    assert rows[0] == {"date": "2026-12-22", "term": "5 YR", "percent": 2.70}
    assert [r["term"] for r in rows if r["date"] == "2026-12-21"] == ["5 YR", "10 YR"]
    assert prov.period == "2026-12-22"
    # Published in the evening, New York time. Never treated as known that morning.
    assert prov.known_at == datetime(2026, 12, 22, 23, tzinfo=UTC)


def test_treasury_past_run_ignores_later_days():
    rows, prov = treasury.real_yields(date(2026, 12, 22), client({"content": CSV}))
    assert {r["date"] for r in rows} == {"2026-12-21"}
    assert prov.period == "2026-12-21"


def test_treasury_with_no_usable_days_is_an_error_not_an_empty_page():
    with pytest.raises(BadPayload):
        treasury.real_yields(date(2026, 1, 1), client({"content": CSV}))


def test_rules_keep_title_link_and_agency():
    seen = []
    rows, prov = federal_register.health_rules(date(2026, 12, 23), client({"json": RULES}, seen))
    assert rows == [
        {
            "date": "2026-12-22",
            "title": "New rule",
            "kind": "Rule",
            "agencies": ["Centers for Medicare & Medicaid Services"],
            "url": "https://www.federalregister.gov/d/2026-1",
        }
    ]
    assert prov.period == "2026-12-22"
    asked = str(seen[0].url)
    assert "2026-12-23" in asked
    assert "food-and-drug-administration" in asked


def by_year(answers):
    """One canned answer per year in the address."""

    def handler(request):
        year = next(y for y in answers if f"/{y}/" in str(request.url))
        return answers[year]

    return SourceClient("t", 0, transport=httpx.MockTransport(handler))


@pytest.mark.parametrize(
    "new_year",
    [httpx.Response(404), httpx.Response(200, content=b""), httpx.Response(200, content=b"Date\n")],
)
def test_early_january_uses_last_year_when_the_new_file_is_not_there(new_year):
    source = by_year({2027: new_year, 2026: httpx.Response(200, content=CSV)})
    rows, prov = treasury.real_yields(date(2027, 1, 2), source)
    assert prov.period == "2026-12-22"
    assert "/2026/" in prov.source_url
    assert rows


def test_both_years_missing_is_still_a_failure():
    source = by_year({2027: httpx.Response(404), 2026: httpx.Response(404)})
    with pytest.raises(SourceFailed):
        treasury.real_yields(date(2027, 1, 2), source)


def test_a_missing_current_file_later_in_the_year_is_a_failure():
    with pytest.raises(SourceFailed):
        treasury.real_yields(date(2027, 6, 2), by_year({2027: httpx.Response(404)}))
