"""Injectable clock (D03 §1).

Services never call ``datetime.now()`` directly. They receive a ``Clock`` so
tests can freeze or move time. Business dates (due, late, overdue) are decided
in the group's time zone with ``today_in``.
"""

from datetime import UTC, date, datetime, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

DEFAULT_TIMEZONE = "Africa/Addis_Ababa"  # UTC+3, no daylight saving (D01 §8)


class Clock(Protocol):
    def now(self) -> datetime:
        """Current time as a timezone-aware UTC datetime."""
        ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class FixedClock:
    """A clock for tests. Time only moves when the test says so."""

    def __init__(self, now: datetime) -> None:
        if now.tzinfo is None:
            raise ValueError("FixedClock needs a timezone-aware datetime")
        self._now = now.astimezone(UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> None:
        self._now += delta


_system_clock = SystemClock()


def get_clock() -> Clock:
    """FastAPI dependency. Tests override it with a ``FixedClock``."""
    return _system_clock


def today_in(clock: Clock, timezone: str = DEFAULT_TIMEZONE) -> date:
    """Today's calendar date in the given IANA time zone."""
    return clock.now().astimezone(ZoneInfo(timezone)).date()
