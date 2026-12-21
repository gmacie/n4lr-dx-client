"""Frequency -> band, and a best-effort mode guess.

Mode comes from the spot comment when it says (RBN always does), otherwise
from known FT8/FT4 dial frequencies, otherwise from the CW/phone split of
the band plan. It is a guess; triggers can still filter on it.
"""

from __future__ import annotations

import re

from .spot import Spot

# (band, low kHz, high kHz)
BANDS: tuple[tuple[str, float, float], ...] = (
    ("160m", 1800, 2000),
    ("80m", 3500, 4000),
    ("60m", 5250, 5450),
    ("40m", 7000, 7300),
    ("30m", 10100, 10150),
    ("20m", 14000, 14350),
    ("17m", 18068, 18168),
    ("15m", 21000, 21450),
    ("12m", 24890, 24990),
    ("10m", 28000, 29700),
    ("6m", 50000, 54000),
    ("4m", 70000, 71000),
    ("2m", 144000, 148000),
    ("1.25m", 222000, 225000),
    ("70cm", 420000, 450000),
)

# Upper edge of the "CW" part of each band, for the fallback guess.
CW_TOP: dict[str, float] = {
    "160m": 1840,
    "80m": 3570,
    "40m": 7040,
    "30m": 10130,
    "20m": 14070,
    "17m": 18095,
    "15m": 21070,
    "12m": 24915,
    "10m": 28070,
    "6m": 50100,
    "4m": 70100,
    "2m": 144100,
}

# bands with no phone part: above CW_TOP is data (digital), not SSB
NO_PHONE = {"30m"}

FT8_DIALS = (1840, 3573, 5357, 7074, 10136, 14074, 18100, 21074, 24915, 28074, 50313, 70154, 144174)
FT4_DIALS = (3575.5, 7047.5, 10140, 14080, 18104, 21140, 24919, 28180, 50318)
_DIAL_WINDOW = 3.0  # kHz above dial where FT8/FT4 signals live

# Comment tokens -> mode. Checked in order, whole-token match only.
_COMMENT_MODES: tuple[tuple[str, str], ...] = (
    ("FT8", "FT8"),
    ("FT4", "FT4"),
    ("RTTY", "RTTY"),
    ("PSK31", "PSK"),
    ("PSK", "PSK"),
    ("JT65", "JT65"),
    ("MSK144", "MSK144"),
    ("Q65", "Q65"),
    ("CW", "CW"),
    ("SSB", "SSB"),
    ("USB", "SSB"),
    ("LSB", "SSB"),
    ("FM", "FM"),
)
_COMMENT_MODE_MAP = dict(_COMMENT_MODES)
_TOKEN_RE = re.compile(r"[A-Z0-9]+")

_PHONE = {"SSB", "FM", "AM"}


def band_for(freq_khz: float) -> str | None:
    for name, lo, hi in BANDS:
        if lo <= freq_khz <= hi:
            return name
    return None


def mode_group(mode: str | None) -> str | None:
    if mode is None:
        return None
    if mode == "CW":
        return "CW"
    if mode in _PHONE:
        return "PHONE"
    return "DIGI"


def _dial_mode(freq_khz: float) -> str | None:
    for dial in FT8_DIALS:
        if dial <= freq_khz <= dial + _DIAL_WINDOW:
            return "FT8"
    for dial in FT4_DIALS:
        if dial <= freq_khz <= dial + _DIAL_WINDOW:
            return "FT4"
    return None


def guess_mode(freq_khz: float, comment: str = "", band: str | None = None) -> str | None:
    dial = _dial_mode(freq_khz)
    if comment:
        tokens = _TOKEN_RE.findall(comment.upper())
        for tok in tokens:
            mode = _COMMENT_MODE_MAP.get(tok)
            if mode:  # a mode in the comment wins ("USB" on 5357 can really be phone)
                return mode
    if dial:
        return dial

    band = band or band_for(freq_khz)
    if band is None:
        return None
    if band == "60m":
        return None  # channelised, mixed use: don't guess
    top = CW_TOP.get(band)
    if top is None:
        return None
    if freq_khz < top:
        return "CW"
    # above the CW part: phone, except on bands with no phone at all (30m: CW and data only)
    return "DATA" if band in NO_PHONE else "SSB"


def enrich_basic(spot: Spot) -> Spot:
    """Fill band, mode and mode_group in place. Returns the same spot."""
    spot.band = band_for(spot.freq_khz)
    if spot.mode is None:
        spot.mode = guess_mode(spot.freq_khz, spot.comment, spot.band)
    spot.mode_group = mode_group(spot.mode)
    return spot
