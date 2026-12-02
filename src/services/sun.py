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
    """Today's times and the old app's note:
    before sunrise "Sunrise in 2h 05m", daytime "Sunset in 2h 27m",
    after sunset "Sunset +3h 12m". `now` must be timezone-aware."""
    today = sun_times(grid, now.date(), now.tzinfo)
    if now < today.sunrise:
        return today, f"Sunrise in {_span(today.sunrise - now)}"
    if now < today.sunset:
        return today, f"Sunset in {_span(today.sunset - now)}"
    return today, f"Sunset +{_span(now - today.sunset)}"
