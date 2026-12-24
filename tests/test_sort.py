import json
import zipfile
from pathlib import Path

import httpx
import polars as pl
import pytest

from s35.http import SourceClient
from s35.universe.gather import Company
from s35.universe.place import Placement
from s35.universe.sort import (
    REVENUE_TAGS,
    annual_totals,
    belongs,
    candidates,
    device_owners,
    drug_filings,
    fda_records,
    per_company,
)

ACME = Company("Acme Bio Inc", 1, "ACME", ("ACME",), "Nasdaq")
BOLT = Company("Bolt Realty Trust", 2, "BOLT", ("BOLT",), "NYSE")


def test_drug_filings_split_into_brand_and_generic():
    raw = {"ACME BIO": {"NDA1": 1, "BLA2": 1, "ANDA3": 1, "ANDA4": 1}}
    assert drug_filings(raw) == {"ACME BIO": {"brands": 2, "generics": 2}}


def test_records_from_every_spelling_add_up():
    raw = {"Acme Bio": {"Dental": 2}, "ACME BIO INC": {"Dental": 1, "Radiology": 1}}
    assert per_company(raw, [ACME, BOLT], {}, set()) == {ACME: {"Dental": 3, "Radiology": 1}}


def test_shortened_name_counts_only_for_a_known_healthcare_company():
    raw = {"ACME": {"Dental": 2}}
    assert per_company(raw, [ACME], {}, set()) == {}
    longer = Company("Acmebolt Pharma Inc", 1, "ACME", ("ACME",), "Nasdaq")
    raw = {"ACMEBOLT": {"Dental": 2}}
    assert per_company(raw, [longer], {}, {longer}) == {longer: {"Dental": 2}}


def test_business_text_finds_healthcare_whatever_the_code_says():
    found = pl.DataFrame({"key": ["cik:1"], "status": ["confirmed"]})
    everyone = [ACME, BOLT, Company("Steel Co", 3, "STL", ("STL",), "NYSE")]
    density = {1: 60.0, 2: 25.0, 3: 0.5}
    got = {c.name: how for c, how in candidates(everyone, found, density, 12)}
    assert got == {"Acme Bio Inc": "confirmed", "Bolt Realty Trust": "business text"}
    grower = {c.name for c, _ in candidates(everyone, found, density, 12, growers={3})}
    assert "Steel Co" in grower


def test_revenue_takes_the_newest_year_and_the_largest_total():
    def handler(request):
        path = request.url.path
        if "CY2025" in path and "/Revenues/" in path:
            return httpx.Response(200, json={"data": [{"cik": 1, "val": 5, "accn": "a"}]})
        if "CY2025" in path and "ExcludingAssessedTax" in path:
            return httpx.Response(200, json={"data": [{"cik": 1, "val": 3, "accn": "a"}]})
        if "CY2024" in path and "/Revenues/" in path:
            rows = [{"cik": 1, "val": 9, "accn": "b"}, {"cik": 2, "val": 7, "accn": "c"}]
            return httpx.Response(200, json={"data": rows})
        return httpx.Response(404)

    client = SourceClient("t", 0, transport=httpx.MockTransport(handler), sleep=lambda _: None)
    assert annual_totals(client, REVENUE_TAGS, 2025) == {1: (5, 2025), 2: (7, 2024)}


def test_answer_key_uses_real_addresses():
    key = json.loads(Path("tests/placement_examples.json").read_text("utf-8"))["expected"]
    names = json.loads(Path("config/placement_rules.json").read_text("utf-8"))["names"]
    # Cannabis was added after the key was written, so the key has no blind example of it.
    assert set(key.values()) == set(names) - {"G4"}


def test_fda_records_are_reused_until_the_file_changes(tmp_path):
    def save(name, rows):
        with zipfile.ZipFile(tmp_path / f"fda-{name}.zip", "w") as z:
            z.writestr("f.json", json.dumps({"results": rows}, indent=2))

    device = {"applicant": "Acme", "advisory_committee_description": "Dental"}
    save("510k", [device])
    save("pma", [device])
    save("drugs", [{"sponsor_name": "Acme", "application_number": "NDA1"}])
    first = fda_records(tmp_path)
    assert first["510k"] == {"Acme": {"Dental": 1}}
    assert first["drugs"] == {"Acme": {"NDA1": 1}}
    assert fda_records(tmp_path) == first
    save("510k", [device, device])
    assert fda_records(tmp_path)["510k"] == {"Acme": {"Dental": 2}}


def test_a_subsidiarys_devices_do_not_turn_a_drugmaker_or_clinic_into_a_device_company():
    owned = {"dental arm": 1, "scanner arm": 2, "stent arm": 3, "unknown arm": 4}
    sics = {1: "2834", 2: "8071", 3: "3841", 4: None}
    assert device_owners(owned, sics) == {"stent arm": 3}


@pytest.mark.parametrize(
    ("how", "address", "confidence", "expected"),
    [
        ("business text", None, "not healthcare", False),
        ("business text", None, "corrected", True),
        ("business text", None, "exposure only", True),
        ("business text", "A5", "review", True),
        ("confirmed", None, "not healthcare", True),
    ],
)
def test_a_company_taken_out_by_hand_stays_listed_with_its_reason(
    how, address, confidence, expected
):
    """Afya, a medical school, would otherwise vanish without a word."""
    assert belongs(how, Placement(address, confidence, ("why",))) is expected
