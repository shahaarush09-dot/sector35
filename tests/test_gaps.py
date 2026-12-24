import json
from datetime import date
from pathlib import Path

import pytest

from s35.universe.gaps import Gap, count_moved, explain, unexplained

TODAY = date(2026, 12, 24)
HOLOGIC = json.loads(Path("tests/fixtures/filings/hologic.json").read_text("utf-8"))


def filer(name="Acme Inc", tickers=(), **forms):
    rows = [(form.replace("_", "-"), day) for form, day in forms.items()]
    recent = {
        "form": [form for form, _ in rows],
        "filingDate": [day for _, day in rows],
        "acceptanceDateTime": [f"{day}T21:00:00.000Z" for _, day in rows],
        "items": [""] * len(rows),
        "accessionNumber": [f"0000000001-26-{n:06d}" for n in range(len(rows))],
        "primaryDocument": ["a.htm"] * len(rows),
    }
    body = {"cik": 1, "name": name, "tickers": list(tickers), "formerNames": []}
    return body | {"filings": {"recent": recent}}


def test_a_company_that_was_bought_is_explained_from_its_filings():
    gap = explain("Hologic Inc", "fund VHT", [HOLOGIC], TODAY)
    assert gap.reason == "left the market on 2026-04-07: acquired"
    assert gap.source_url.startswith("https://www.sec.gov/")


@pytest.mark.parametrize(
    ("bodies", "reason"),
    [
        ([], "not registered with the SEC under this name, and no US ticker"),
        ([filer(D="2026-01-05")], "no public reports at the SEC under this name, and no US ticker"),
        ([filer(X10_K="2019-03-01")], "stopped filing with the SEC on 2019-03-01"),
    ],
)
def test_reasons_come_from_the_record(bodies, reason):
    for body in bodies:
        forms = body["filings"]["recent"]["form"]
        body["filings"]["recent"]["form"] = [form.replace("X10-K", "10-K") for form in forms]
    assert explain("Acme", "trial sponsor", bodies, TODAY).reason == reason


def test_unexplained_gap_fails():
    live = filer(tickers=["ACME"])
    live["filings"] = HOLOGIC["filings"] | {
        "recent": {key: rows[-1:] for key, rows in HOLOGIC["filings"]["recent"].items()}
    }
    live["filings"]["recent"]["filingDate"] = ["2026-11-01"]
    live["filings"]["recent"]["form"] = ["10-Q"]
    live["filings"]["recent"]["items"] = [""]
    gap = explain("Acme", "fund XBI", [live], TODAY)
    assert gap.reason == ""
    assert unexplained([gap, Gap("Other", "fund XBI", "private", "")]) == [gap]


def test_a_name_shared_by_two_filers_is_explained_only_if_both_are():
    live = filer(tickers=["ACME"], **{"8_K": "2026-11-01"})
    assert explain("Acme", "fund XBI", [filer(D="2026-01-05"), live], TODAY).reason == ""


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("HOLOGIC INC CVR", "a payment right left over from a finished deal, not a share"),
        ("STATE STREET 60 DAY MONEY MARKET FUND857", "the fund's own cash, not a company"),
    ],
)
def test_things_in_a_fund_that_are_not_shares(name, reason):
    assert explain(name, "fund IHI", [], TODAY).reason == reason


def test_a_placeholder_in_a_fund_filing_is_not_a_company():
    gap = explain("New Issuer: BB Company ID:54419104", "fund VHT", [], TODAY)
    assert gap.reason == "the fund's own filing gives no company name"


def test_three_percent_jump_holds_the_update():
    assert count_moved(1500, 1545) == "the company count moved 3.0% in one night, 1,500 to 1,545"
    assert count_moved(1500, 1455)
    assert count_moved(1500, 1529) is None
    assert count_moved(0, 1500) is None  # The first build has nothing to compare with
