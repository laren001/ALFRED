"""Timezone-aware briefing schedule utilities."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time as dt_time, timedelta, timezone, tzinfo
from typing import Dict, List, Optional

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    HAS_ZONEINFO = True
except ImportError:
    HAS_ZONEINFO = False
    ZoneInfo = None
    ZoneInfoNotFoundError = Exception


class SimpleTimezone(tzinfo):
    """Simple fixed-offset timezone for when zoneinfo/tzdata is not available."""

    def __init__(self, offset_hours: int, name: str = None):
        self._offset = timedelta(hours=offset_hours)
        self._name = name or f"UTC{offset_hours:+d}"

    def utcoffset(self, dt):
        return self._offset

    def tzname(self, dt):
        return self._name

    def dst(self, dt):
        return timedelta(0)

    def __repr__(self):
        return f"SimpleTimezone({self._name})"


# Nigeria is UTC+1
NIGERIA_TZ = SimpleTimezone(1, "Africa/Lagos")
UTC_TZ = SimpleTimezone(0, "UTC")
FINLAND_TZ = SimpleTimezone(2, "Europe/Helsinki")  # EET (UTC+2), EEST (UTC+3) in summer


def _get_timezone(tz_name: str):
    """Get a timezone object, falling back to SimpleTimezone if zoneinfo unavailable."""
    if HAS_ZONEINFO:
        try:
            return ZoneInfo(tz_name)
        except ZoneInfoNotFoundError:
            pass
    # Fallback mapping
    fallbacks = {
        "Africa/Lagos": NIGERIA_TZ,
        "UTC": UTC_TZ,
        "Europe/Helsinki": FINLAND_TZ,
    }
    return fallbacks.get(tz_name, NIGERIA_TZ)


@dataclass
class BriefingSchedule:
    """Timezone-aware briefing schedule."""
    timezone: str
    morning_time: dt_time = dt_time(7, 0)
    midday_time: dt_time = dt_time(12, 0)
    evening_time: dt_time = dt_time(18, 0)
    daily_digest_time: dt_time = dt_time(22, 0)
    nudge_start_hour: int = 8
    nudge_end_hour: int = 22
    nudge_probability: float = 0.15

    def __post_init__(self):
        self._tz = _get_timezone(self.timezone)

    @property
    def tz(self):
        return self._tz

    def now(self) -> datetime:
        """Get current time in schedule timezone."""
        return datetime.now(self._tz)

    def today_morning(self) -> datetime:
        """Get today's morning briefing time."""
        now = self.now()
        return datetime.combine(now.date(), self.morning_time, tzinfo=self._tz)

    def today_midday(self) -> datetime:
        """Get today's midday briefing time."""
        now = self.now()
        return datetime.combine(now.date(), self.midday_time, tzinfo=self._tz)

    def today_evening(self) -> datetime:
        """Get today's evening briefing time."""
        now = self.now()
        return datetime.combine(now.date(), self.evening_time, tzinfo=self._tz)

    def today_daily_digest(self) -> datetime:
        """Get today's daily digest time."""
        now = self.now()
        return datetime.combine(now.date(), self.daily_digest_time, tzinfo=self._tz)

    def next_briefing_time(self) -> Optional[datetime]:
        """Get the next scheduled briefing time."""
        now = self.now()
        times = [
            ("morning", self.morning_time),
            ("midday", self.midday_time),
            ("evening", self.evening_time),
            ("daily_digest", self.daily_digest_time),
        ]

        for name, t in times:
            dt = datetime.combine(now.date(), t, tzinfo=self._tz)
            if dt > now:
                return dt

        # Next day's morning
        tomorrow = now.date() + timedelta(days=1)
        return datetime.combine(tomorrow, self.morning_time, tzinfo=self._tz)

    def is_nudge_hour(self, dt: Optional[datetime] = None) -> bool:
        """Check if given time is within nudge hours."""
        dt = dt or self.now()
        return self.nudge_start_hour <= dt.hour < self.nudge_end_hour

    def get_schedule_summary(self) -> Dict[str, str]:
        """Get human-readable schedule summary."""
        return {
            "timezone": self.timezone,
            "morning": self.morning_time.strftime("%H:%M"),
            "midday": self.midday_time.strftime("%H:%M"),
            "evening": self.evening_time.strftime("%H:%M"),
            "daily_digest": self.daily_digest_time.strftime("%H:%M"),
            "nudge_window": f"{self.nudge_start_hour}:00–{self.nudge_end_hour}:00",
            "nudge_probability": f"{self.nudge_probability * 100:.0f}% per hour",
        }


# Predefined schedules
NIGERIA_SCHEDULE = BriefingSchedule(
    timezone="Africa/Lagos",
    morning_time=dt_time(7, 0),
    midday_time=dt_time(12, 0),
    evening_time=dt_time(18, 0),
    daily_digest_time=dt_time(22, 0),
    nudge_start_hour=8,
    nudge_end_hour=22,
    nudge_probability=0.15,
)

FINLAND_SCHEDULE = BriefingSchedule(
    timezone="Europe/Helsinki",
    morning_time=dt_time(7, 0),
    midday_time=dt_time(12, 0),
    evening_time=dt_time(18, 0),
    daily_digest_time=dt_time(22, 0),
    nudge_start_hour=8,
    nudge_end_hour=22,
    nudge_probability=0.15,
)

UTC_SCHEDULE = BriefingSchedule(
    timezone="UTC",
    morning_time=dt_time(7, 0),
    midday_time=dt_time(12, 0),
    evening_time=dt_time(18, 0),
    daily_digest_time=dt_time(22, 0),
    nudge_start_hour=8,
    nudge_end_hour=22,
    nudge_probability=0.15,
)


def get_nigeria_schedule() -> BriefingSchedule:
    """Get the Nigeria (UTC+1) briefing schedule."""
    return NIGERIA_SCHEDULE


def get_schedule_for_timezone(timezone: str) -> BriefingSchedule:
    """Get a briefing schedule for a timezone, with Nigeria as default."""
    known_timezones = {"Africa/Lagos", "UTC", "Europe/Helsinki"}
    if timezone not in known_timezones:
        return NIGERIA_SCHEDULE
    return BriefingSchedule(timezone=timezone)


def get_upcoming_briefings(
    schedule: BriefingSchedule,
    hours_ahead: int = 24,
) -> List[Dict[str, any]]:
    """Get list of upcoming briefings within hours_ahead."""
    now = schedule.now()
    cutoff = now + timedelta(hours=hours_ahead)
    briefings = []

    # Check each briefing type for today and tomorrow
    for day_offset in (0, 1):
        day = now.date() + timedelta(days=day_offset)
        briefing_times = [
            ("morning", schedule.morning_time),
            ("midday", schedule.midday_time),
            ("evening", schedule.evening_time),
            ("daily_digest", schedule.daily_digest_time),
        ]

        for name, t in briefing_times:
            dt = datetime.combine(day, t, tzinfo=schedule.tz)
            if now < dt <= cutoff:
                briefings.append({
                    "type": name,
                    "time": dt,
                    "in_hours": round((dt - now).total_seconds() / 3600, 1),
                })

    return sorted(briefings, key=lambda x: x["time"])