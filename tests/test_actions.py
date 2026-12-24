from datetime import UTC, date, datetime

import httpx
import polars as pl
import pytest

from s35.actions import SPLITS, adjusted, share_factor, store_new
from s35.archive import partition_days, read_dataset
from s35.http import BadPayload, SourceClient
from s35.sources.massive import dividends, splits

NIGHT = datetime(2026, 12, 24, 6, tzinfo=UTC)
DEC_23 = datetime(2026, 12, 23, tzinfo=UTC)
COUNTED = date(2026, 10, 30)


def split(day, known, to=2, frm=1, symbol="ACME", id_="s1"):
    return {
        "id": id_, "symbol": symbol, "effective_on": day, "split_from": float(frm),
        "split_to": float(to), "source": "Massive", "source_url": "https://api.massive.com/x",
        "period": day, "known_at": known, "fetched_at": known,
    }  # fmt: skip


def table(*rows):
    return pl.DataFrame(list(rows), schema=SPLITS)


PRICES = pl.DataFrame(
    {
        "symbol": ["ACME", "ACME", "OTHR"],
        "period": [date(2026, 12, 21), date(2026, 12, 22), date(2026, 12, 21)],
        "close": [100.0, 50.0, 7.0],
        "volume": [10.0, 20.0, 5.0],
    }
)
DEC_22 = split(date(2026, 12, 22), datetime(2026, 12, 15, tzinfo=UTC))


def test_split_adjusts_on_read_and_never_in_storage():
    before = PRICES.clone()
    got = adjusted(PRICES, table(DEC_22), datetime(2026, 12, 23, tzinfo=UTC))
    assert got["close"].to_list() == [50.0, 50.0, 7.0]
    assert got["volume"].to_list() == [20.0, 20.0, 5.0]
    assert PRICES.equals(before)


def test_a_reverse_split_raises_older_prices():
    reverse = split(date(2026, 12, 22), datetime(2026, 12, 1, tzinfo=UTC), to=1, frm=10)
    got = adjusted(PRICES, table(reverse), datetime(2026, 12, 23, tzinfo=UTC))
    assert got["close"].to_list() == [1000.0, 50.0, 7.0]


def test_a_split_is_not_used_before_it_was_announced():
    """And one that is announced but hasn't happened yet doesn't change today's prices."""
    late = split(date(2026, 12, 22), datetime(2026, 12, 23, 12, tzinfo=UTC))
    assert adjusted(PRICES, table(late), datetime(2026, 12, 23, tzinfo=UTC)).equals(PRICES)
    planned = split(date(2027, 1, 5), datetime(2026, 12, 1, tzinfo=UTC))
    assert adjusted(PRICES, table(planned), datetime(2026, 12, 23, tzinfo=UTC)).equals(PRICES)


def test_two_splits_multiply_and_the_newest_version_of_each_wins():
    first = split(date(2026, 12, 22), datetime(2026, 12, 1, tzinfo=UTC), to=3)
    fixed = split(date(2026, 12, 22), datetime(2026, 12, 2, tzinfo=UTC), to=2)
    second = split(date(2026, 12, 23), datetime(2026, 12, 3, tzinfo=UTC), to=5, id_="s2")
    got = adjusted(PRICES, table(first, fixed, second), datetime(2026, 12, 24, tzinfo=UTC))
    assert got["close"].to_list() == [10.0, 10.0, 7.0]


def test_a_share_count_moves_forward_through_a_split():
    got = share_factor(
        table(DEC_22), "ACME", date(2026, 10, 30), datetime(2026, 12, 23, tzinfo=UTC)
    )
    assert got == 2
    after = share_factor(
        table(DEC_22), "ACME", date(2026, 12, 22), datetime(2026, 12, 23, tzinfo=UTC)
    )
    assert after == 1


def test_only_new_or_changed_actions_are_stored(tmp_path):
    day = date(2026, 12, 24)
    assert store_new(tmp_path, "actions/splits", day, table(DEC_22)) == 1
    assert store_new(tmp_path, "actions/splits", date(2026, 12, 25), table(DEC_22)) == 0
    moved = DEC_22 | {"effective_on": date(2026, 12, 29), "known_at": NIGHT, "fetched_at": NIGHT}
    assert store_new(tmp_path, "actions/splits", date(2026, 12, 26), table(moved)) == 1
    assert partition_days(tmp_path, "actions/splits") == {day, date(2026, 12, 26)}
    assert read_dataset(tmp_path, "actions/splits").height == 2  # Both versions kept


def client(pages):
    asked = []

    def answer(request):
        asked.append(request.url)
        return httpx.Response(200, json=pages[len(asked) - 1])

    return SourceClient("massive", 0, transport=httpx.MockTransport(answer)), asked


ROW = {"id": "E1", "ticker": "ACME", "execution_date": "2026-12-22", "split_from": 1, "split_to": 2}


def test_reads_every_page_without_following_the_link_it_was_given():
    """The next link comes from outside. Our key goes only to the address we chose."""
    evil = "https://evil.example/v3/reference/splits?cursor=abc"
    http, asked = client([{"results": [ROW], "next_url": evil}, {"results": [ROW | {"id": "E2"}]}])
    got = splits(date(2026, 12, 1), date(2027, 1, 1), http, "k" * 10)
    assert got["id"].to_list() == ["E1", "E2"]
    assert {url.host for url in asked} == {"api.massive.com"}
    assert asked[1].params["cursor"] == "abc"
    assert not any("k" * 10 in url for url in got["source_url"])


def test_a_past_split_was_known_by_the_morning_it_took_effect():
    """The source has no announcement date. The day it happened is the latest it became public."""
    http, _ = client([{"results": [ROW, ROW | {"id": "E2", "execution_date": "2099-01-05"}]}])
    past, future = splits(date(2026, 12, 1), date(2099, 2, 1), http, "key").to_dicts()
    assert past["known_at"] == datetime(2026, 12, 22, 5, tzinfo=UTC)
    assert future["known_at"] == future["fetched_at"]


def test_dividends_keep_their_currency():
    row = {"id": "D1", "ticker": "ACME", "ex_dividend_date": "2026-12-22", "cash_amount": 0.5,
           "currency": "CAD", "dividend_type": "CD", "pay_date": None, "frequency": 4,
           "record_date": "2026-12-22"}  # fmt: skip
    http, _ = client([{"results": [row]}])
    [got] = dividends(date(2026, 12, 1), date(2027, 1, 1), http, "key").to_dicts()
    assert (got["amount"], got["currency"], got["pay_date"]) == (0.5, "CAD", None)


def test_a_split_with_no_ratio_is_an_error():
    http, _ = client([{"results": [ROW | {"split_to": 0}]}])
    with pytest.raises(BadPayload, match="ratio"):
        splits(date(2026, 12, 1), date(2027, 1, 1), http, "key")
