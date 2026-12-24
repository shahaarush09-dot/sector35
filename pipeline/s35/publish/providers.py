"""One switch per data provider, in config/providers.json. Off means nothing from it is public.

The nightly job, the publish check and the quick republish all use the same rules, so a pulled
source can't come back through an old copy.
"""

import json
import re
from collections.abc import Mapping
from collections.abc import Set as AbstractSet
from pathlib import Path
from typing import Any

CONFIG = Path(__file__).resolve().parents[3] / "config" / "providers.json"
Rows = list[dict[str, Any]]

# Every public table, and the providers it can't exist without.
NEEDS: dict[str, frozenset[str]] = {
    "treasury_real_yields": frozenset({"treasury"}),
    "health_rules": frozenset({"federal_register"}),
    "companies": frozenset({"sec"}),
    "figures": frozenset({"sec"}),
    "events": frozenset({"sec"}),
    # These two mix sources, so each row is judged on its own.
    "gaps": frozenset(),
    "coverage": frozenset(),
}
# How a placement reason quotes a source.
REASONS = {
    "openfda": re.compile(r"\bFDA\b|drug approvals"),
    "clinicaltrials": re.compile(r"\bdrug trials\b"),
}


def load_switches(path: Path = CONFIG) -> dict[str, dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))


def switched_off(switches: Mapping[str, Mapping[str, Any]]) -> set[str]:
    """Anything but a plain true is off, so a typo hides a source and never shows one."""
    return {name for name, row in switches.items() if row.get("public") is not True}


def releases(switches: Mapping[str, Mapping[str, Any]]) -> list[tuple[str, bool]]:
    """Each GitHub release made of a provider's data, and whether it may be public."""
    off = switched_off(switches)
    return [
        (tag, name not in off) for name, row in switches.items() for tag in row.get("releases", [])
    ]


def _company(row: dict[str, Any], off: AbstractSet[str]) -> dict[str, Any] | None:
    pulled = [pattern for provider, pattern in REASONS.items() if provider in off]
    row = row | {"reasons": [r for r in row["reasons"] if not any(p.search(r) for p in pulled)]}
    if "finra" not in off:
        return row
    theirs = set(row["finra_tickers"])
    if row["ticker"] in theirs or row["key"].startswith("name:"):
        return None
    return row | {
        "other_tickers": [t for t in row["other_tickers"] if t not in theirs],
        "exchange": None if row["finra_exchange"] else row["exchange"],
        "adr": None,  # Read from FINRA's titles
        "finra_tickers": [],
        "finra_exchange": False,
    }


def without(table: str, rows: Rows, off: AbstractSet[str]) -> Rows:
    """The rows that may still be public. Doesn't change the ones passed in."""
    if NEEDS[table] & off:
        return []
    if table == "companies" and off:
        return [kept for row in rows if (kept := _company(row, off))]
    if table in ("gaps", "coverage"):
        return [
            row
            for row in rows
            if ("sec" if row["found_in"].startswith("fund") else "clinicaltrials") not in off
        ]
    return rows


if __name__ == "__main__":
    # For the republish workflow: one release a line, with whether it may be public.
    for tag, public in releases(load_switches()):
        print(tag, str(public).lower())
