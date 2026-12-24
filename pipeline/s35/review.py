"""Makes the list of subsectors for Aarush to check by hand. Run: python -m s35.review"""

import argparse
import hashlib
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import polars as pl

LARGEST, RANDOM = 300, 100
CONFIG = Path(__file__).parents[2] / "config"


def _draw(key: str) -> str:
    """A fixed lottery number for each company, so the sample can't be picked or reshuffled."""
    return hashlib.sha256(f"sector35 review {key}".encode()).hexdigest()


def _answers(path: Path) -> dict[str, Any]:
    body = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return {key: value for key, value in body.items() if not key.startswith("_")}


def build_queue(
    placed: list[dict[str, Any]],
    sizes: Mapping[str, float],
    suggestions: Mapping[str, dict[str, str | None]],
    answers: Mapping[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    # What was on the page when he answered. His own correction must not count as our answer.
    shown = {row["key"]: row["address"] for row in placed} | {
        key: answer["shown"] for key, answer in answers.items()
    }
    lost = {
        row["key"]
        for row in placed
        if shown[row["key"]] is None
        and row["found_by"] != "review"
        and row["confidence"] not in ("not healthcare", "exposure only")
    }
    ours = [row["key"] for row in placed if shown[row["key"]]]
    sampled = {key for key, answer in answers.items() if answer["random"]}
    for key in sorted(ours, key=_draw):
        if len(sampled) >= RANDOM:
            break
        sampled.add(key)
    largest = set(sorted((k for k in ours if k in sizes), key=lambda k: -sizes[k])[:LARGEST])
    keep = lost | sampled | largest | set(answers)
    rows = [
        {
            "key": row["key"],
            "name": row["name"],
            "ticker": row["primary"],
            "address": shown[row["key"]],
            "confidence": row["confidence"],
            "reasons": row["reasons"],
            "runner_up": row["runner_up"],
            "filing_url": row["source_url"],
            "random": row["key"] in sampled,
            "largest": row["key"] in largest,
            "suggestion": suggestions.get(row["key"]) if row["key"] in lost else None,
        }
        for row in placed
        if row["key"] in keep
    ]
    return sorted(
        rows,
        key=lambda r: (
            r["key"] not in lost,
            r["suggestion"] is None,
            not r["random"],
            -sizes.get(r["key"], 0),
            r["name"],
        ),
    )


def _sizes(universe: Path, placed: list[dict[str, Any]]) -> dict[str, float]:
    """Only used to pick the 300 to check, so the larger of float and revenue will do."""
    sizes = {row["key"]: row["revenue"] for row in placed if row["revenue"]}
    figures = pl.read_parquet(universe / "figures.parquet").filter(
        pl.col("metric").is_in(["public_float", "revenue"]), pl.col("unit") == "USD"
    )
    for cik, value in figures.select("cik", "value").iter_rows():
        sizes[f"cik:{cik}"] = max(value, sizes.get(f"cik:{cik}", 0))
    return sizes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--universe", type=Path, default=Path("data/universe"))
    parser.add_argument("--out", type=Path, default=Path("data/review/queue.json"))
    args = parser.parse_args()
    placed = pl.read_parquet(args.universe / "placements.parquet").to_dicts()
    rows = build_queue(
        placed,
        _sizes(args.universe, placed),
        _answers(CONFIG / "suggestions.json"),
        _answers(CONFIG / "review.json"),
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    none = sum(row["address"] is None for row in rows)
    print(f"{len(rows)} to check: {none} with no subsector, {RANDOM} random, {LARGEST} largest")
    return 0


if __name__ == "__main__":
    sys.exit(main())
