"""NYSE trading days, and which recent ones the archive still lacks."""

from datetime import UTC, date, datetime, time, timedelta
from functools import cache
from zoneinfo import ZoneInfo

import exchange_calendars

NEW_YORK = ZoneInfo("America/New_York")
LOOKBACK_SESSIONS = 5


@cache
def _nyse() -> exchange_calendars.ExchangeCalendar:
    return exchange_calendars.get_calendar("XNYS")


def is_trading_day(day: date) -> bool:
    return _nyse().is_session(day.isoformat())


def session_close(day: date) -> datetime:
    """The real closing bell, so half days are right."""
    return _nyse().session_close(day.isoformat()).to_pydatetime()


def missing_sessions(run_date: date, have: set[date]) -> list[date]:
    """The last few finished sessions not stored yet, so one failed night heals itself."""
    recent: list[date] = []
    day = run_date - timedelta(days=1)
    while len(recent) < LOOKBACK_SESSIONS:
        if is_trading_day(day):
            recent.append(day)
        day -= timedelta(days=1)
    return sorted(set(recent) - have)


def new_york_time(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), NEW_YORK).astimezone(UTC)


def today_in_new_york() -> date:
    return datetime.now(NEW_YORK).date()
