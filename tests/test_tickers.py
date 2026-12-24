from datetime import UTC, date, datetime, timedelta

import httpx
import polars as pl
import pytest

from s35.actions import adjusted
from s35.archive import read_dataset, write_partition
from s35.http import BadPayload, SourceClient
from s35.sources.massive import ticker_events
from s35.tickers import (
    ANSWERS,
    DATASET,
    SPANS,
    ask_about_new_tickers,
    collect,
    listings,
    spans,
    suspects,
    under_todays_ticker,
)

NOW = datetime(2026, 12, 24, 21, tzinfo=UTC)
START, TODAY = date(2024, 12, 23), date(2026, 12, 23)


def answer(*events):
    changes = [
        {"ticker_change": {"ticker": ticker}, "type": "ticker_change", "date": day}
        for ticker, day in events
    ]
    return {"results": {"composite_figi": "BBG002WN7DT2", "cik": "0001422142", "events": changes}}


def massive(body, status=200):
    transport = httpx.MockTransport(lambda request: httpx.Response(status, json=body))
    return SourceClient("massive", min_interval_s=0, transport=transport)


def said(symbol, *events):
    """What Massive says about the company called `symbol` today."""
    rows = [{"ticker": ticker, "on": on} for ticker, on in events] or [{"ticker": None, "on": None}]
    return pl.DataFrame(
        [dict.fromkeys(ANSWERS) | {"id": f"{symbol}{n}", "symbol": symbol, "fetched_at": NOW} | row
         for n, row in enumerate(rows)],
        schema=ANSWERS,
    )  # fmt: skip


def traded(*runs):
    """Every weekday from one date to another."""
    rows = [
        (symbol, first + timedelta(days=n))
        for symbol, first, last in runs
        for n in range((last - first).days + 1)
        if (first + timedelta(days=n)).weekday() < 5
    ]
    return pl.DataFrame(rows, schema={"symbol": pl.String, "period": pl.Date}, orient="row")


def known(*rows):
    return pl.DataFrame(rows, schema=SPANS, orient="row")


def prices(*rows):
    return pl.DataFrame(
        rows, schema={"symbol": pl.String, "period": pl.Date, "close": pl.Float64}, orient="row"
    )


CHANGED = date(2025, 3, 19)
WHITEHAWK = traded(("AADI", START, date(2025, 3, 18)), ("WHWK", CHANGED, TODAY))
AADI_THEN_WHWK = known(("WHWK", "AADI", None, CHANGED), ("WHWK", "WHWK", CHANGED, None))


def test_massives_answer_is_stored_as_given():
    body = answer(("WHWK", "2025-03-19"), ("AADI", "2021-08-27"))
    rows = ticker_events("WHWK", massive(body), "SECRETKEY")
    assert [(r["ticker"], r["on"]) for r in rows] == [
        ("AADI", date(2021, 8, 27)), ("WHWK", CHANGED),
    ]  # fmt: skip
    assert {r["cik"] for r in rows} == {1422142}
    assert "SECRETKEY" not in str(rows)


@pytest.mark.parametrize(("body", "status"), [({"status": "NOT_FOUND"}, 404), (answer(), 200)])
def test_no_answer_is_stored_too_so_it_is_not_asked_again(body, status):
    [row] = ticker_events("FOREF", massive(body, status), "k")
    assert (row["symbol"], row["ticker"], row["on"]) == ("FOREF", None, None)


def test_a_change_is_believed_when_the_old_ticker_stops_as_the_new_one_starts():
    """Aadi Bioscience became Whitehawk Therapeutics on 2025-03-19."""
    asked = said("WHWK", ("AADI", date(2021, 8, 27)), ("WHWK", CHANGED))
    assert spans(asked, WHITEHAWK, {}).rows() == AADI_THEN_WHWK.rows()


def test_two_changes_in_a_row_both_join():
    second = date(2026, 6, 1)
    asked = said("CCC", ("AAA", date(2020, 1, 2)), ("BBB", CHANGED), ("CCC", second))
    seen = traded(("AAA", START, date(2025, 3, 18)), ("BBB", CHANGED, date(2026, 5, 29)),
                  ("CCC", second, TODAY))  # fmt: skip
    assert spans(asked, seen, {}).rows() == [
        ("CCC", "AAA", None, CHANGED), ("CCC", "BBB", CHANGED, second),
        ("CCC", "CCC", second, None),
    ]  # fmt: skip


