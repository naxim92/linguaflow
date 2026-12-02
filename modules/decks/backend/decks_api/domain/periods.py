"""Progress calendar periods in the device timezone (API-11, CT-24).

Day, ISO week (Monday to Sunday) and calendar month containing the local
date. Boundaries are local midnights converted to UTC: ``starts_at`` is
inclusive, ``ends_at`` exclusive.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

PERIODS = ("day", "week", "month")


def period_dates(period: str, local_date: date) -> tuple[date, date]:
    if period == "day":
        return local_date, local_date + timedelta(days=1)
    if period == "week":
        start = local_date - timedelta(days=local_date.weekday())
        return start, start + timedelta(days=7)
    if period == "month":
        start = local_date.replace(day=1)
        end = date(start.year + 1, 1, 1) if start.month == 12 else date(start.year, start.month + 1, 1)
        return start, end
    raise ValueError(f"unsupported period {period!r}")


def local_midnight_utc(day: date, zone: ZoneInfo) -> datetime:
    return datetime.combine(day, time(0), tzinfo=zone).astimezone(UTC)


def period_bounds(period: str, local_date: date, zone: ZoneInfo) -> tuple[datetime, datetime]:
    start, end = period_dates(period, local_date)
    return local_midnight_utc(start, zone), local_midnight_utc(end, zone)
