"""Daily real yields from the US Treasury."""

import csv
import io
from datetime import date, datetime

from s35.calendar import new_york_time
from s35.http import BadPayload, Fetched, SourceClient, SourceFailed
from s35.provenance import Provenance

URL = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
    "daily-treasury-rates.csv/{year}/all"
)
KEEP_DAYS = 30
# The rates come out in the late afternoon. 6 p.m. is safely after, so nothing looks early.
RELEASE_HOUR = 18


def _year(year: int, run_date: date, client: SourceClient) -> tuple[list[dict], Fetched]:
    got = client.get(
        URL.format(year=year),
        {
            "type": "daily_treasury_real_yield_curve",
            "field_tdr_date_value": year,
            "_format": "csv",
        },
        expect="csv",
    )
    rows = []
    for line in csv.DictReader(io.StringIO(got.text())):
        day = datetime.strptime(line["Date"], "%m/%d/%Y").date()  # noqa: DTZ007
        if day >= run_date:
            continue
        for term, raw in line.items():
            try:
                rows.append({"date": day.isoformat(), "term": term, "percent": float(raw)})
            except ValueError:
                continue  # The date column, or a term the Treasury left blank
    return rows, got


def real_yields(run_date: date, client: SourceClient) -> tuple[list[dict], Provenance]:
    rows: list[dict] = []
    got: dict[int, Fetched] = {}
    if run_date.month <= 2:
        # The new year's file is missing until the first trading day, then thin for weeks.
        rows, got[run_date.year - 1] = _year(run_date.year - 1, run_date, client)
        try:
            newer, got[run_date.year] = _year(run_date.year, run_date, client)
            rows += newer
        except SourceFailed:
            pass  # Last year's file loaded, and its dates show how old it is
    else:
        rows, got[run_date.year] = _year(run_date.year, run_date, client)

    days = sorted({row["date"] for row in rows}, reverse=True)[:KEEP_DAYS]
    if not days:
        raise BadPayload("the Treasury file held no usable days")
    newest = date.fromisoformat(days[0])
    origin = got[newest.year]
    provenance = Provenance(
        source="US Treasury",
        source_url=origin.source_url,
        period=days[0],
        known_at=min(new_york_time(newest, RELEASE_HOUR), origin.fetched_at),
        fetched_at=origin.fetched_at,
    )
    kept = [row for row in rows if row["date"] in days]
    return sorted(kept, key=lambda row: row["date"], reverse=True), provenance
