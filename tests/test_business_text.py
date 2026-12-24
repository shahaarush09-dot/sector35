import json
from datetime import date

import httpx
import polars as pl

from s35.http import SourceClient
from s35.sources.business import (
    business_section,
    collect,
    exhibit_choices,
    reading_order,
    to_text,
    usable,
)


def page(*parts):
    return "<html><body>" + "".join(f"<p>{part}</p>" for part in parts) + "</body></html>"


LONG = "We develop heart valves. " * 200


def test_text_drops_hidden_data_and_styles():
    raw = "<ix:header><b>hidden</b></ix:header><style>p{}</style><p>We&nbsp;make</p><p>A&amp;B</p>"
    assert to_text(raw) == "We make\nA&B"


def test_takes_the_real_section_and_not_the_table_of_contents():
    raw = page(
        "Item 1. Business", "4", "Item 1A. Risk Factors", "20",
        "ITEM 1.", "BUSINESS", LONG, "Item 1A. Risk Factors", "We may fail.",
    )  # fmt: skip
    text, how = business_section(raw, "10-K")
    assert how == "business section"
    assert "heart valves" in text
    assert "We may fail" not in text


def test_foreign_annual_report_uses_item_four():
    raw = page(
        "Item 4. Information on the Company", LONG, "Item 4A. Unresolved Staff Comments", "x"
    )
    text, how = business_section(raw, "20-F")
    assert (how, "heart valves" in text) == ("business section", True)


def test_prospectus_uses_the_business_heading():
    raw = page("Business", "77", "Management", "90", "BUSINESS", LONG, "MANAGEMENT", "Our board")
    text, how = business_section(raw, "S-1")
    assert (how, "Our board" in text) == ("business section", False)


def test_says_so_when_it_has_to_fall_back_to_the_whole_filing():
    text, how = business_section(page(LONG), "10-K")
    assert how == "whole filing"
    assert "heart valves" in text


def test_canadian_reports_keep_the_business_in_an_exhibit():
    files = {
        "d40f.htm": 90, "dex991.htm": 50, "dex231.htm": 5, "aif2025.htm": 40, "chart.jpg": 999,
        "ex99-2.htm": 30, "tmbexd4.htm": 700, "R12.htm": 800, "consent.htm": 4,
    }  # fmt: skip
    first = ["aif2025.htm", "dex991.htm", "ex99-2.htm"]
    assert exhibit_choices(files, "d40f.htm") == [*first, "tmbexd4.htm", "dex231.htm"]


def test_a_cover_page_or_a_fee_table_is_not_a_description():
    assert not usable("Amount of Registration Fee Carry Forward " * 40, "whole filing")
    assert not usable("COMMISSION FILE NUMBER: 001-43107 " * 400, "whole filing")
    assert usable(LONG, "business section")
    assert usable(LONG * 10, "whole filing")


def test_a_shell_companys_report_does_not_describe_the_business_it_bought():
    shell = "We must complete our initial business combination within 24 months. " * 60
    assert not usable(shell, "business section")


def test_prospectus_skips_the_business_line_inside_the_risk_factors():
    risk = "The authorities may take a contrary position. " * 200
    raw = page("Business", risk, "BUSINESS", "Overview", LONG, "Management", "Our board")
    text, _ = business_section(raw, "424B4")
    assert text.startswith("Overview")
    assert "contrary position" not in text


def test_uses_the_backup_filing_when_the_first_is_only_a_shell(tmp_path):
    shell = page("Item 1. Business", "Our initial business combination. " * 100, "Item 2. Property")
    pages = {"/k.htm": shell, "/s1.htm": page("Business", "Overview", LONG, "Management")}
    seen = []

    def handler(request):
        seen.append(request.url.path)
        return httpx.Response(200, text=pages[request.url.path])

    client = SourceClient("t", 0, transport=httpx.MockTransport(handler), sleep=lambda _: None)
    row = {
        "cik": 7, "annual_form": "10-K", "annual_url": "https://x/k.htm",
        "annual_filed": date(2026, 3, 1), "backup_form": "S-1",
        "backup_url": "https://x/s1.htm", "backup_filed": date(2026, 8, 1),
    }  # fmt: skip
    assert collect([row], tmp_path, client)["new"] == 1
    saved = json.loads((tmp_path / "7.json").read_text("utf-8"))
    assert (saved["url"], saved["form"], saved["filed"]) == (
        "https://x/s1.htm",
        "S-1",
        "2026-08-01",
    )
    assert "heart valves" in saved["text"]
    assert collect([row], tmp_path, client)["kept"] == 1
    assert len(seen) == 2


def test_reads_likely_healthcare_first_and_skips_companies_with_no_report():
    filers = pl.DataFrame(
        {
            "cik": [1, 2, 3, 4],
            "sic": ["3312", "6798", "2834", "2834"],
            "annual_url": ["a", "b", "c", None],
        }
    )
    assert [row["cik"] for row in reading_order(filers, {3, 4})] == [3, 2, 1]


def test_a_long_canadian_cover_is_still_a_cover():
    cover = "Commission File Number 001-40712. Disclosure controls were effective. " * 700
    assert 40_000 < len(cover) < 60_000
    assert not usable(cover, "whole filing", "40-F")
    assert usable(cover, "whole filing", "10-K")
    assert usable(cover * 3, "whole filing", "40-F")  # The information form itself
