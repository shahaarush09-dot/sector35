"""Newest CMS and FDA rules, final and proposed, from the Federal Register."""

from datetime import date

from s35.calendar import new_york_time
from s35.http import BadPayload, SourceClient
from s35.provenance import Provenance

URL = "https://www.federalregister.gov/api/v1/documents.json"
AGENCIES = ["centers-for-medicare-medicaid-services", "food-and-drug-administration"]


def health_rules(run_date: date, client: SourceClient) -> tuple[list[dict], Provenance]:
    got = client.get(
        URL,
        {
            "per_page": 25,
            "order": "newest",
            "conditions[agencies][]": AGENCIES,
            "conditions[type][]": ["RULE", "PRORULE"],
            "conditions[publication_date][lte]": run_date.isoformat(),
        },
        expect="json",
    )
    rows = [
        {
            "date": doc["publication_date"],
            "title": doc["title"],
            "kind": doc["type"],
            "agencies": [a["name"] for a in doc["agencies"] if a.get("name")],
            "url": doc["html_url"],
        }
        for doc in got.json().get("results", [])
    ]
    if not rows:
        raise BadPayload("the Federal Register returned no rules")
    newest = max(row["date"] for row in rows)
    return rows, Provenance(
        source="Federal Register",
        source_url=got.source_url,
        period=newest,
        known_at=min(new_york_time(date.fromisoformat(newest), 8, 45), got.fetched_at),
        fetched_at=got.fetched_at,
    )
