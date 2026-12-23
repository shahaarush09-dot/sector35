from datetime import UTC, date, datetime

import polars as pl
import pytest

from s35.archive import PartitionConflict, partition_days, read_dataset, write_partition

DAY = date(2026, 12, 22)


def frame(value=1.0, at=datetime(2026, 12, 23, tzinfo=UTC), order=("A", "B")):
    return pl.DataFrame({"symbol": list(order), "n": [value] * 2, "fetched_at": [at] * 2})


def test_first_write_lands_in_a_dated_folder(tmp_path):
    assert write_partition(tmp_path, "x/daily", DAY, frame(), key="symbol") == "written"
    assert (tmp_path / "x/daily/date=2026-12-22/part.parquet").is_file()
    assert partition_days(tmp_path, "x/daily") == {DAY}


def test_same_day_twice_is_unchanged(tmp_path):
    write_partition(tmp_path, "x", DAY, frame(), key="symbol")
    path = tmp_path / "x/date=2026-12-22/part.parquet"
    before = path.read_bytes()
    again = frame(at=datetime(2026, 12, 24, tzinfo=UTC), order=("B", "A"))
    assert write_partition(tmp_path, "x", DAY, again, key="symbol") == "unchanged"
    assert path.read_bytes() == before


def test_different_content_raises_conflict_and_keeps_the_original(tmp_path):
    write_partition(tmp_path, "x", DAY, frame(1.0), key="symbol")
    with pytest.raises(PartitionConflict) as err:
        write_partition(tmp_path, "x", DAY, frame(98.76), key="symbol")
    assert "98.76" not in str(err.value)
    assert read_dataset(tmp_path, "x")["n"].to_list() == [1.0, 1.0]


def test_interrupted_write_leaves_no_partial_file(tmp_path, monkeypatch):
    def broken(self, file, **_kwargs):
        file.write(b"PAR1 half")
        raise OSError("disk full")

    monkeypatch.setattr(pl.DataFrame, "write_parquet", broken)
    with pytest.raises(OSError, match="disk full"):
        write_partition(tmp_path, "x", DAY, frame(), key="symbol")
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []
    assert partition_days(tmp_path, "x") == set()


def test_empty_frame_and_duplicate_keys_are_refused(tmp_path):
    with pytest.raises(ValueError, match="empty"):
        write_partition(tmp_path, "x", DAY, frame().clear(), key="symbol")
    with pytest.raises(ValueError, match="duplicate"):
        write_partition(tmp_path, "x", DAY, frame(order=("A", "A")), key="symbol")


def test_reading_a_dataset_that_does_not_exist_yet_gives_none(tmp_path):
    assert read_dataset(tmp_path, "x") is None
