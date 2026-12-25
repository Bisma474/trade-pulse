from datetime import date

import pytest

from app.core.market_calendar import is_trading_day, session_bounds, trading_days


def test_session_count_for_the_dataset():
    assert len(trading_days(date(2025, 1, 1), date(2026, 12, 31))) == 501


def test_bounds_follow_daylight_saving_and_early_close():
    assert session_bounds(date(2025, 1, 2))[0].hour == 14
    assert session_bounds(date(2025, 7, 1))[0].hour == 13
    assert session_bounds(date(2025, 11, 28))[1].hour == 18


def test_2027_sessions():
    days = trading_days(date(2027, 1, 1), date(2027, 12, 31))
    assert len(days) == 251
    assert date(2027, 12, 31) in days
    assert session_bounds(date(2027, 11, 26))[1].hour == 18


def test_unknown_year_is_an_error():
    with pytest.raises(ValueError):
        is_trading_day(date(2028, 1, 3))
