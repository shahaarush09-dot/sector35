import copy
from datetime import UTC, date, datetime

import httpx
import polars as pl
import pytest

from s35.http import BadPayload, SourceClient
from s35.trials import fetch_trials, new_or_changed, to_frame

AT = datetime(2026, 12, 23, 9, tzinfo=UTC)


def study(nct="NCT1", status="RECRUITING", outcome="Overall survival", enrolled=300):
    return {
        "protocolSection": {
            "identificationModule": {"nctId": nct, "briefTitle": "A trial"},
            "statusModule": {
                "overallStatus": status,
                "primaryCompletionDateStruct": {"date": "2027-06", "type": "ESTIMATED"},
                "lastUpdatePostDateStruct": {"date": "2026-12-20", "type": "ACTUAL"},
            },
            "sponsorCollaboratorsModule": {"leadSponsor": {"name": "Acme", "class": "INDUSTRY"}},
            "designModule": {"phases": ["PHASE3"], "enrollmentInfo": {"count": enrolled}},
            "outcomesModule": {"primaryOutcomes": [{"measure": outcome, "timeFrame": "2 years"}]},
        }
    }


def test_every_trial_becomes_one_row_with_its_origin():
    frame = to_frame([study()], AT)
    row = frame.row(0, named=True)
    assert (row["nct_id"], row["status"], row["enrollment"]) == ("NCT1", "RECRUITING", 300)
    assert row["primary_completion"] == "2027-06"
    assert row["source_url"] == "https://clinicaltrials.gov/study/NCT1"
    assert (row["source"], row["known_at"], row["period"]) == (
        "ClinicalTrials.gov",
        AT,
        date(2026, 12, 23),
    )
    assert "Overall survival" in row["primary_outcomes"]


def test_a_sparse_record_shows_missing_values_and_does_not_crash():
    row = to_frame([{"protocolSection": {"identificationModule": {"nctId": "NCT2"}}}], AT)
    assert row["enrollment"].to_list() == [None]


@pytest.mark.parametrize(
    "change", [{"outcome": "Response rate"}, {"enrolled": 90}, {"status": "TERMINATED"}]
)
def test_changed_field_changes_hash(change):
    before, after = to_frame([study()], AT), to_frame([study(**change)], AT)
    assert before["content_hash"][0] != after["content_hash"][0]


def test_key_order_and_a_mere_new_posting_date_do_not_change_the_hash():
    original = study()
    reordered = copy.deepcopy(original)
    section = reordered["protocolSection"]
    reordered["protocolSection"] = dict(reversed(section.items()))
    reordered["protocolSection"]["statusModule"]["lastUpdatePostDateStruct"]["date"] = "2026-12-22"
    hashes = [to_frame([s], AT)["content_hash"][0] for s in (original, reordered)]
    assert hashes[0] == hashes[1]


def test_trials_store_only_new_or_changed_hashes():
    history = to_frame([study("NCT1"), study("NCT2")], AT)
    tonight = to_frame([study("NCT1"), study("NCT2", enrolled=90), study("NCT3")], AT)
    assert new_or_changed(tonight, history)["nct_id"].to_list() == ["NCT2", "NCT3"]
    assert new_or_changed(tonight, None).height == 3


def test_a_trial_changed_back_is_recorded_again():
    later = datetime(2026, 12, 24, 9, tzinfo=UTC)
    history = pl.concat([to_frame([study()], AT), to_frame([study(enrolled=90)], later)])
    assert new_or_changed(to_frame([study()], later), history).height == 1


def server(active, updated, total=None, seen=None):
    """Answers like the real API: filtered, paged with a token, and with a total count."""

    def handler(request):
        if seen is not None:
            seen.append(request)
        params = request.url.params
        pool = active if "filter.overallStatus" in params else updated
        start = int(params.get("pageToken", 0))
        size = 2
        page = {"studies": pool[start : start + size]}
        if start == 0:
            page["totalCount"] = len(pool) if total is None else total
        if start + size < len(pool):
            page["nextPageToken"] = str(start + size)
        return httpx.Response(200, json=page)

    return SourceClient("t", 0, transport=httpx.MockTransport(handler))


def test_terminated_trials_are_caught_though_no_longer_active():
    active = [study(f"NCT{i}") for i in range(5)]
    updated = [study("NCT4"), study("NCT9", status="TERMINATED")]
    seen = []
    frame = fetch_trials(date(2026, 12, 23), server(active, updated, seen=seen))
    assert frame["nct_id"].to_list() == [*(f"NCT{i}" for i in range(5)), "NCT9"]
    assert any("2026-12-09" in str(r.url) for r in seen)


def test_a_short_answer_is_refused_rather_than_stored():
    with pytest.raises(BadPayload, match="5 of 11,000"):
        fetch_trials(date(2026, 12, 23), server([study(f"N{i}") for i in range(5)], [], 11_000))


def test_after_an_outage_updates_are_read_back_to_the_last_run():
    seen = []
    source = server([study()], [], seen=seen)
    fetch_trials(date(2026, 12, 23), source, last_run=date(2026, 11, 10))
    assert any("2026-10-27" in str(r.url) for r in seen)
