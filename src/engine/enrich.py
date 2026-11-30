"""Fill in everything the filters need from a raw spot."""

from __future__ import annotations

from typing import Callable

from .bandplan import enrich_basic
from .cty import CtyDat
from .spot import Spot


def enrich(
    spot: Spot,
    cty: CtyDat | None = None,
    needs: Callable[[Spot], frozenset[str]] | None = None,
) -> Spot:
    """Band/mode always; DXCC, continent and zones for DX and spotter if
    a CtyDat is given; `needs` tags if a NeedsProvider is given.
    Unknown calls leave those fields as None."""
    enrich_basic(spot)
    if cty is not None:
        _cty(spot, cty)
    if needs is not None:
        spot.needs = needs(spot)
    return spot


def _cty(spot: Spot, cty: CtyDat) -> None:
    dx = cty.lookup(spot.dx_call)
    if dx is not None:
        spot.dx_dxcc, spot.dx_cont, spot.dx_cq, spot.dx_itu = dx.dxcc, dx.cont, dx.cq, dx.itu

    sp = cty.lookup(spot.spotter)
    if sp is not None:
        spot.spotter_dxcc, spot.spotter_cont, spot.spotter_cq, spot.spotter_itu = sp.dxcc, sp.cont, sp.cq, sp.itu
