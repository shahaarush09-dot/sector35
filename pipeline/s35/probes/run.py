"""Tests every source live. `--write` also refreshes the table in docs/decisions/sources.md."""

import argparse
from collections import Counter
from pathlib import Path

from s35.probes.base import ProbeResult, run_all
from s35.probes.catalog import all_probes
from s35.settings import load_settings

REPORT = Path(__file__).resolve().parents[3] / "docs" / "decisions" / "sources.md"
START = "<!-- probe results: written by s35.probes.run, do not edit by hand -->"
END = "<!-- end probe results -->"


def render(results: list[ProbeResult]) -> str:
    def cell(value: object) -> str:
        return "not known" if value is None else str(value).replace("|", "\\|")

    lines = [
        f"Last tested {max(r.tested_on for r in results)}.",
        "",
        "| Source | Verdict | Newest data | Count | What the test showed | Terms |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        rows = None if r.rows is None else f"{r.rows:,}"
        cells = (r.source, r.verdict, r.as_of, rows, r.note)
        lines.append(f"| {' | '.join(map(cell, cells))} | [terms]({r.terms_url}) |")
    return "\n".join(lines)


def replace_block(page: str, table: str) -> str:
    if START not in page or END not in page:
        raise ValueError("the report page has lost its markers")
    before, rest = page.split(START, 1)
    after = rest.split(END, 1)[1]
    return f"{before}{START}\n{table}\n{END}{after}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="update docs/decisions/sources.md")
    args = parser.parse_args()

    results = run_all(all_probes(), load_settings(), deadline_s=75)
    for r in results:
        print(f"{r.verdict:9} {r.source:40} {r.as_of or '-':32} {r.rows or 0:>9,}  {r.note}")
    print(dict(Counter(r.verdict for r in results)))
    if args.write:
        page = replace_block(REPORT.read_text(encoding="utf-8"), render(results))
        REPORT.write_text(page, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
