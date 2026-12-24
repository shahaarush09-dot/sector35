import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from s35.universe.changes import (
    being_bought,
    changes,
    confirm,
    deal_pending,
    exit_of,
    read_filings,
)

REAL = Path("tests/fixtures/filings")
NIGHT = datetime(2026, 12, 23, tzinfo=UTC)


def real(name):
    body = json.loads((REAL / f"{name}.json").read_text("utf-8"))
    return changes(body["cik"], read_filings(body), body["formerNames"], body["name"])


def made(*rows):
    """(date, form, items) rows, as the SEC lists them."""
    keys = ("filingDate", "form", "items")
    recent = {key: [row[n] for row in rows] for n, key in enumerate(keys)}
    recent["acceptanceDateTime"] = [f"{row[0]}T21:00:00.000Z" for row in rows]
    recent["accessionNumber"] = [f"0000000001-26-{n:06d}" for n in range(len(rows))]
    recent["primaryDocument"] = ["a.htm"] * len(rows)
    return changes(1, read_filings({"cik": 1, "filings": {"recent": recent}}), [], "Acme")


@pytest.mark.parametrize(
    ("name", "announced", "left"),
    [
        ("hologic", date(2025, 10, 21), date(2026, 4, 7)),
        ("enhabit", date(2026, 2, 23), date(2026, 5, 15)),
    ],
)
def test_taken_private_is_found_from_filings_alone(name, announced, left):
    events = real(name)
    [deal] = [e for e in events if e.kind == "deal announced"]
    assert deal.effective_on == announced
    gone = exit_of(events)
    assert (gone.kind, gone.effective_on, gone.detail) == ("left the market", left, "acquired")
    assert gone.source_url.startswith("https://www.sec.gov/Archives/edgar/data/")


def test_the_deal_flag_uses_only_what_was_public_that_day():
    events = real("hologic")
    assert not deal_pending(events, datetime(2025, 10, 20, tzinfo=UTC))
    assert deal_pending(events, datetime(2025, 10, 22, tzinfo=UTC))
    assert deal_pending(events, datetime(2026, 4, 1, tzinfo=UTC))
    assert not deal_pending(events, datetime(2026, 4, 9, tzinfo=UTC))


def test_minimed_lists_then_separates_from_its_parent():
    events = {e.kind: e for e in real("minimed")}
    assert events["listed"].effective_on == date(2026, 3, 5)
    assert events["separated from its parent"].effective_on == date(2026, 10, 16)
    assert exit_of(real("minimed")) is None
    assert not deal_pending(real("minimed"), NIGHT)


def test_form_25_for_one_note_does_not_delist_the_company():
    events = real("becton")
    assert exit_of(events) is None
    assert not [e for e in events if e.kind == "left its exchange"]


def test_moving_to_over_the_counter_is_not_an_exit():
    events = made(("2026-09-02", "25-NSE", ""), ("2026-08-20", "8-K", "3.01,9.01"))
    assert exit_of(events) is None
    assert events[-1].kind == "left its exchange"


def test_bankruptcy_is_the_reason_when_one_came_first():
    events = made(
        ("2026-06-20", "15-12G", ""), ("2026-06-01", "25-NSE", ""), ("2026-03-01", "8-K", "1.03"),
    )  # fmt: skip
    assert [e.kind for e in events] == ["bankruptcy", "left the market"]
    assert exit_of(events).detail == "bankruptcy"


def test_a_cancelled_deal_stops_being_pending():
    events = made(
        ("2026-08-01", "8-K", "1.02,8.01"),
        ("2026-05-20", "DEFM14A", ""),
        ("2026-05-01", "8-K", "1.01"),
        ("2026-05-01", "DEFA14A", ""),
    )
    assert deal_pending(events, datetime(2026, 6, 1, tzinfo=UTC))
    assert not deal_pending(events, NIGHT)
    assert [e.kind for e in events] == ["deal announced", "deal ended"]


def test_an_announcement_with_no_merger_filing_after_it_lapses():
    events = made(("2026-01-05", "8-K", "1.01"), ("2026-01-05", "DEFA14A", ""))
    assert deal_pending(events, datetime(2026, 1, 20, tzinfo=UTC))
    assert not deal_pending(events, NIGHT)


def test_a_new_name_is_an_event_but_the_same_name_respelled_is_not():
    past = [
        {"name": "Oldco Pharma Inc", "from": "2020-01-01", "to": "2026-03-03T04:00:00.000Z"},
        {"name": "ACME INC", "from": "2026-03-03", "to": "2026-05-01T04:00:00.000Z"},
    ]
    [event] = changes(1, [], past, "Acme, Inc.")
    assert (event.kind, event.effective_on) == ("changed name", date(2026, 3, 3))
    assert event.detail == "was Oldco Pharma Inc"


def test_an_old_false_alarm_does_not_hide_a_later_real_deal():
    events = made(
        ("2026-06-10", "PREM14A", ""),
        ("2025-03-05", "8-K", "1.01"),
        ("2025-03-05", "DEFA14A", ""),
    )
    assert [e.effective_on.year for e in events] == [2025, 2026]
    assert not deal_pending(events, datetime(2025, 12, 1, tzinfo=UTC))
    assert deal_pending(events, NIGHT)


def test_a_company_that_keeps_reporting_never_left():
    """Sanofi's Form 25 and Form 15 in March 2020 were for one listed right, not the company."""
    events = made(
        ("2021-03-04", "20-F", ""), ("2020-03-16", "15-12B", ""), ("2020-03-04", "25-NSE", ""),
    )  # fmt: skip
    assert events == []


def test_a_buyer_making_a_tender_offer_is_not_being_bought():
    assert made(("2026-10-31", "SC TO-T", "")) == []


