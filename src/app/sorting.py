"""Sorting Live Spots by a column (click a heading).

Numeric columns sort as numbers (bands in frequency order); the rest
sort by the text shown in the column. Blank values always go last, in
either direction. The sort is stable, so ties stay newest first.
"""

from __future__ import annotations

from typing import Callable

from .controller import SpotRow


def sort_value(key: str, r: SpotRow, shown: Callable[[str, SpotRow], object]):
    s = r.spot
    if key == "time":
        return s.time.timestamp()
    if key in ("freq", "band"):
        return s.freq_khz
    if key == "dx_call":
        return s.dx_call.upper()
    if key == "deg":
        return r.deg
    if key == "dist":
        return r.km
    v = shown(key, r)
    if key in ("dx_cq", "dx_itu"):
        try:
            return int(v)
        except (TypeError, ValueError):
            return None
    return str(v).upper() if v not in (None, "") else None


def sort_rows(rows: list[SpotRow], key: str | None, desc: bool,
              shown: Callable[[str, SpotRow], object]) -> list[SpotRow]:
    if not key:
        return rows
    keyed = [(sort_value(key, r, shown), r) for r in rows]
    have = [kr for kr in keyed if kr[0] is not None]
    blank = [r for v, r in keyed if v is None]
    have.sort(key=lambda kr: kr[0], reverse=desc)
    return [r for _, r in have] + blank


def next_state(current: str | None, desc: bool, clicked: str) -> tuple[str | None, bool]:
    """Click: up, then down, then back to newest first."""
    if current != clicked:
        return clicked, False
    if not desc:
        return clicked, True
    return None, False
