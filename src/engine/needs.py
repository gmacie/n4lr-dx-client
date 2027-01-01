"""Vocabulary for the `needs` condition.

The NeedsProvider (status.py) compares a spot with your logbook and
returns the set of these tags that apply. Triggers then filter on them,
e.g. {"needs": {"any": ["new_band_dxcc"]}}.

"Confirmed" means LoTW QSL_RCVD=Y or a paper card. "Worked" means any QSO
in the logbook, confirmed or not. Only *current* DXCC entities ever get a
DXCC tag.
"""

# --- DXCC -------------------------------------------------------------
NEW_DXCC = "new_dxcc"  # entity never worked at all (all-time new one)
UNCONFIRMED_DXCC = "unconfirmed_dxcc"  # worked, but not confirmed on any band
NEW_BAND_DXCC = "new_band_dxcc"  # entity not confirmed on this band (Challenge slot)
NEW_MODE_DXCC = "new_mode_dxcc"  # entity not confirmed on this mode group (CW/PHONE/DIGI)
WORKED_MODE_DXCC = "worked_mode_dxcc"  # ...but worked on this mode group (e.g. your ADIF import)

# --- Grids (spot needs a grid; VE7CC-style clusters supply one) --------
NEW_GRID = "new_grid"  # grid not confirmed on any band
NEW_BAND_GRID = "new_band_grid"  # grid not confirmed on this band (VUCC)
NEW_FFMA_GRID = "new_ffma_grid"  # 6m, one of the 488 FFMA grids, not confirmed

# --- WAS (the spot needs a US state: CC Cluster's CC11 spots carry one) --
NEW_STATE = "new_state"  # a state not confirmed on any band (LoTW or paper card)
NEW_BAND_STATE = "new_band_state"  # a state not confirmed on this band

# --- DX Marathon (calendar year, worked counts, no confirmation) -------
NEW_MARATHON_DXCC = "new_marathon_dxcc"  # entity not worked yet this year
NEW_MARATHON_ZONE = "new_marathon_zone"  # CQ zone not worked yet this year
# the Marathon Challenge: not worked yet this year on this band (80-10 m)
NEW_MARATHON_BAND_DXCC = "new_marathon_band_dxcc"
NEW_MARATHON_BAND_ZONE = "new_marathon_band_zone"

ALL = frozenset(
    {
        NEW_DXCC,
        UNCONFIRMED_DXCC,
        NEW_BAND_DXCC,
        NEW_MODE_DXCC,
        WORKED_MODE_DXCC,
        NEW_GRID,
        NEW_BAND_GRID,
        NEW_FFMA_GRID,
        NEW_MARATHON_DXCC,
        NEW_MARATHON_ZONE,
        NEW_MARATHON_BAND_DXCC,
        NEW_MARATHON_BAND_ZONE,
        NEW_STATE,
        NEW_BAND_STATE,
    }
)
