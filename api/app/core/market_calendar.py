"""NYSE sessions for the covered years. Also the source for dim_date later."""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")
OPEN, CLOSE, EARLY_CLOSE = time(9, 30), time(16, 0), time(13, 0)
COVERED_YEARS = (2025, 2026, 2027)


def _dates(*values: str) -> frozenset[date]:
    return frozenset(map(date.fromisoformat, values))


HOLIDAYS = _dates(
    "2025-01-01", "2025-01-09", "2025-01-20", "2025-02-17", "2025-04-18", "2025-05-26",
    "2025-06-19", "2025-07-04", "2025-09-01", "2025-11-27", "2025-12-25",
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19",
    "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25",
    "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18",
    "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24",
)
EARLY_CLOSES = _dates(
    "2025-07-03", "2025-11-28", "2025-12-24", "2026-11-27", "2026-12-24",
    "2027-11-26",
)


def is_trading_day(day: date) -> bool:
    if day.year not in COVERED_YEARS:
        raise ValueError(f"no holiday list for {day.year}")
    return day.weekday() < 5 and day not in HOLIDAYS


def trading_days(start: date, end: date) -> list[date]:
    """Trading days from start to end, both included."""
    days = (start + timedelta(days=n) for n in range((end - start).days + 1))
    return [day for day in days if is_trading_day(day)]


def _to_utc(day: date, at: time) -> datetime:
    return datetime.combine(day, at, NEW_YORK).astimezone(timezone.utc)


def session_bounds(day: date) -> tuple[datetime, datetime]:
    """Open and close of a session, in UTC."""
    close = EARLY_CLOSE if day in EARLY_CLOSES else CLOSE
    return _to_utc(day, OPEN), _to_utc(day, close)
