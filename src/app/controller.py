"""Controller: cluster spots in, table rows out. No UI code.

  on_spot(spot)      enrich -> triggers -> SpotRow; returns alerts
  visible_rows()     what the table should show right now:
                     highlighted rows pinned on top (as long as spots are kept),
                     then everything else, newest first, after the view
                     filters (bands, matched-only, LoTW-only)
  dirty              set when the table needs redrawing; the UI redraws
                     on a timer, not per spot, so contests don't choke it
"""

from __future__ import annotations

import itertools
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable

from engine import Alert, CtyDat, FilterEngine, NeedsProvider, Spot, Trigger, enrich
from engine.geo import bearing_distance, grid_to_latlon
from services.lotw_users import LotwUsers

ALL_BANDS = ("160m", "80m", "60m", "40m", "30m", "20m", "17m", "15m", "12m", "10m", "6m", "4m", "2m")


def text_color_for(bg: str | None) -> str | None:
    """Black or white text, whichever reads better on `bg` ("#RRGGBB")."""
    if not bg or not bg.startswith("#") or len(bg) != 7:
        return None
    r, g, b = (int(bg[i : i + 2], 16) for i in (1, 3, 5))
    return "#000000" if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else "#FFFFFF"


@dataclass
class SpotRow:
    key: int
    spot: Spot
    hits: tuple[str, ...]  # trigger ids, in trigger order
    color: str | None  # row background from the first trigger with a highlight
    text_color: str | None
    bold: bool
    show_always: bool  # ignores the band filter (watch / voice)
    lotw: str | None  # "active" | "stale" | None
    prefix: str  # DXCC column, e.g. "EY"
    country: str
    arrived: float = field(default_factory=time.monotonic)
    deg: float | None = None  # short-path bearing from your grid
    km: float | None = None  # distance from your grid

    @property
    def highlighted(self) -> bool:
        return self.color is not None



# One DXCC label per spot: an all-time new one (ATNO) says ATNO, not also
# ATNO MODE and Challenge; a needed mode says ATNO MODE, not also Challenge.
SUPERSEDES = {"atno": ("atno_mode", "challenge"), "atno_mode": ("challenge",)}


# how ATNO MODE names the spot's mode in the Alerts column: ATNO CW, ATNO SSB, ATNO DIGI
MODE_WORD = {"CW": "CW", "PHONE": "SSB", "DIGI": "DIGI"}


def alert_label(trigger_id: str, name: str, spot: Spot) -> str:
    """The Alerts column name. ATNO MODE says the spot's mode (ATNO CW); ATNO
    and ATNO MODE get " - W" when you've worked it but not confirmed it (from
    your ADIF import or LoTW's QSO list)."""
    if trigger_id == "atno" and "unconfirmed_dxcc" in spot.needs:
        return f"{name} - W"
    if trigger_id == "atno_mode":
        word = MODE_WORD.get(spot.mode_group or "")
        label = f"ATNO {word}" if word else name
        return f"{label} - W" if "worked_mode_dxcc" in spot.needs else label
    return name


def supersede(hits: list[Trigger]) -> list[Trigger]:
    ids = {t.id for t in hits}
    gone = {g for i in ids for g in SUPERSEDES.get(i, ())}
    return [t for t in hits if t.id not in gone] if gone else hits

