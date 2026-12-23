from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from s35.provenance import Provenance

GOOD = {
    "source": "US Treasury",
    "source_url": "https://home.treasury.gov/x",
    "period": "2026-12-22",
    "known_at": datetime(2026, 12, 22, 21, tzinfo=UTC),
    "fetched_at": datetime(2026, 12, 23, 9, tzinfo=UTC),
}


def test_provenance_accepts_a_complete_record():
    assert Provenance(**GOOD).period == "2026-12-22"


@pytest.mark.parametrize("field", ["known_at", "fetched_at"])
def test_provenance_rejects_naive_datetimes(field):
    with pytest.raises(ValidationError):
        Provenance(**{**GOOD, field: datetime(2026, 12, 22)})  # noqa: DTZ001


def test_provenance_rejects_knowing_something_after_fetching_it():
    with pytest.raises(ValidationError, match="known_at"):
        Provenance(**{**GOOD, "known_at": datetime(2026, 12, 24, tzinfo=UTC)})


@pytest.mark.parametrize("field", GOOD)
def test_every_field_is_required(field):
    with pytest.raises(ValidationError):
        Provenance(**{k: v for k, v in GOOD.items() if k != field})