def test_a_change_our_own_prices_deny_is_ignored():
    """Massive says Teva took its ticker in September 2026. It has traded as TEVA every day."""
    asked = said("TEVA", ("TEVJ", date(2021, 9, 23)), ("S941", date(2023, 11, 18)),
                 ("TEVA", date(2026, 9, 14)))  # fmt: skip
    assert spans(asked, traded(("TEVA", START, TODAY)), {}).is_empty()


def test_an_old_ticker_that_kept_trading_is_not_this_company():
    asked = said("WHWK", ("AADI", date(2021, 8, 27)), ("WHWK", CHANGED))
    seen = traded(("AADI", START, TODAY), ("WHWK", CHANGED, TODAY))
    assert spans(asked, seen, {}).is_empty()


def test_a_reused_ticker_is_cut_only_with_a_listing_to_prove_it():
    """RNA was Avidity until Novartis bought it. Now it is Atrium, a spin-off."""
    asked = said("RNA", ("RNA", date(2026, 3, 2)))
    seen = traded(("RNA", START, TODAY))
    assert spans(asked, seen, {"RNA": [date(2026, 2, 26)]}).rows() == [
        ("RNA", "RNA", date(2026, 3, 2), None)
    ]
    assert spans(asked, seen, {}).is_empty()
    assert spans(asked, seen, {"RNA": [date(2025, 1, 6)]}).is_empty()


def test_a_new_ticker_that_someone_else_used_before_drops_their_prices():
    asked = said("WHWK", ("AADI", date(2021, 8, 27)), ("WHWK", CHANGED))
    seen = pl.concat([WHITEHAWK, traded(("WHWK", START, date(2025, 1, 31)))])
    assert spans(asked, seen, {}).rows() == AADI_THEN_WHWK.rows()


def test_a_made_up_ticker_between_two_real_ones_is_skipped():
    """Massive lists placeholders, such as S540, that never traded."""
    events = said("DOGP", ("CBDS", date(2021, 9, 23)), ("S540", date(2023, 11, 18)),
                  ("DOGP", date(2025, 6, 10)))  # fmt: skip
    trades = traded(("CBDS", START, date(2025, 6, 9)), ("DOGP", date(2025, 6, 10), TODAY))
    day = date(2025, 6, 10)
    want = known(("DOGP", "CBDS", None, day), ("DOGP", "DOGP", day, None))
    assert spans(events, trades, {}).equals(want)


def test_a_letter_added_in_bankruptcy_joins_when_prices_hand_over():
    """Karyopharm became KPTIQ on 2026-11-11. Massive's list stops at KPTI."""
    events = said("KPTIQ", ("KPTI", date(2020, 2, 26)))
    day = date(2026, 11, 11)
    trades = traded(("KPTI", START, date(2026, 11, 10)), ("KPTIQ", day, TODAY))
    want = known(("KPTIQ", "KPTI", None, day), ("KPTIQ", "KPTIQ", day, None))
    assert spans(events, trades, {}).equals(want)
    both = traded(("KPTI", START, TODAY), ("KPTIQ", day, TODAY))
    assert spans(events, both, {}).is_empty()


def test_a_ticker_left_for_a_while_and_taken_back_keeps_its_first_prices():
    """QT Imaging was QTI, then QTIH over the counter, then QTI again."""
    away, back = date(2025, 1, 28), date(2026, 1, 28)
    events = said("QTI", ("QTIH", date(2025, 10, 27)), ("QTI", back))  # The first date is wrong
    trades = traded(
        ("QTI", START, date(2025, 1, 27)), ("QTIH", away, date(2026, 1, 27)), ("QTI", back, TODAY)
    )
    want = known(
        ("QTI", "QTI", None, away), ("QTI", "QTIH", away, back), ("QTI", "QTI", back, None)
    )
    assert spans(events, trades, {}).equals(want)


def test_a_second_listing_is_not_a_new_company():
    """Korsana registered again in December 2026. It had been public since 2019."""
    events = said("KRSA", ("KRSA", date(2026, 12, 8)))
    trades = traded(("KRSA", date(2026, 9, 9), TODAY))
    twice = {"KRSA": [date(2019, 4, 2), date(2026, 12, 4)]}
    assert spans(events, trades, twice).is_empty()


def test_listing_days_come_from_the_public_record():
    companies = [{"key": "cik:7", "ticker": "RNA"}, {"key": "finra:XX", "ticker": "XX"}]
    events = [{"cik": 7, "kind": kind, "date": day} for kind, day in (
        ("separated from its parent", "2026-02-26"), ("changed name", "2025-01-01"),
        ("listed", "2026-02-20"))]  # fmt: skip
    events.append({"cik": 9, "kind": "listed", "date": "2026-01-01"})
    assert listings(companies, events) == {"RNA": [date(2026, 2, 26), date(2026, 2, 20)]}


