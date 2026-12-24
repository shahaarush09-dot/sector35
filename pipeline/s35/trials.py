"""Nightly snapshot of industry Phase 2 and 3 trials. Only new or changed records are stored."""

import hashlib
import json
from datetime import date, datetime, timedelta
from typing import Any

import polars as pl

from s35.http import BadPayload, SourceClient

URL = "https://clinicaltrials.gov/api/v2/studies"
VERSION = "https://clinicaltrials.gov/api/v2/version"
SCOPE = "AREA[LeadSponsorClass]INDUSTRY AND (AREA[Phase]PHASE2 OR AREA[Phase]PHASE3)"
ACTIVE = "RECRUITING|ACTIVE_NOT_RECRUITING|NOT_YET_RECRUITING|ENROLLING_BY_INVITATION|SUSPENDED"
# A stopped trial drops out of the active list, so recent updates of any status are read as well.
UPDATED_WITHIN = timedelta(days=14)
SECTIONS = (
    "IdentificationModule|StatusModule|SponsorCollaboratorsModule|DesignModule|"
    "ConditionsModule|ArmsInterventionsModule|OutcomesModule"
)
NOT_IN_HASH = ("nct_id", "last_update_posted")
SCHEMA = {
    "nct_id": pl.String, "content_hash": pl.String, "title": pl.String, "status": pl.String,
    "why_stopped": pl.String, "sponsor": pl.String, "phases": pl.String, "conditions": pl.String,
    "interventions": pl.String, "start": pl.String, "primary_completion": pl.String,
    "primary_completion_type": pl.String, "completion": pl.String, "completion_type": pl.String,
    "enrollment": pl.Int64, "enrollment_type": pl.String, "primary_outcomes": pl.String,
    "last_update_posted": pl.String, "source_url": pl.String,
    "source": pl.String, "period": pl.Date, "known_at": pl.Datetime("us", "UTC"),
    "fetched_at": pl.Datetime("us", "UTC"),
}  # fmt: skip


def _pack(value: Any) -> str | None:
    return json.dumps(value, sort_keys=True, ensure_ascii=False) if value else None


def _row(study: dict[str, Any], fetched_at: datetime) -> dict[str, Any]:
    section = study["protocolSection"]
    status = section.get("statusModule", {})
    design = section.get("designModule", {})
    enrollment = design.get("enrollmentInfo", {})
    primary = status.get("primaryCompletionDateStruct", {})
    completion = status.get("completionDateStruct", {})
    drugs = section.get("armsInterventionsModule", {}).get("interventions", [])
    facts = {
        "nct_id": section["identificationModule"]["nctId"],
        "title": section["identificationModule"].get("briefTitle"),
        "status": status.get("overallStatus"),
        "why_stopped": status.get("whyStopped"),
        "sponsor": section.get("sponsorCollaboratorsModule", {}).get("leadSponsor", {}).get("name"),
        "phases": _pack(design.get("phases")),
        "conditions": _pack(section.get("conditionsModule", {}).get("conditions")),
        "interventions": _pack([{"name": d.get("name"), "type": d.get("type")} for d in drugs]),
        "start": status.get("startDateStruct", {}).get("date"),
        "primary_completion": primary.get("date"),
        "primary_completion_type": primary.get("type"),
        "completion": completion.get("date"),
        "completion_type": completion.get("type"),
        "enrollment": enrollment.get("count"),
        "enrollment_type": enrollment.get("type"),
        "primary_outcomes": _pack(section.get("outcomesModule", {}).get("primaryOutcomes")),
        "last_update_posted": status.get("lastUpdatePostDateStruct", {}).get("date"),
    }
    tracked = {name: value for name, value in facts.items() if name not in NOT_IN_HASH}
    digest = hashlib.sha256((_pack(tracked) or "").encode()).hexdigest()
    return facts | {
        "content_hash": digest,
        "source_url": f"https://clinicaltrials.gov/study/{facts['nct_id']}",
        "source": "ClinicalTrials.gov",
        # What the registry said on this day. We can only vouch for knowing it once we fetched it.
        "period": fetched_at.date(),
        "known_at": fetched_at,
        "fetched_at": fetched_at,
    }


def to_frame(studies: list[dict[str, Any]], fetched_at: datetime) -> pl.DataFrame:
    return pl.DataFrame([_row(study, fetched_at) for study in studies], schema=SCHEMA)


def _pages(client: SourceClient, filters: dict[str, str]) -> pl.DataFrame:
    params: dict[str, Any] = {**filters, "fields": SECTIONS, "pageSize": 1000, "countTotal": "true"}
    frames: list[pl.DataFrame] = []
    total = 0
    while True:
        got = client.get(URL, params, expect="json")
        page = got.json()
        total = page.get("totalCount", total)
        if page["studies"]:
            frames.append(to_frame(page["studies"], got.fetched_at))
        if not (token := page.get("nextPageToken")):
            break
        params["pageToken"] = token
    frame = pl.concat(frames) if frames else pl.DataFrame(schema=SCHEMA)
    # Records can move while we page, so allow 1%. More than that is a broken answer.
    if frame.height < total * 0.99:
        raise BadPayload(f"ClinicalTrials.gov sent {frame.height:,} of {total:,} trials")
    return frame


def fetch_trials(
    run_date: date, client: SourceClient, last_run: date | None = None
) -> pl.DataFrame:
    # Counting back from the last stored run means an outage can't hide a stopped trial.
    since = (min(run_date, last_run or run_date) - UPDATED_WITHIN).isoformat()
    active = _pages(client, {"filter.advanced": SCOPE, "filter.overallStatus": ACTIVE})
    updated = _pages(
        client, {"filter.advanced": f"{SCOPE} AND AREA[LastUpdatePostDate]RANGE[{since},MAX]"}
    )
    return pl.concat([active, updated]).unique("nct_id", keep="last").sort("nct_id")


def registry_date(client: SourceClient) -> str:
    """When the registry last processed its data. Its terms ask us to show this."""
    return client.get(VERSION, expect="json").json()["dataTimestamp"]


def new_or_changed(tonight: pl.DataFrame, history: pl.DataFrame | None) -> pl.DataFrame:
    if history is None:
        return tonight
    latest = history.sort("fetched_at").unique("nct_id", keep="last", maintain_order=True)
    return tonight.join(
        latest.select("nct_id", "content_hash"),
        on=["nct_id", "content_hash"],
        how="anti",
        maintain_order="left",
    )
