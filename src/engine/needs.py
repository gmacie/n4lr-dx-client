"""Vocabulary for the `needs` condition.

A status provider (built later, from LoTW / your log / grid tracking) looks
at a spot and returns the set of these tags that apply. Triggers then filter
on them with {"needs": {"any": [...]}}.

Keeping these as plain strings means a trigger file stays readable and
new tags can be added without touching the matcher.
"""

NEW_DXCC = "new_dxcc"  # never worked this entity
NEW_BAND_DXCC = "new_band_dxcc"  # entity new on this band
NEW_MODE_DXCC = "new_mode_dxcc"  # entity new on this mode group
UNCONFIRMED_DXCC = "unconfirmed_dxcc"  # worked but not confirmed (LoTW)
NEW_GRID = "new_grid"  # grid never worked
NEW_BAND_GRID = "new_band_grid"  # grid new on this band (FFMA / VUCC)
NEW_MARATHON_DXCC = "new_marathon_dxcc"  # new entity for DX Marathon this year
NEW_MARATHON_ZONE = "new_marathon_zone"  # new CQ zone for DX Marathon this year

ALL = frozenset(
    {
        NEW_DXCC,
        NEW_BAND_DXCC,
        NEW_MODE_DXCC,
        UNCONFIRMED_DXCC,
        NEW_GRID,
        NEW_BAND_GRID,
        NEW_MARATHON_DXCC,
        NEW_MARATHON_ZONE,
    }
)
