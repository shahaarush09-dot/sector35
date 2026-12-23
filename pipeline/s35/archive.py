"""Append-only, dated Parquet. A stored day is never rewritten."""

import os
from datetime import date
from pathlib import Path
from typing import Literal

import polars as pl

# Fetching the same thing twice gives a new time but not new information.
VOLATILE = ["fetched_at"]


class PartitionConflict(Exception):
    """A day is already stored with different content. Someone has to look."""


def _folder(root: Path, dataset: str, day: date) -> Path:
    return root / dataset / f"date={day.isoformat()}"


def partition_days(root: Path, dataset: str) -> set[date]:
    return {
        date.fromisoformat(path.parent.name.removeprefix("date="))
        for path in (root / dataset).glob("date=*/part.parquet")
    }


def read_dataset(root: Path, dataset: str) -> pl.DataFrame | None:
    paths = sorted((root / dataset).glob("date=*/part.parquet"))
    return pl.concat([pl.read_parquet(path) for path in paths]) if paths else None


def write_partition(
    root: Path, dataset: str, day: date, frame: pl.DataFrame, *, key: str
) -> Literal["written", "unchanged"]:
    label = f"{dataset} {day.isoformat()}"
    if frame.is_empty():
        raise ValueError(f"empty data for {label}")
    if frame[key].n_unique() != frame.height:
        raise ValueError(f"duplicate {key} in {label}")
    frame = frame.sort(key)
    folder = _folder(root, dataset, day)
    target = folder / "part.parquet"
    if target.exists():
        stored = pl.read_parquet(target).drop(VOLATILE, strict=False)
        if stored.equals(frame.drop(VOLATILE, strict=False)):
            return "unchanged"
        raise PartitionConflict(f"{label} is already stored with different content")

    folder.mkdir(parents=True, exist_ok=True)
    temp = folder / "part.tmp"
    try:
        with temp.open("wb") as file:
            frame.write_parquet(file, compression="zstd")
            file.flush()
            os.fsync(file.fileno())
        temp.replace(target)
    except BaseException:
        temp.unlink(missing_ok=True)
        folder.rmdir()
        raise
    return "written"
