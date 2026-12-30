"""US states (and Canadian provinces) for WAS tracking and the state filter.

WAS (ARRL Worked All States) is the 50 states. A QSO with the District of
Columbia counts as Maryland, as the ARRL rules say. LoTW confirmations
carry the other station's state in STATE (for US QSOs); your logger's
ADIF does too.

No Flet here.
"""

from __future__ import annotations

STATES: dict[str, str] = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
    "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri",
    "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey",
    "NM": "New Mexico", "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio",
    "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont",
    "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}

# Canadian provinces and territories: for the node's state filter (CC User has them too)
PROVINCES: dict[str, str] = {
    "NB": "New Brunswick", "NS": "Nova Scotia", "PE": "Prince Edward Island", "NL": "Newfoundland and Labrador",
    "QC": "Quebec", "ON": "Ontario", "MB": "Manitoba", "SK": "Saskatchewan", "AB": "Alberta",
    "BC": "British Columbia", "NT": "Northwest Territories", "NU": "Nunavut", "YT": "Yukon",
}

# by call area, as CC User lays them out (W6 is just CA; W0..W9 then VE)
CALL_AREAS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("W1", ("CT", "MA", "ME", "NH", "RI", "VT")),
    ("W2", ("NJ", "NY")),
    ("W3", ("DC", "DE", "MD", "PA")),
    ("W4", ("AL", "GA", "KY", "NC", "FL", "SC", "TN", "VA")),
    ("W5", ("AR", "LA", "MS", "NM", "OK", "TX")),
    ("W6", ("CA",)),
    ("W7", ("AZ", "ID", "MT", "NV", "OR", "WA", "WY", "UT")),
    ("W8", ("MI", "OH", "WV")),
    ("W9", ("IN", "IL", "WI")),
    ("W0", ("CO", "IA", "KS", "MN", "MO", "NE", "ND", "SD")),
    ("KL7/KH6", ("AK", "HI")),
    ("VE", ("NB", "NS", "PE", "NL", "QC", "ON", "MB", "SK", "AB", "BC", "NT", "NU", "YT")),
)

# DXCC entities whose stations have a WAS state: USA, Alaska, Hawaii
WAS_DXCC = frozenset({291, 6, 110})

# the WAS tab's columns: modes, then bands (5BWAS is 80, 40, 20, 15, 10)
WAS_MODES = ("CW", "PHONE", "DIGI")
WAS_BANDS = ("160m", "80m", "60m", "40m", "30m", "20m", "17m", "15m", "12m", "10m", "6m", "2m")


def was_state(state: str | None, dxcc: int | None = None) -> str | None:
    """A WAS state ("VT"), or None. DC counts as MD. With a DXCC entity, only
    a US, Alaska or Hawaii QSO has one (a VE "ON" isn't Ohio's neighbour)."""
    s = (state or "").strip().upper()
    if dxcc is not None and dxcc not in WAS_DXCC:
        return None
    if s == "DC":
        return "MD"
    return s if s in STATES else None


def filter_code(code: str) -> bool:
    """A state or province the node's state filter takes (DC too)."""
    c = code.strip().upper()
    return c in STATES or c in PROVINCES or c == "DC"
