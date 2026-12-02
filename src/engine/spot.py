"""The Spot record that flows through the engine.

Raw fields come from the cluster/RBN line. Enriched fields (band, mode,
DXCC, continent, zones, grid) are filled in by enrichment steps
(bandplan.enrich_basic now, a CTY.DAT lookup later). `needs` is filled in by
the logbook/award status provider (LoTW, grids, DX Marathon).

Anything not known is left as None. Triggers treat None as "unknown":
an `any` condition on that field fails, a `none` condition passes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass(slots=True)
class Spot:
    # --- raw ---
    dx_call: str
    freq_khz: float
    spotter: str
    time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    comment: str = ""
    source: str | None = None  # "rbn" (skimmer) | "cluster" (human); auto if None

    # --- enriched: frequency ---
    band: str | None = None  # "20m", "6m", ...
    mode: str | None = None  # "CW", "SSB", "FT8", "FT4", "RTTY", "DIGI", ...
    mode_group: str | None = None  # "CW" | "PHONE" | "DIGI"

    # --- enriched: DX station (CTY.DAT / lookup) ---
    dx_dxcc: int | None = None
    dx_cont: str | None = None
    dx_cq: int | None = None
    dx_itu: int | None = None
    dx_grid: str | None = None

    dx_state: str | None = None  # US state / VE province (CC11)

    # --- from the cluster (CC11) ---
    node: str | None = None  # cluster node the spot came through
    spotter_state: str | None = None
    spotter_grid: str | None = None

    # --- enriched: spotter ---
    spotter_dxcc: int | None = None
    spotter_cont: str | None = None
    spotter_cq: int | None = None
    spotter_itu: int | None = None

    # --- logbook / award status (see needs.py) ---
    needs: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        self.dx_call = self.dx_call.strip().upper()
        # Skimmer spotters look like "W3LPL-#"; that marks the spot as RBN.
        # Strip it (and node SSIDs like "-2") so the spotter matches as a call.
        sp = self.spotter.strip().upper()
        skimmer = sp.endswith("-#")
        if "-" in sp:
            sp = sp.split("-", 1)[0]
        self.spotter = sp
        if self.source is None:
            self.source = "rbn" if skimmer else "cluster"
        else:
            self.source = self.source.strip().lower()
        if self.dx_grid:
            self.dx_grid = self.dx_grid.strip().upper()
