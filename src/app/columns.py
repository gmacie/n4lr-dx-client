"""The Live Spots column list: which columns are shown, and in what order."""

from __future__ import annotations


def clean(order: list[str], known: list[str]) -> list[str]:
    """Known keys only, no repeats, order kept."""
    seen, out = set(), []
    for k in order:
        if k in known and k not in seen:
            seen.add(k)
            out.append(k)
    return out


def move(order: list[str], key: str, step: int) -> list[str]:
    """Move a shown column left (-1) or right (+1)."""
    out = list(order)
    if key not in out:
        return out
    i = out.index(key)
    j = i + step
    if 0 <= j < len(out):
        out[i], out[j] = out[j], out[i]
    return out


def toggle(order: list[str], key: str, on: bool) -> list[str]:
    """Show (added at the right-hand end) or hide a column. The last column
    can't be hidden."""
    if on:
        return order if key in order else order + [key]
    rest = [k for k in order if k != key]
    return rest or order


def rows(order: list[str], known: list[str]) -> list[tuple[str, bool]]:
    """For the Settings list: shown columns in their order, then the hidden
    ones in the standard order."""
    shown = clean(order, known)
    return [(k, True) for k in shown] + [(k, False) for k in known if k not in shown]