def test_who_to_ask_about():
    seen = traded(("FULL", START, TODAY), ("LATE", CHANGED, TODAY), ("SPUN", START, TODAY),
                  ("HOLE", START, CHANGED), ("HOLE", date(2025, 9, 2), TODAY),
                  )  # fmt: skip
    listings = {"SPUN": [date(2026, 2, 26)], "FULL": [date(2017, 5, 30)]}
    assert suspects(["FULL", "LATE", "SPUN", "HOLE", "NONE"], seen, listings) == [
        "LATE", "SPUN", "HOLE",
    ]  # fmt: skip


def test_a_new_ticker_is_asked_about_the_first_night_it_trades(tmp_path):
    for day, symbol in ((date(2026, 12, 21), "OLD"), (date(2026, 12, 22), "NEW")):
        frame = prices((symbol, day, 1.0), ("LLY", day, 800.0))
        write_partition(tmp_path, "prices/daily", day, frame, key="symbol")
    companies = [
        {"key": f"cik:{n}", "ticker": ticker, "address": address, "left_on": None}
        for n, (ticker, address) in enumerate((("NEW", "A5"), ("LLY", "A1"), ("OLD", None)))
    ]
    asked = []

    def ask(symbol):
        asked.append(symbol)
        return said(symbol, (symbol, CHANGED)).to_dicts()

    ask_about_new_tickers(tmp_path, companies, [], TODAY, ask)
    assert asked == ["NEW"]


def test_prices_join_across_a_ticker_change_and_others_are_left_alone():
    got = under_todays_ticker(
        prices(("AADI", date(2025, 3, 18), 2.0), ("WHWK", CHANGED, 2.1), ("LLY", CHANGED, 800.0)),
        AADI_THEN_WHWK,
    )
    assert got.sort("symbol", "period").rows() == [
        ("LLY", CHANGED, 800.0), ("WHWK", date(2025, 3, 18), 2.0), ("WHWK", CHANGED, 2.1),
    ]  # fmt: skip


def test_a_reused_ticker_never_brings_another_companys_prices():
    got = under_todays_ticker(
        prices(("RNA", date(2026, 2, 20), 72.0), ("RNA", date(2026, 3, 2), 14.0)),
        known(("RNA", "RNA", date(2026, 3, 2), None)),
    )
    assert got["close"].to_list() == [14.0]


def test_a_split_after_the_change_reaches_the_prices_before_it():
    splits = pl.DataFrame({
        "id": ["s"], "symbol": ["WHWK"], "effective_on": [date(2026, 7, 1)], "split_from": [10.0],
        "split_to": [1.0], "known_at": [datetime(2026, 7, 1, 4, tzinfo=UTC)],
    })  # fmt: skip
    joined = under_todays_ticker(prices(("AADI", date(2025, 3, 3), 0.5)), AADI_THEN_WHWK)
    changed = under_todays_ticker(splits, AADI_THEN_WHWK, day="effective_on")
    assert adjusted(joined, changed, NOW)["close"].to_list() == [5.0]


def test_a_split_on_the_day_of_the_change_counts_once_under_either_ticker():
    splits = pl.DataFrame({
        "id": ["a", "b"], "symbol": ["AADI", "WHWK"], "effective_on": [CHANGED, CHANGED],
        "split_from": [10.0, 10.0], "split_to": [1.0, 1.0],
    })  # fmt: skip
    for given in (splits, splits.head(1), splits.tail(1)):
        got = under_todays_ticker(given, AADI_THEN_WHWK, day="effective_on")
        assert got["symbol"].to_list() == ["WHWK"]


def test_collecting_asks_once_each_and_keeps_what_it_has_when_stopped(tmp_path):
    asked = []

    def ask(symbol):
        if symbol == "STOP":
            raise KeyboardInterrupt
        asked.append(symbol)
        if symbol == "BAD":
            raise BadPayload("not an answer")
        return said(symbol, (symbol, CHANGED)).to_dicts()

    with pytest.raises(KeyboardInterrupt):
        collect(["AAA", "STOP"], tmp_path, date(2026, 12, 24), ask)
    line = collect(["AAA", "BBB", "BAD"], tmp_path, date(2026, 12, 25), ask)
    assert asked == ["AAA", "BBB", "BAD"]
    assert sorted(read_dataset(tmp_path, DATASET)["symbol"]) == ["AAA", "BBB"]
    assert "1 failed" in line
