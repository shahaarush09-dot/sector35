import zipfile
from datetime import UTC, date, datetime

import polars as pl
import pytest

from s35.http import SourceFailed
from s35.sources.segments import (
    annual_splits,
    exposure,
    fetch_months,
    latest_splits,
    months_wanted,
)

SUB = "adsh\tcik\tname\tform\taccepted\n"
NUM = "adsh\ttag\tddate\tqtrs\tuom\tdimh\tvalue\tcoreg\n"
DIM = "dimhash\tsegments\n0x0\t\n"
REVENUE = "RevenueFromContractWithCustomerExcludingAssessedTax"


def notes(tmp_path, dims, rows, form="10-K", name="2026_02.zip", adsh="0000000001-26-000001"):
    path = tmp_path / name
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("sub.tsv", SUB + f"{adsh}\t1\tACME\t{form}\t2026-02-03 16:16:00.0\n")
        z.writestr("dim.tsv", DIM + "".join(f"{k}\t{v}\n" for k, v in dims.items()))
        lines = (f"{adsh}\t{REVENUE}\t{d}\t{q}\tUSD\t{h}\t{v}\t{c}\n" for d, q, h, v, c in rows)
        z.writestr("num.tsv", NUM + "".join(lines))
    return path


DIMS = {
    "0x1": "BusinessSegments=GlobalHealthcareAndLifeSciences;",
    "0x2": "BusinessSegments=WaterServices;ConsolidationItems=OperatingSegments;",
    "0x3": "BusinessSegments=WaterServices;Geographical=US;",
    "0x4": "BusinessSegments=WaterServices;",
}
ROWS = [
    ("20251231", 4, "0x0", 100, ""),
    ("20251231", 4, "0x1", 5, ""),
    ("20251231", 4, "0x2", 90, ""),
    ("20251231", 4, "0x4", 95, ""),
    ("20251231", 4, "0x3", 50, ""),  # A piece of a segment
    ("20251231", 1, "0x1", 2, ""),  # One quarter
    ("20241231", 4, "0x1", 4, ""),  # Last year
    ("20251231", 4, "0x1", 1, "SubCo"),  # A co-registrant's own figure
]


def test_reads_each_segment_once_for_the_newest_full_year(tmp_path):
    got = annual_splits(notes(tmp_path, DIMS, ROWS))
    split = dict(zip(got["segment"], got["value"], strict=True))
    # The version before internal sales are removed is the one that adds up to the total.
    assert split == {"GlobalHealthcareAndLifeSciences": 5, "WaterServices": 95}
    assert set(got["total"]) == {100}
    assert set(got["period_end"]) == {date(2025, 12, 31)}
    assert set(got["known_at"]) == {datetime(2026, 2, 3, 21, 16, tzinfo=UTC)}
    assert got["source_url"][0].endswith("/data/1/000000000126000001/")


def test_segments_that_do_not_add_up_are_left_out(tmp_path):
    rows = [*ROWS[:2], ("20251231", 4, "0x4", 40, "")]
    assert annual_splits(notes(tmp_path, DIMS, rows)).is_empty()


def test_products_are_used_when_there_are_no_segments(tmp_path):
    dims = {"0x1": "ProductOrService=Dental;", "0x2": "ProductOrService=Boats;"}
    got = annual_splits(
        notes(tmp_path, dims, [ROWS[0], *ROWS[1:3], ("20251231", 4, "0x2", 95, "")])
    )
    assert set(got["segment"]) == {"Dental", "Boats"}


def test_a_quarterly_report_is_not_an_annual_split(tmp_path):
    assert annual_splits(notes(tmp_path, DIMS, ROWS, form="10-Q")).is_empty()


def test_the_newest_report_wins(tmp_path):
    old = annual_splits(notes(tmp_path, DIMS, ROWS))
    new = old.with_columns(
        pl.col("known_at").dt.offset_by("1y"), accession=pl.lit("b"), value=pl.lit(1.0)
    )
    assert set(latest_splits([old, new])["accession"]) == {"b"}


@pytest.mark.parametrize(
    ("split", "share", "group"),
    [
        ({"GlobalHealthcareAndLifeSciences": 5, "WaterServices": 95}, 0.05, None),
        ({"InnovativeMedicine": 60, "MedTech": 34}, 1.0, "drug"),
        ({"MedSurgSegment": 64, "HealthInformation": 18, "DentalSolutions": 18}, 1.0, "C7"),
        ({"SpecialtyProductsDivision": 5, "ConsumerDomestic": 95}, None, None),
        ({"GlobalDistributionAndValueAddedServices": 83, "Technology": 17}, None, "G1"),
        ({"WesternEuropeanOperations": 22, "PowerAndVision": 20, "PlantHealth": 9}, None, None),
        ({"HealthfulSolutions": 35, "Texture": 65}, None, None),
        ({"ElectronicInstrumentsGroup": 66, "ElectromechanicalGroup": 34}, None, None),
        ({"AnimalHealth": 30, "Vaccines": 70}, 1.0, None),
    ],
)  # fmt: skip
def test_share_and_main_group_come_from_segment_names(split, share, group):
    got = exposure(split)
    assert got.share == (pytest.approx(share) if share is not None else None)
    assert got.group == group


def test_months_to_fetch_are_the_last_twelve_that_should_be_out():
    assert months_wanted(date(2026, 12, 24))[0] == "2026_11"
    assert months_wanted(date(2026, 12, 24))[-1] == "2025_12"
    assert months_wanted(date(2027, 1, 3))[0] == "2026_12"
    assert len(months_wanted(date(2027, 1, 3))) == 12


def test_a_month_already_read_is_not_fetched_again_and_a_late_one_is_not_a_failure(tmp_path):
    asked = []

    def fetch(month, path):
        asked.append(month)
        if month == "2026_11":
            raise SourceFailed("sec answered 404")
        notes(path.parent, DIMS, ROWS, name=path.name)

    first = fetch_months(tmp_path, date(2026, 12, 24), fetch)
    assert first == ["2026_11"]  # Not out yet
    assert len(asked) == 12
    assert not list(tmp_path.glob("*.zip"))  # The small result is kept, the big file isn't
    asked.clear()
    fetch_months(tmp_path, date(2026, 12, 24), fetch)
    assert asked == ["2026_11"]


def test_two_missing_months_mean_something_is_wrong(tmp_path):
    def fetch(month, path):
        raise SourceFailed("sec answered 404")

    with pytest.raises(SourceFailed, match="12 of 12"):
        fetch_months(tmp_path, date(2026, 12, 24), fetch)
