"""FINRA's twice-monthly short interest file. It also lists every over-the-counter symbol."""

import csv
import io
from datetime import date

from s35.http import BlockedBySource, SourceClient, SourceFailed
from s35.universe.gather import FinraRow

DAYS = "https://api.finra.org/partitions/group/otcMarket/name/consolidatedShortInterest"
FILE = "https://cdn.finra.org/equity/otcmarket/biweekly/shrt{day:%Y%m%d}.csv"
COLUMNS = ("symbolCode", "issueName", "marketClassCode")


def parse_short_interest(text: str) -> list[FinraRow]:
    reader = csv.DictReader(io.StringIO(text), delimiter="|")
    if not set(COLUMNS) <= set(reader.fieldnames or ()):
        raise ValueError("FINRA changed the columns of its short interest file")
    return [FinraRow(*(row[column] for column in COLUMNS)) for row in reader]


def latest_short_interest(client: SourceClient) -> tuple[date, list[FinraRow], str]:
    body = client.get(DAYS, expect="json").json()
    days = sorted(
        (date.fromisoformat(part["partitions"][0]) for part in body["availablePartitions"]),
        reverse=True,
    )
    for day in days[:3]:
        url = FILE.format(day=day)
        try:
            text = client.get(url, expect="csv").text()
        except BlockedBySource:
            continue  # FINRA answers 403 until the day's file is out
        return day, parse_short_interest(text), url
    raise SourceFailed("FINRA has no recent short interest file")
