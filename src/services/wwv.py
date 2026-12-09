"""WWV (and WCY) propagation reports from the cluster, for the WWV tab.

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


# ------------------------------------------------------------------ WCY
# DK0WCY's reports (SH/WCY/n and live broadcasts), shown on the same tab:
#   reply:  " 9-Dec-2026  10  121   6   2     1   42 eru     act        no <DK0WCY-2>"
#           (Date Hour SFI A K Exp.K R SA GMF Aurora Logger)
#   live:   "WCY de DK0WCY-2 <10> : K=2 expK=1 A=6 R=42 SFI=121 SA=eru GMF=act Au=no"

_WCY_ROW = re.compile(
    r"^\s*(?P<date>\d{1,2}-[A-Za-z]{3}-\d{4})\s+(?P<hour>\d{1,2})\s+(?P<sfi>\d+)\s+(?P<a>\d+)\s+(?P<k>\d+)"
    r"\s+(?P<expk>\d+)\s+(?P<r>\d+)\s+(?P<sa>[A-Za-z]+)\s+(?P<gmf>[A-Za-z]+)\s+(?P<au>[A-Za-z]+)"
    r"\s*(?:<(?P<src>[A-Za-z0-9/\-]+)>)?\s*$")
_WCY_LIVE = re.compile(r"^\s*WCY\s+de\s+(?P<src>[A-Za-z0-9/\-]+)\s*<(?P<hour>\d{1,2})Z?>\s*:?\s*(?P<rest>.*)$",
                       re.IGNORECASE)
_KV = re.compile(r"([A-Za-z.]+)\s*=\s*([A-Za-z0-9]+)")

# DK0WCY's short words, spelled out as VE7CC does
WCY_WORDS = {
    "qui": "quiet", "uns": "unsettled", "act": "active", "eru": "eruptive", "min": "minor storm",
    "maj": "major storm", "sev": "severe storm", "pro": "proton flare", "low": "low", "mod": "moderate",
    "hig": "high", "vhi": "very high",
}


def wcy_word(code: str) -> str:
    return WCY_WORDS.get(code.lower(), code)


@dataclass(frozen=True)
class WcyReport:
    day: date
    hour: int
    sfi: int
    a: int
    k: int
    expk: int
    r: int
    sa: str  # solar activity, as sent ("eru")
    gmf: str  # geomagnetic field, as sent ("act")
    aurora: bool
    source: str

    @property
    def key(self) -> tuple:
        return (self.day, self.hour, self.sfi, self.a, self.k, self.expk, self.r)


def _day_for(hour: int, now: datetime | None) -> date:
    now = now or datetime.now(timezone.utc)
    return now.date() if hour <= now.hour else now.date() - timedelta(days=1)


def parse_wcy_line(line: str, now: datetime | None = None) -> WcyReport | None:
    m = _WCY_ROW.match(line)
    if m:
        try:
            day = datetime.strptime(m["date"].title(), "%d-%b-%Y").date()
        except ValueError:
            return None
        hour = int(m["hour"])
        if hour > 23:
            return None
        return WcyReport(day, hour, int(m["sfi"]), int(m["a"]), int(m["k"]), int(m["expk"]), int(m["r"]),
                         m["sa"].lower(), m["gmf"].lower(), m["au"].lower() not in ("no", "n"),
                         (m["src"] or "").upper())
    m = _WCY_LIVE.match(line)
    if m:
        hour = int(m["hour"])
        if hour > 23:
            return None
        kv = {k.lower(): v for k, v in _KV.findall(m["rest"])}
        try:
            return WcyReport(_day_for(hour, now), hour, int(kv["sfi"]), int(kv["a"]), int(kv["k"]),
                             int(kv.get("expk", 0)), int(kv.get("r", 0)), kv.get("sa", "").lower(),
                             kv.get("gmf", "").lower(), kv.get("au", "no").lower() not in ("no", "n"),
                             m["src"].upper())
        except (KeyError, ValueError):
            return None
    return None


class WwvLog:
    """Reports (WWV or WCY) in time order, oldest first, each once."""

    MAX = 500

    def __init__(self) -> None:
        self._by_key: dict[tuple, WwvReport] = {}
        self.dirty = False

    def add(self, r) -> bool:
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

    def reports(self) -> list:
        return [self._by_key[k] for k in sorted(self._by_key)]

    def __len__(self) -> int:
        return len(self._by_key)
