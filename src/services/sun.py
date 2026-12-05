"""Sunrise / sunset at your home grid, for the status bar.

Uses the centre of the grid square. The old app used the south-west
corner, which put sunrise/sunset a few minutes off.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo

from astral import Observer
from astral.sun import sun

from engine.geo import grid_to_latlon  # noqa: F401  (re-exported for older imports)


@dataclass(frozen=True)
class SunTimes:
    sunrise: datetime
    sunset: datetime


def sun_times(grid: str, day: date, tz: tzinfo) -> SunTimes:
    lat, lon = grid_to_latlon(grid)
    s = sun(Observer(latitude=lat, longitude=lon), date=day, tzinfo=tz)
    return SunTimes(s["sunrise"], s["sunset"])


def _span(d: timedelta) -> str:
    mins = max(0, int(d.total_seconds() // 60))
    return f"{mins // 60}h {mins % 60:02d}m" if mins >= 60 else f"{mins}m"


def countdown(grid: str, now: datetime) -> tuple[SunTimes, str]:
    """Today's times and a note about whichever sunrise or sunset is
    closest to now, before or after: "Sunrise in 2h 05m", "Sunrise +1h 10m",
    "Sunset in 45m", "Sunset +3h 12m". So around either one you see how
    near you are. `now` must be timezone-aware."""
    today = sun_times(grid, now.date(), now.tzinfo)
    events = []
    for d in (-1, 0, 1):
        t = today if d == 0 else sun_times(grid, now.date() + timedelta(days=d), now.tzinfo)
        events += [("Sunrise", t.sunrise), ("Sunset", t.sunset)]
    name, when = min(events, key=lambda e: abs(e[1] - now))
    note = f"{name} in {_span(when - now)}" if when > now else f"{name} +{_span(now - when)}"
    return today, note
