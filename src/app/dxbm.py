"""CC Cluster's band/mode filter (DXBM): which band slots the node sends.

The node keeps a list of rejected slots. A slot is a frequency range named
like "20-CW", "20-RTTY" (all digital), "20-SSB"; VHF and up also have FM.

  Ask:  SH/FILTER DXBM
  Tell: SET/FILTER DXBM/OFF, then SET/FILTER DXBM/REJECT <every unticked slot>
        (REJECT adds to the node's list, so it's cleared first)

The node answers both with
  "DX BandMode Filter set to Reject: 80-CW,2-CW,40-RTTY"
(empty after /OFF). That line is read whenever it arrives.
"""

from __future__ import annotations

import re

MODES = ("CW", "RTTY", "SSB", "FM")
MODE_LABELS = {"CW": "CW", "RTTY": "Digital", "SSB": "Phone", "FM": "FM"}

# (row label, slot prefix, the modes the node has for it). A row with a
# single whole-band slot (4m "4-MTR", MW "MW-MW") lists that slot's suffix.
WHOLE_BAND = ("MTR", "MW")
ROWS = [
    ("160m", "160", ("CW", "SSB")),
    ("80m", "80", ("CW", "RTTY", "SSB")),
    ("60m", "60", ("SSB",)),
    ("40m", "40", ("CW", "RTTY", "SSB")),
    ("30m", "30", ("CW", "RTTY")),
    ("20m", "20", ("CW", "RTTY", "SSB")),
    ("17m", "17", ("CW", "RTTY", "SSB")),
    ("15m", "15", ("CW", "RTTY", "SSB")),
    ("12m", "12", ("CW", "RTTY", "SSB")),
    ("10m", "10", ("CW", "RTTY", "SSB")),
    ("6m", "6", ("CW", "SSB", "FM")),
    ("4m", "4", ("MTR",)),
    ("2m", "2", ("CW", "SSB", "FM")),
    ("1.25m", "1", ("CW", "SSB", "FM")),
    ("70cm", "70", ("CW", "SSB", "FM")),
    ("MW", "MW", ("MW",)),
]

SLOTS: list[str] = [f"{p}-{m}" for _l, p, ms in ROWS for m in ms]

_LINE = re.compile(r"DX\s+BandMode\s+Filter\s+set\s+to\s+Reject:\s*(.*)$", re.IGNORECASE)


def parse_reject_line(line: str) -> set[str] | None:
    """The rejected slots from the node's answer, or None if this isn't it."""
    m = _LINE.search(line)
    if not m:
        return None
    return {t.strip().upper() for t in m.group(1).split(",") if t.strip()}


def tell_commands(rejected: set[str]) -> list[str]:
    """Commands that make the node reject exactly these slots."""
    cmds = ["SET/FILTER DXBM/OFF"]
    if rejected:
        order = {t: i for i, t in enumerate(SLOTS)}
        ordered = sorted(rejected, key=lambda t: (order.get(t, len(order)), t))
        cmds.append("SET/FILTER DXBM/REJECT " + ",".join(ordered))
    return cmds
