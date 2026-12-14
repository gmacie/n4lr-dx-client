"""CC Cluster's band time filter: each band's spots only between two UTC times.

As VE7CC's Time Filter sends it (no documentation; taken from what it sends):
  Ask:  SH/FILTER BANDTIME
        -> "DX Spot BandTime Filter/160 set to Pass 2200 - 1230", one line per
           band that has a filter (bands with no line pass all day)
  Tell: SET/FILTER BANDTIME/OFF                      (clears every band)
        SET/FILTER/160 BANDTIME/PASS 2200,1230       (one per band with times)
        SH/FILTER BANDTIME                           (to confirm)
Times wrap past midnight (2200 to 1230 = evening to next midday).
"""

from __future__ import annotations

import re

BANDS = ("160", "80", "60", "40", "30", "20", "17", "15", "12", "10", "6")

_LINE = re.compile(r"BandTime\s+Filter/(\d+)\s+set\s+to\s+Pass\s+(\d{3,4})\s*-\s*(\d{3,4})", re.IGNORECASE)
_HHMM = re.compile(r"^([01]\d|2[0-3])[0-5]\d$")


def parse_line(line: str) -> tuple[str, str, str] | None:
    """("160", "2200", "1230") from the node's answer, or None."""
    m = _LINE.search(line)
    if not m:
        return None
    return m.group(1), m.group(2).zfill(4), m.group(3).zfill(4)


def clean_time(text: str | None) -> str | None:
    """'930' -> '0930', '' -> '' (no time); None if it isn't HHMM."""
    t = (text or "").strip().replace(":", "")
    if not t:
        return ""
    t = t.zfill(4)
    return t if _HHMM.match(t) else None


def check(times: dict[str, tuple[str, str]]) -> tuple[dict[str, tuple[str, str]], str]:
    """The bands with a filter ({band: (start, stop)}) and "" if fine, or the
    first problem ("40m: start and stop both needed")."""
    out = {}
    for band in BANDS:
        start, stop = times.get(band, ("", ""))
        a, b = clean_time(start), clean_time(stop)
        if a is None or b is None:
            return {}, f"{band}m: times are UTC HHMM, e.g. 2200"
        if bool(a) != bool(b):
            return {}, f"{band}m: give both Start and Stop, or leave both blank"
        if a and a == b:
            return {}, f"{band}m: Start and Stop are the same"
        if a:
            out[band] = (a, b)
    return out, ""


def tell_commands(times: dict[str, tuple[str, str]]) -> list[str]:
    """What VE7CC's Tell sends: clear, each band with times, then ask again."""
    cmds = ["SET/FILTER BANDTIME/OFF"]
    for band in BANDS:
        if band in times:
            a, b = times[band]
            cmds.append(f"SET/FILTER/{band} BANDTIME/PASS {a},{b}")
    cmds.append("SH/FILTER BANDTIME")
    return cmds
