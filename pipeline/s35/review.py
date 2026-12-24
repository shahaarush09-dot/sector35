"""Lists the companies whose subsector still needs a check, from the published company list.
`npm run data:pull` runs it. By hand: python -m s35.review"""

import argparse
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

CONFIG = Path(__file__).parents[2] / "config"
REVIEW = CONFIG / "review.json"


def read_answers(path: Path) -> dict[str, Any]:
    body = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return {key: value for key, value in body.items() if not key.startswith("_")}


def checked_by(answer: Mapping[str, Any] | None, address: str | None) -> str | None:
    """Who checked this subsector. A correction always holds, because it beats the rules. An answer
    of "right" holds only until the rules move the company somewhere else."""
    if answer is None:
        return None
    corrected = answer["answer"] != answer["shown"]
    return answer["by"] if corrected or answer["answer"] == address else None


def build_queue(
    companies: list[dict[str, Any]],
    sizes: Mapping[str, float],
    suggestions: Mapping[str, dict[str, str | None]],
    answers: Mapping[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    here = [row for row in companies if not row["left_on"]]
    first = {row["key"]: row["first_seen"] or "" for row in here}
    rows = []
    for row in here:
        key, answer = row["key"], answers.get(row["key"])
        lost = row["status"] == "no subsector yet"
        if not (answer or lost or row["address"]):
            continue
        done = checked_by(answer, row["address"])
        rows.append(
            {
                "key": key,
                "name": row["name"],
                "ticker": row["ticker"],
                # What was on the page when it was checked. A correction isn't the rules' answer.
                "address": answer["shown"] if answer and done else row["address"],
                "confidence": row["status"],
                "reasons": row["reasons"],
                "runner_up": row["runner_up"],
                "filing_url": row["filing_url"],
                "random": bool(answer and answer["random"]),
                "suggestion": suggestions.get(key) if lost else None,
            }
        )
    rows.sort(key=lambda r: (-sizes.get(r["key"], 0), r["name"]))
    rows.sort(key=lambda r: first[r["key"]], reverse=True)
    rows.sort(key=lambda r: (r["address"] is not None, r["suggestion"] is None))
    return rows


def _table(public: Path, name: str) -> list[dict[str, Any]]:
    body = json.loads((public / f"v0/sources/{name}.json").read_text(encoding="utf-8"))
    return body["rows"]


def _sizes(public: Path) -> dict[str, float]:
    """Only decides the order, so the larger of public float and revenue will do."""
    sizes: dict[str, float] = {}
    for row in _table(public, "figures"):
        if row["metric"] in ("public_float", "revenue") and row["unit"] == "USD" and row["value"]:
            key = f"cik:{row['cik']}"
            sizes[key] = max(row["value"], sizes.get(key, 0))
    return sizes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public", type=Path, default=Path("data/public"))
    parser.add_argument("--out", type=Path, default=Path("data/review/queue.json"))
    args = parser.parse_args()
    companies = _table(args.public, "companies")
    answers = read_answers(REVIEW)
    rows = build_queue(
        companies, _sizes(args.public), read_answers(CONFIG / "suggestions.json"), answers
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    now = {row["key"]: row["address"] for row in companies}
    waiting = sum(checked_by(answers.get(r["key"]), now[r["key"]]) is None for r in rows)
    print(f"{waiting} waiting for a check, {len(rows) - waiting:,} checked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
