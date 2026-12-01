"""Ethiopian and Gregorian calendar utilities (D01 §8, D03 B03).

Provides bidirectional conversion matching the shared test vectors and
date calculation for group contribution schedules.
"""

from __future__ import annotations

import calendar as py_calendar
from datetime import date, timedelta

# Reference vector: 1 Meskerem 2016 EE = 2023-09-12 Gregorian (D01 §8)
_REF_GREG = date(2023, 9, 12)
_REF_ETH_YEAR = 2016


def is_ethiopian_leap_year(year: int) -> bool:
    """Ethiopian leap years are those where year % 4 == 3 (D01 §8)."""
    return year % 4 == 3


def ethiopian_days_in_month(year: int, month: int) -> int:
    """Months 1-12 have 30 days. Month 13 (Pagume) has 5 or 6 days."""
    if month < 13:
        return 30
    return 6 if is_ethiopian_leap_year(year) else 5


def ethiopian_days_in_year(year: int) -> int:
    return 366 if is_ethiopian_leap_year(year) else 365


def ethiopian_to_gregorian(year: int, month: int, day: int) -> date:
    """Convert an Ethiopian calendar date to a Gregorian date."""
    if month < 1 or month > 13:
        raise ValueError(f"Invalid Ethiopian month: {month}")
    max_days = ethiopian_days_in_month(year, month)
    if day < 1 or day > max_days:
        raise ValueError(f"Invalid day {day} for Ethiopian year {year}, month {month}")

    days = 0
    if year >= _REF_ETH_YEAR:
        for y in range(_REF_ETH_YEAR, year):
            days += ethiopian_days_in_year(y)
    else:
        for y in range(year, _REF_ETH_YEAR):
            days -= ethiopian_days_in_year(y)

    days += (month - 1) * 30 + (day - 1)
    return _REF_GREG + timedelta(days=days)


def gregorian_to_ethiopian(d: date) -> tuple[int, int, int]:
    """Convert a Gregorian date to an Ethiopian (year, month, day) tuple."""
    days = (d - _REF_GREG).days
    year = _REF_ETH_YEAR

    if days >= 0:
        while True:
            y_len = ethiopian_days_in_year(year)
            if days < y_len:
                break
            days -= y_len
            year += 1
    else:
        while days < 0:
            year -= 1
            days += ethiopian_days_in_year(year)

    month = 1 + (days // 30)
    day = 1 + (days % 30)
    return year, month, day


def add_gregorian_months(d: date, months: int) -> date:
    """Advance by N Gregorian months, clamping day to the last day of the month."""
    total_months = d.year * 12 + (d.month - 1) + months
    year = total_months // 12
    month = (total_months % 12) + 1
    _, max_day = py_calendar.monthrange(year, month)
    day = min(d.day, max_day)
    return date(year, month, day)


def add_ethiopian_months(start_greg: date, months: int) -> date:
    """Advance by N Ethiopian months, clamping Pagume to its length."""
    ey0, em0, ed0 = gregorian_to_ethiopian(start_greg)
    total_months = (ey0 - 1) * 13 + (em0 - 1) + months
    ey = (total_months // 13) + 1
    em = (total_months % 13) + 1
    max_days = ethiopian_days_in_month(ey, em)
    ed = min(ed0, max_days)
    return ethiopian_to_gregorian(ey, em, ed)


def generate_round_dates(
    *,
    start_date: date,
    rounds_total: int,
    frequency: str,
    interval_days: int | None = None,
    schedule_calendar: str = "gregorian",
    due_offset_days: int = 0,
    grace_days: int = 0,
) -> list[tuple[date, date, date]]:
    """Generate (opens_on, due_on, grace_ends_on) for each round (D03 B03)."""
    rounds: list[tuple[date, date, date]] = []

    for i in range(rounds_total):
        if frequency == "weekly":
            opens_on = start_date + timedelta(days=7 * i)
        elif frequency == "biweekly":
            opens_on = start_date + timedelta(days=14 * i)
        elif frequency == "custom_days":
            interval = interval_days or 1
            opens_on = start_date + timedelta(days=interval * i)
        elif frequency == "monthly":
            if schedule_calendar == "ethiopian":
                opens_on = add_ethiopian_months(start_date, i)
            else:
                opens_on = add_gregorian_months(start_date, i)
        else:
            raise ValueError(f"Unknown frequency: {frequency}")

        due_on = opens_on + timedelta(days=due_offset_days)
        grace_ends_on = due_on + timedelta(days=grace_days)
        rounds.append((opens_on, due_on, grace_ends_on))

    return rounds
