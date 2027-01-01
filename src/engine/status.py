"""NeedsProvider: logbook + spot -> the `needs` tags for that spot."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from . import needs as N
from .logbook import MARATHON_CHALLENGE_BANDS, Logbook, marathon_band, norm_grid
from .spot import Spot
from .states import was_state

FFMA_FILE = Path(__file__).with_name("data") / "ffma_grids.json"


@lru_cache(maxsize=1)
def ffma_grids() -> frozenset[str]:
    """The 488 FFMA grids."""
    return frozenset(json.loads(FFMA_FILE.read_text(encoding="utf-8")))


class NeedsProvider:
    def __init__(self, logbook: Logbook, ffma: frozenset[str] | None = None):
        self.log = logbook
        self.ffma = ffma if ffma is not None else ffma_grids()

    def __call__(self, spot: Spot) -> frozenset[str]:
        lb = self.log
        tags: set[str] = set()
        band, mg, dxcc = spot.band, spot.mode_group, spot.dx_dxcc

        if dxcc and lb.dxcc_list.is_current(dxcc):
            # confirmed = LoTW / DXCC record, or a paper card from your ADIF import
            if dxcc not in lb.confirmed_dxcc and dxcc not in lb.paper_dxcc:
                tags.add(N.UNCONFIRMED_DXCC if dxcc in lb.worked_dxcc else N.NEW_DXCC)
            if band and (dxcc, band) not in lb.confirmed_band and (dxcc, band) not in lb.paper_band:
                tags.add(N.NEW_BAND_DXCC)
            if mg and (dxcc, mg) not in lb.confirmed_mode and (dxcc, mg) not in lb.paper_mode:
                tags.add(N.NEW_MODE_DXCC)
                if (dxcc, mg) in lb.worked_mode:
                    tags.add(N.WORKED_MODE_DXCC)
            year = spot.time.year
            if marathon_band(band) and dxcc not in lb.marathon_dxcc.get(year, ()):
                tags.add(N.NEW_MARATHON_DXCC)
            if band in MARATHON_CHALLENGE_BANDS and (dxcc, band) not in lb.marathon_band_dxcc.get(year, ()):
                tags.add(N.NEW_MARATHON_BAND_DXCC)

        if spot.dx_cq and marathon_band(band):
            year = spot.time.year
            if spot.dx_cq not in lb.marathon_zones.get(year, ()):
                tags.add(N.NEW_MARATHON_ZONE)
            if band in MARATHON_CHALLENGE_BANDS and (spot.dx_cq, band) not in lb.marathon_band_zones.get(year, ()):
                tags.add(N.NEW_MARATHON_BAND_ZONE)

        st = was_state(spot.dx_state, dxcc)
        if st:  # WAS: confirmed by LoTW or a paper card ("" = any band)
            if lb.state_mark(st, "") not in ("conf", "paper"):
                tags.add(N.NEW_STATE)
            if band and lb.state_mark(st, band) not in ("conf", "paper"):
                tags.add(N.NEW_BAND_STATE)

        g = norm_grid(spot.dx_grid)
        if g:
            if g not in lb.all_confirmed_grids:
                tags.add(N.NEW_GRID)
            if band and g not in lb.confirmed_grids.get(band, ()):
                tags.add(N.NEW_BAND_GRID)
                if band == "6m" and g in self.ffma:
                    tags.add(N.NEW_FFMA_GRID)

        return frozenset(tags)
