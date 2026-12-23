import json
from datetime import UTC, date, datetime

import polars as pl
import pytest

from s35.archive import write_partition
from s35.owner_export import NoPrices, export_closes


def store(root, day, close):
    frame = pl.DataFrame(
        {
            "symbol": ["XLV", "BAD"],
            "close": [close, None],
            "source": ["Massive"] * 2,
            "fetched_at": [datetime(2026, 12, 23, tzinfo=UTC)] * 2,
        }
    )
    write_partition(root, "prices/daily", day, frame, key="symbol")


def test_exports_only_the_newest_session_and_leaves_out_missing_prices(tmp_path):
    store(tmp_path, date(2026, 12, 21), 1.0)
    store(tmp_path, date(2026, 12, 22), 2.0)
    export_closes(tmp_path, tmp_path / "out")
    got = json.loads((tmp_path / "out/closes.json").read_text("utf-8"))
    assert got == {
        "date": "2026-12-22",
        "closed_at": "2026-12-22T21:00:00Z",
        "source": "Massive",
        "closes": {"XLV": 2.0},
    }


def test_a_half_day_carries_its_real_closing_time(tmp_path):
    store(tmp_path, date(2026, 12, 24), 2.0)
    export_closes(tmp_path, tmp_path / "out")
    got = json.loads((tmp_path / "out/closes.json").read_text("utf-8"))
    assert got["closed_at"] == "2026-12-24T18:00:00Z"


def test_an_empty_archive_says_so(tmp_path):
    with pytest.raises(NoPrices):
        export_closes(tmp_path, tmp_path / "out")
