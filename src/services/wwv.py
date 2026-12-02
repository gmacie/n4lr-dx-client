"""WWV propagation reports from the cluster, for the WWV tab.

Two forms arrive on the telnet stream:

  reply to SH/WWV/n:
    "02-Dec-2026   21   114   5   1 Minor w/R1 -> No Storms        <VE7CC>"
  live broadcast (every 3 hours):
    "WWV de W0MU <18>:   SFI=114, A=5, K=1, Minor w/R1 -> No Storms"

Both become a WwvReport. The broadcast carries only the hour, so it is
dated with today's UTC date (or yesterday's, if the hour is still ahead).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

_ROW = re.compile(
    r"^\s*(?P<date>\d{1,2}-[A-Za-z]{3}-\d{4})\s+(?P<hour>\d{1,2})\s+(?P<sfi>\d+)\s+(?P<a>\d+)\s+(?P<k>\d+)"
    r"\s*(?P<fc>.*?)\s*(?:<(?P<src>[A-Za-z0-9/\-]+)>)?\s*$")
_LIVE = re.compile(
    r"^\s*WWV\s+de\s+(?P<src>[A-Za-z0-9/\-]+)\s*<(?P<hour>\d{1,2})Z?>\s*:?\s*"
    r"SFI\s*=\s*(?P<sfi>\d+)\s*,\s*A\s*=\s*(?P<a>\d+)\s*,\s*K\s*=\s*(?P<k>\d+)\s*,?\s*(?P<fc>.*?)\s*$",
    re.IGNORECASE)


@dataclass(frozen=True)
class WwvReport:
    day: date
    hour: int
    sfi: int
    a: int
    k: int
    forecast: str
    source: str

    @property
    def key(self) -> tuple:
        """Same report seen twice (broadcast, then in SH/WWV) = same key."""
        return (self.day, self.hour, self.sfi, self.a, self.k)


def parse_line(line: str, now: datetime | None = None) -> WwvReport | None:
    m = _ROW.match(line)
    if m:
        try:
            day = datetime.strptime(m["date"].title(), "%d-%b-%Y").date()
        except ValueError:
            return None
        hour = int(m["hour"])
        if hour > 23:
            return None
        return WwvReport(day, hour, int(m["sfi"]), int(m["a"]), int(m["k"]), m["fc"].strip(),
                         (m["src"] or "").upper())
    m = _LIVE.match(line)
    if m:
        now = now or datetime.now(timezone.utc)
        hour = int(m["hour"])
        if hour > 23:
            return None
        day = now.date() if hour <= now.hour else now.date() - timedelta(days=1)
        return WwvReport(day, hour, int(m["sfi"]), int(m["a"]), int(m["k"]), m["fc"].strip(),
                         m["src"].upper())
    return None


class WwvLog:
    """Reports in time order, oldest first, each once."""

    MAX = 500

    def __init__(self) -> None:
        self._by_key: dict[tuple, WwvReport] = {}
        self.dirty = False

    def add(self, r: WwvReport) -> bool:
        if r.key in self._by_key:
            return False
        self._by_key[r.key] = r
        if len(self._by_key) > self.MAX:
            oldest = min(self._by_key)
            del self._by_key[oldest]
        self.dirty = True
        return True

    def clear(self) -> None:
        self._by_key.clear()
        self.dirty = True

    def reports(self) -> list[WwvReport]:
        return [self._by_key[k] for k in sorted(self._by_key)]

    def __len__(self) -> int:
        return len(self._by_key)