class Controller:
    # Spots are kept for keep_minutes (Settings > Spot table), in memory only.
    # MAX_ROWS is just a safety cap for a very busy feed.
    MAX_ROWS = 20000

    def __init__(
        self,
        triggers: list[Trigger],
        cty: CtyDat | None = None,
        needs: NeedsProvider | None = None,
        lotw_users: LotwUsers | None = None,
        pinned_minutes: float | None = None,  # None: as long as spots are kept
        clock: Callable[[], float] = time.monotonic,
        home_grid: str | None = None,
        keep_minutes: float = 20,
        history=None,  # app.history.History: spots for calls you're tracking
    ):
        self.history = history
        self.cty = cty
        self.needs = needs
        self.lotw_users = lotw_users if lotw_users is not None else LotwUsers()  # an empty list is still THE list
        self.keep_s = keep_minutes * 60
        # highlights stay pinned on top for as long as spots are kept (0.9.16; was 15 minutes,
        # so with 20-minute keeping, 15-20-minute-old highlights showed below the line)
        self._pin_follows_keep = pinned_minutes is None
        self.pinned_s = self.keep_s if pinned_minutes is None else pinned_minutes * 60
        self._clock = clock
        self._keys = itertools.count(1)
        self.rows: deque[SpotRow] = deque(maxlen=self.MAX_ROWS)
        self.pinned: list[SpotRow] = []
        self.blocklist = None  # app.blocklist.BlockList
        self.blocked_count = 0
        self._arrivals: deque[float] = deque()
        self.dirty = False

        # view filters
        self.bands: set[str] = set(ALL_BANDS)
        self.matched_only = False
        self.lotw_only = False
        self.search = ""  # substring of call, DXCC prefix or country

        self.engine = FilterEngine(triggers, clock=clock)
        self.home: tuple[float, float] | None = None
        self.set_home_grid(home_grid)
        self.my_cont: str | None = None  # your continent (set_my_call): a pinned line keeps a spot heard there

    def set_my_call(self, call: str | None) -> None:
        """Your continent, from your callsign (CTY.DAT), for the pinned lines."""
        hit = self.cty.lookup(call.split("-")[0]) if (self.cty and call) else None
        self.my_cont = hit.cont if hit is not None else None

    def _keeps(self, old: SpotRow, new: Spot) -> bool:
        """Should a pinned line stay as it is, rather than show this newer spot?
        Yes when the old one was spotted on your continent and the new one wasn't:
        a spotter near you hearing the station says more about your chances
        than a far-away skimmer. (The new spot still shows in the list below.)"""
        mine = self.my_cont
        return bool(mine) and old.spot.spotter_cont == mine and new.spotter_cont != mine

    def set_home_grid(self, grid: str | None) -> None:
        """Where bearings and distances are measured from."""
        try:
            self.home = grid_to_latlon(grid) if grid else None
        except ValueError:
            self.home = None

    # ------------------------------------------------------------ triggers

    @property
    def triggers(self) -> tuple[Trigger, ...]:
        return self.engine.triggers

    def set_trigger_enabled(self, trigger_id: str, enabled: bool) -> None:
        ts = list(self.engine.triggers)
        for t in ts:
            if t.id == trigger_id:
                t.enabled = enabled
        self.engine.load(ts)
        self.restyle()

    def set_triggers(self, triggers: list[Trigger]) -> None:
        """Swap in a whole new trigger list (the Alarms tab)."""
        self.engine.load(list(triggers))
        self.restyle()

    def replace_trigger(self, new: Trigger) -> None:
        """Swap in an edited trigger (same id), keep its place in the order."""
        self.engine.load([new if t.id == new.id else t for t in self.engine.triggers])
        self.restyle()

    def restyle(self) -> None:
        """Re-check the rows already shown: after a trigger change, a LoTW
        sync (new needs), a new CTY.DAT or a new home grid."""
        for coll in (self.rows, self.pinned):
            for i, r in enumerate(coll):
                enrich(r.spot, self.cty, self.needs)
                coll[i] = self._make_row(r.spot, [t for t in self.engine.matching(r.spot)], key=r.key,
                                         arrived=r.arrived)  # keeps its age (list time, pinned time)
        self.pinned = [r for r in self.pinned if r.highlighted]
        self.dirty = True

    @staticmethod
    def trigger_color(t: Trigger) -> str | None:
        for a in t.actions:
            if isinstance(a, dict) and a.get("type") == "highlight":
                return a.get("color")
        return None

    # ------------------------------------------------------------ spots

    def on_spot(self, spot: Spot) -> tuple[Alert, ...]:
        if self.blocklist is not None and self.blocklist.blocks(spot):
            self.blocked_count += 1  # dropped before anything sees it: no row, no alert
            return ()
        enrich(spot, self.cty, self.needs)
        result = self.engine.process(spot)
        row = self._make_row(spot, list(result.hits))
        if self.history is not None and result.hits:
            self.history.record_spot(spot, list(result.hits), row.country or None)
        self.rows.appendleft(row)
        self._drop_old()
        if row.highlighted:
            # a newer spot of the same call/band replaces the pinned one, unless the pinned one
            # was heard on your continent and this one wasn't (its time isn't changed either way)
            same = [p for p in self.pinned if p.spot.dx_call == spot.dx_call and p.spot.band == spot.band]
            if not any(self._keeps(p, spot) for p in same):
                self.pinned = [p for p in self.pinned if p not in same]
                self.pinned.insert(0, row)
        self._arrivals.append(self._clock())
        self.dirty = True
        return result.alerts

    def set_keep_minutes(self, minutes: float) -> None:
        """How long spots stay in the list (Settings > Spot table)."""
        self.keep_s = float(minutes) * 60
        if self._pin_follows_keep:
            self.pinned_s = self.keep_s
        self._drop_old()
        self.dirty = True

    def _drop_old(self) -> None:
        """Forget spots older than keep_s (oldest are at the right)."""
        cutoff = self._clock() - self.keep_s
        while self.rows and self.rows[-1].arrived < cutoff:
            self.rows.pop()

    def _make_row(self, spot: Spot, hits: list[Trigger], key: int | None = None,
                  arrived: float | None = None) -> SpotRow:
        hits = supersede(hits)
        color = next((c for t in hits if (c := self.trigger_color(t))), None)
        acts = [a.get("type") for t in hits for a in t.actions if isinstance(a, dict)]
        hit = self.cty.lookup(spot.dx_call) if self.cty else None
        deg = km = None
        if self.home is not None:
            where = None
            if spot.dx_grid:  # the spot's grid is more precise than the country's centre
                try:
                    where = grid_to_latlon(spot.dx_grid)
                except ValueError:
                    pass
            if where is None and hit is not None:
                where = (hit.lat, hit.lon)
            if where is not None:
                deg, km = bearing_distance(*self.home, *where)
        return SpotRow(
            key=key or next(self._keys),
            spot=spot,
            hits=tuple(t.id for t in hits),
            color=color,
            text_color=text_color_for(color),
            bold="bold" in acts,
            show_always="show_always" in acts,
            lotw=self.lotw_users.status(spot.dx_call),
            prefix=hit.entity.primary if hit else "",
            country=hit.entity.name if hit else "",
            arrived=self._clock() if arrived is None else arrived,
            deg=deg,
            km=km,
        )

    def set_blocklist(self, bl) -> None:
        """Use this block list, and drop rows it now blocks."""
        self.blocklist = bl
        keep = lambda r: not bl.blocks(r.spot)  # noqa: E731
        self.rows = deque((r for r in self.rows if keep(r)), maxlen=self.MAX_ROWS)
        self.pinned = [r for r in self.pinned if keep(r)]
        self.dirty = True

    def delete(self, key: int) -> None:
        self.rows = deque((r for r in self.rows if r.key != key), maxlen=self.MAX_ROWS)
        self.pinned = [r for r in self.pinned if r.key != key]
        self.dirty = True

    def clear(self) -> None:
        self.rows.clear()
        self.pinned.clear()
        self.dirty = True

    # ------------------------------------------------------------ view

    def _passes(self, r: SpotRow) -> bool:
        if not r.show_always and r.spot.band not in self.bands:
            return False
        if self.matched_only and not r.hits:
            return False
        if self.lotw_only and r.lotw is None and not r.show_always:
            return False
        if self.search:
            q = self.search.upper()
            if q not in r.spot.dx_call and q not in r.prefix.upper() and q not in r.country.upper():
                return False
        return True

    def reset_filters(self) -> None:
        self.bands = set(ALL_BANDS)
        self.matched_only = self.lotw_only = False
        self.search = ""
        self.dirty = True

    def visible_rows(self, limit: int = 200) -> list[SpotRow]:
        """Pinned highlights first, then the newest spots that pass the
        filters. Search and band filters look through every kept spot."""
        self._drop_old()
        now = self._clock()
        self.pinned = [r for r in self.pinned if now - r.arrived < self.pinned_s]
        pinned_keys = {r.key for r in self.pinned}
        top = [r for r in self.pinned if self._passes(r)]
        rest = [r for r in self.rows if r.key not in pinned_keys and self._passes(r)]
        return (top + rest)[:limit]

    def rate_per_min(self) -> int:
        now = self._clock()
        while self._arrivals and now - self._arrivals[0] > 60:
            self._arrivals.popleft()
        return len(self._arrivals)
