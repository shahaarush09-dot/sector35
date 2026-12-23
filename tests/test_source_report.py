from datetime import date

import pytest

from s35.probes.base import ProbeResult
from s35.probes.run import END, START, render, replace_block


def result(**changes):
    base = {
        "source": "BLS",
        "verdict": "working",
        "as_of": "2026-M11",
        "rows": 23,
        "terms_url": "https://x.test/terms",
        "tested_on": date(2026, 12, 23),
        "note": "a | b",
    }
    return ProbeResult(**{**base, **changes})


def test_row_links_terms_and_escapes_pipes():
    table = render([result()])
    assert "| BLS | working | 2026-M11 | 23 | a \\| b | [terms](https://x.test/terms) |" in table


def test_missing_values_say_so():
    assert "| untested | not known | not known |" in render(
        [result(verdict="untested", as_of=None, rows=None)]
    )


def test_replace_block_keeps_the_hand_written_parts():
    page = f"# Title\n\n{START}\nold\n{END}\n\nHand-written.\n"
    assert replace_block(page, "new") == f"# Title\n\n{START}\nnew\n{END}\n\nHand-written.\n"


def test_replace_block_refuses_a_page_without_markers():
    with pytest.raises(ValueError, match="markers"):
        replace_block("# Title", "new")
