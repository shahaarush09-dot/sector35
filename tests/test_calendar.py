from datetime import date

from s35.calendar import is_trading_day, missing_sessions


def test_weekends_and_holidays_are_not_trading_days():
    assert is_trading_day(date(2026, 12, 24))  # half day, still trades
    assert not is_trading_day(date(2026, 12, 25))
    assert not is_trading_day(date(2026, 12, 26))
    assert not is_trading_day(date(2026, 4, 3))  # Good Friday


def test_saturday_run_targets_friday():
    have = {date(2026, 12, d) for d in (14, 15, 16, 17)}
    assert missing_sessions(date(2026, 12, 19), have) == [date(2026, 12, 18)]


def test_the_run_date_itself_is_never_fetched():
    assert date(2026, 12, 23) not in missing_sessions(date(2026, 12, 23), set())


def test_a_missed_night_is_caught_up_oldest_first():
    have = {date(2026, 12, d) for d in (16, 17, 21)}
    assert missing_sessions(date(2026, 12, 23), have) == [date(2026, 12, 18), date(2026, 12, 22)]


def test_nothing_to_do_after_a_holiday():
    have = {date(2026, 12, d) for d in (18, 21, 22, 23, 24)}
    assert missing_sessions(date(2026, 12, 26), have) == []


def test_a_long_outage_is_filled_from_the_first_stored_day():
    have = {date(2026, 11, 30), date(2026, 12, 22)}
    missing = missing_sessions(date(2026, 12, 23), have)
    assert missing[0] == date(2026, 12, 1)
    assert missing[-1] == date(2026, 12, 21)
    assert len(missing) == 15