def test_a_deal_lapses_when_nothing_closes_for_eighteen_months():
    events = made(("2024-02-01", "DEFM14A", ""))
    assert deal_pending(events, datetime(2025, 6, 1, tzinfo=UTC))
    assert not deal_pending(events, NIGHT)


def test_a_reverse_merger_is_not_a_separation():
    events = made(("2026-06-01", "8-K", "2.01,5.01"), ("2026-03-01", "S-4", ""))
    assert events == []


BUYER = (
    "Bigco, Inc. (the “Company”) entered into a merger agreement with Smallco. Each share of "
    "Smallco common stock will be converted into the right to receive $4.00. Smallco will become "
    "a wholly owned subsidiary of the Company."
)
TARGET = (
    "Each share of common stock of the Company (“Company Common Stock”) issued and outstanding "
    "will be cancelled and converted into the right to receive $38.00 in cash, without interest. "
    "Upon completion the Company\u2019s common stock will be delisted from Nasdaq."
)


RISK = (
    "Our common stock could be delisted from Nasdaq. If the Merger Agreement is not consummated, "
    "it is anticipated that we will be delisted from Nasdaq."
)
ISSUES_SHARES = (
    "Each share of capital stock of Merger Sub shall be cancelled and converted into only the "
    "right to receive Company Common Stock at the Exchange Ratio."
)
GRANTEE = (
    "In lieu of each share of common stock of the Company, a grantee is entitled to receive the "
    "same number of new shares."
)
BRITISH = (
    "All ordinary shares, nominal value 5p per share (the “Company Ordinary Shares”), issued and "
    "outstanding will be transferred to Purchaser, and the holders of Company Ordinary Shares "
    "will have the right to receive, for each such share, $6.67 in cash."
)
LONG = (
    "Each issued and outstanding share of common stock of the Company, par value $0.01 per share, "
    + "other than the shares described below in the clauses that follow, " * 5
    + "will be converted into the right to receive $23.50 in cash."
)


@pytest.mark.parametrize(
    ("text", "answer"),
    [
        (TARGET, True),
        (BUYER, False),
        (RISK, False),
        (ISSUES_SHARES, False),
        (BRITISH, True),
        (LONG, True),
        (LONG.replace(" ", "\n"), True),
        ("All outstanding shares of the Company are valid. " + ISSUES_SHARES, False),
        (GRANTEE, False),
        ("Hello.", False),
    ],
)
def test_the_filing_says_who_is_being_bought(text, answer):
    assert being_bought(text) is answer


def test_only_a_confirmed_target_counts_as_pending():
    rows = [("2026-11-01", "8-K", "1.01"), ("2026-11-01", "DEFA14A", "")]
    plain = made(*rows)
    assert plain[0].confirmed is None
    yes, no, unread = (confirm(plain, NIGHT, lambda url, t=t: t) for t in (TARGET, BUYER, None))
    assert [e.confirmed for e in (yes[0], no[0], unread[0])] == [True, False, None]
    assert deal_pending(yes, NIGHT)
    assert not deal_pending(no, NIGHT)


@pytest.mark.parametrize("name", ["Merger Agreement", "Transaction Agreement"])
def test_a_deal_can_end_under_either_name(name):
    events = made(("2026-11-20", "8-K", "1.02"), ("2026-11-01", "DEFM14A", ""))
    said = f"On December 14 the parties agreed to terminate the {name}."
    assert not deal_pending(confirm(events, NIGHT, lambda url: TARGET + said), NIGHT)


def test_ending_a_loan_does_not_end_the_deal():
    rows = [("2026-11-20", "8-K", "1.02"), ("2026-11-01", "DEFM14A", "")]
    events = made(*rows)
    loan = confirm(events, NIGHT, lambda url: TARGET + " We ended our credit agreement.")
    assert [e.kind for e in loan] == ["deal announced"]
    said = "The parties agreed to terminate the Merger Agreement, effective immediately."
    over = confirm(events, NIGHT, lambda url: TARGET + said)
    assert not deal_pending(over, NIGHT)


def test_a_stock_already_over_the_counter_can_be_bought_without_a_form_25():
    """Aptose had left Nasdaq a year before it was bought, so only a Form 15 marks the end."""
    events = made(
        ("2026-07-01", "15-12G", ""), ("2026-07-01", "8-K", "2.01,3.03,5.01"),
        ("2025-08-20", "10-Q", ""), ("2025-06-10", "25-NSE", ""),
    )  # fmt: skip
    assert exit_of(events).detail == "acquired"


RHYTHM = (
    "each share of the common stock, par value $0.001 per share, of the Company issued and "
    "outstanding immediately prior to the Effective Time will be converted into the right to "
    "receive an amount in cash equal to $128.00."
)


def test_a_par_value_in_the_middle_of_the_sentence_does_not_hide_the_target():
    assert being_bought(RHYTHM) is True


def test_only_the_target_answers_a_tender_offer():
    """An SC 14D9 is the target's own advice to its holders, so no text is needed to be sure."""
    events = made(("2026-11-20", "SC 14D9", ""))
    assert [e.confirmed for e in confirm(events, NIGHT, lambda url: "Hello.")] == [True]
    early = made(
        ("2026-11-20", "SC 14D9", ""), ("2026-11-10", "SC14D9C", ""), ("2026-11-10", "8-K", "1.01")
    )
    assert [e.confirmed for e in confirm(early, NIGHT, lambda url: BUYER)] == [True]


def test_a_confirmed_deal_carries_its_price():
    events = made(("2026-11-01", "DEFM14A", ""))
    [deal] = confirm(events, NIGHT, lambda url: TARGET)
    assert deal.detail == "$38.00 in cash per share"
    [other] = confirm(events, NIGHT, lambda url: BUYER)
    assert other.detail == ""
