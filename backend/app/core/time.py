from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.core.errors import Unprocessable


def user_today(timezone: str) -> date:
    return datetime.now(ZoneInfo(timezone)).date()


def add_months(value: date, months: int) -> date:
    """Shift a date by whole months, clamping the day to the target month length."""
    total = value.year * 12 + (value.month - 1) + months
    year, month_index = divmod(total, 12)
    month = month_index + 1

    next_month = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    last_day = next_month.fromordinal(next_month.toordinal() - 1).day
    return date(year, month, min(value.day, last_day))


def parse_month(value: str) -> date:
    """Parse YYYY-MM into the first day of that month."""
    try:
        year_text, month_text = value.split("-", 1)
        year = int(year_text)
        month = int(month_text)
        if len(year_text) != 4 or len(month_text) != 2 or not 1 <= month <= 12:
            raise ValueError
        return date(year, month, 1)
    except (TypeError, ValueError) as exc:
        raise Unprocessable(
            "Month must use the YYYY-MM format.",
            details=[{"field": "month", "code": "format", "message": "Use YYYY-MM."}],
        ) from exc


def month_bounds(month_start: date) -> tuple[date, date]:
    return month_start, add_months(month_start, 1)


def current_month(timezone: str) -> date:
    today = user_today(timezone)
    return today.replace(day=1)


def months_between(start: date, end: date) -> list[date]:
    """Half-open month list: [start, end)."""
    months: list[date] = []
    cursor = start
    while cursor < end:
        months.append(cursor)
        cursor = add_months(cursor, 1)
    return months
