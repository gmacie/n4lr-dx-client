"""Type-ahead search for DXCC entities: by prefix or by country name.

"VP8" finds the Falklands and the other VP8 entities, "falk" finds the
Falklands, "isl" finds every "... Is." entity. A full callsign ("VP8PJ")
can also be resolved through CTY.DAT when a lookup is given.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Iterable


@dataclass(frozen=True)
class EntityItem:
    code: int
    label: str  # "VP8 Falkland Is."
    name: str
    prefixes: tuple[str, ...]  # single prefixes, e.g. ("VP8", "LU")
    ranges: tuple[tuple[str, str], ...]  # ("VA", "VG")


def _expand(arrl_prefix: str) -> tuple[list[str], list[tuple[str, str]]]:
    """'VA-VG,VO,VY' -> (['VA', 'VG', 'VO', 'VY'], [('VA', 'VG')]); '3B6,7' -> 3B6, 3B7."""
    singles, ranges, last = [], [], ""
    for tok in (arrl_prefix or "").upper().replace(" ", "").split(","):
        if not tok:
            continue
        if "-" in tok:
            a, b = tok.split("-", 1)
            if len(b) < len(a):  # "AA-K" style shorthand
                b = a[: len(a) - len(b)] + b
            ranges.append((a, b))
            singles += [a, b]
            last = a
        elif re.fullmatch(r"\d+", tok) and last:  # "3B6,7" -> 3B7
            singles.append(last[: len(last) - len(tok)] + tok)
        else:
            singles.append(tok)
            last = tok
    return singles, ranges


def build(entities: Iterable, prefix_for: Callable[[int], str | None] = lambda c: None) -> list[EntityItem]:
    items = []
    for e in entities:
        singles, ranges = _expand(e.prefix)
        main = prefix_for(e.code) or (singles[0] if singles else "")
        main = main.split("/")[0]  # CTY.DAT's "VP8/g" -> "VP8"
        pfx = tuple(dict.fromkeys([main.upper()] + singles))
        items.append(EntityItem(e.code, f"{main} {e.name}".strip(), e.name, pfx, tuple(ranges)))
    return sorted(items, key=lambda i: i.label)


def _in_range(q: str, a: str, b: str) -> bool:
    n = len(a)
    return len(q) >= n and len(a) == len(b) and a <= q[:n] <= b


def search(items: list[EntityItem], query: str, limit: int = 12,
           lookup: Callable[[str], int | None] | None = None) -> list[EntityItem]:
    q = (query or "").strip().upper()
    if not q:
        return []
    ranked: dict[int, tuple[int, EntityItem]] = {}

    def add(rank: int, item: EntityItem) -> None:
        if item.code not in ranked or rank < ranked[item.code][0]:
            ranked[item.code] = (rank, item)

    if lookup is not None and re.fullmatch(r"[A-Z0-9/]+", q) and any(ch.isdigit() for ch in q):
        code = lookup(q)
        for it in items:
            if it.code == code:
                add(0, it)
    # "VE3" / "VE": looks like a callsign prefix; "falk" / "isl": a country name
    callish = len(q) <= 2 or any(ch.isdigit() for ch in q)
    for it in items:
        name = it.name.upper()
        if q in it.prefixes:
            add(0, it)
        elif any(p.startswith(q) for p in it.prefixes):
            add(1, it)
        elif callish and (any(q.startswith(p) for p in it.prefixes if p)
                          or any(_in_range(q, a, b) for a, b in it.ranges)):
            add(2, it)
        elif name.startswith(q):
            add(3, it)
        elif any(w.startswith(q) for w in re.split(r"[\s&.()/-]+", name)):
            add(4, it)
        elif q in name:
            add(5, it)
    out = sorted(ranked.values(), key=lambda ri: (ri[0], ri[1].label))
    return [it for _, it in out[:limit]]


def find_goto(rows: list, text: str) -> int | None:
    """Where Go to lands in the shown rows (name, prefix, have): the first
    prefix starting with the text, else the first country starting with it,
    else the first country containing it."""
    t = text.strip().upper()
    if not t:
        return None
    for test in (lambda r: r[1].upper().startswith(t), lambda r: r[0].upper().startswith(t),
                 lambda r: t in r[0].upper()):
        for i, r in enumerate(rows):
            if test(r):
                return i
    return None
