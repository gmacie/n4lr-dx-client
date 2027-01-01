"""Your logbook state: what's worked and what's confirmed.

Fed from LoTW reports (ADIF) and a paper-card CSV. It keeps only the
sets the filters need, not every QSO, so it's small and fast to check.

DXCC is always keyed by ARRL entity number. Counts only include *current*
entities, so an old QSO with a deleted entity can't inflate the total.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from .accounts import Account
from .adif import parse_adif
from .dxcc import DxccList, default_list
from .states import was_state

# ARRL DXCC Challenge bands (60m is not part of the Challenge).
CHALLENGE_BANDS = ("160m", "80m", "40m", "30m", "20m", "17m", "15m", "12m", "10m", "6m")

# The CQ zone of a call from CTY.DAT, for DX Marathon zones when the QSO
# record has none (LoTW only gives the other station's CQZ once it's
# confirmed). The app sets it once CTY.DAT is loaded: call -> zone or None.
ZONE_OF = None
MARATHON_ZONES = 40
# CQ DX Marathon: 160 through 6 meters, 60m and the WARC bands included; 2m and up don't count
MARATHON_BANDS = ("160m", "80m", "60m", "40m", "30m", "20m", "17m", "15m", "12m", "10m", "6m")


# the DX Marathon Challenge: the same countries and zones, counted again on each of these bands
MARATHON_CHALLENGE_BANDS = ("80m", "40m", "30m", "20m", "17m", "15m", "12m", "10m")


def marathon_band(band: str | None) -> bool:
    """Does a QSO on this band count for the Marathon? (No band given: yes.)"""
    return band is None or band in MARATHON_BANDS


def _zone_of(call: str | None) -> int | None:
    if not call or ZONE_OF is None:
        return None
    try:
        z = ZONE_OF(call)
    except Exception:  # noqa: BLE001 (a bad call: no zone)
        return None
    return z if isinstance(z, int) and 1 <= z <= MARATHON_ZONES else None

_GRID4 = re.compile(r"^[A-R]{2}[0-9]{2}$")
_PHONE_MODES = {"SSB", "USB", "LSB", "AM", "FM", "PHONE", "DIGITALVOICE", "C4FM", "DSTAR"}


_BANDS = {
    "2190m", "630m", "560m", "160m", "80m", "60m", "40m", "30m", "20m", "17m", "15m", "12m", "10m",
    "8m", "6m", "5m", "4m", "2m", "1.25m", "70cm", "33cm", "23cm", "13cm", "9cm", "6cm", "3cm",
}


_CREDIT_MODE = {"DXCC-CW": "CW", "DXCC-PH": "PHONE", "DXCC-RTTY": "DIGI"}
_CREDIT_BAND = {
    "DXCC-160": "160m", "DXCC-80": "80m", "DXCC-40": "40m", "DXCC-30": "30m", "DXCC-20": "20m",
    "DXCC-17": "17m", "DXCC-15": "15m", "DXCC-12": "12m", "DXCC-10": "10m", "DXCC-6": "6m", "DXCC-2": "2m",
}


def norm_band(band: str | None) -> str | None:
    """ADIF band name -> "20m" style, or None if it isn't a real band."""
    if not band:
        return None
    b = band.strip().lower()
    return b if b in _BANDS else None


def mode_group_of(mode: str | None, lotw_group: str | None = None) -> str | None:
    """CW / PHONE / DIGI. LoTW's own APP_LOTW_MODEGROUP wins when present."""
    if lotw_group:
        g = lotw_group.strip().upper()
        return {"CW": "CW", "PHONE": "PHONE", "DATA": "DIGI", "IMAGE": "DIGI"}.get(g)
    if not mode:
        return None
    m = mode.strip().upper()
    if m == "CW":
        return "CW"
    if m in _PHONE_MODES:
        return "PHONE"
    return "DIGI"


def norm_grid(g: str | None) -> str | None:
    if not g:
        return None
    g = g.strip().upper()[:4]
    return g if _GRID4.match(g) else None


def _parse_date(s: str | None) -> date | None:
    if not s:
        return None
    s = s.strip()
    for fmt in ("%Y%m%d", "%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


@dataclass
class Logbook:
    # Which award account grid credit is shown for (see accounts.py).
    # None = every QSO counts, wherever you were.
    account: Account | None = None
    dxcc_list: DxccList = field(default_factory=default_list, repr=False)

    confirmed_dxcc: set[int] = field(default_factory=set)
    confirmed_band: set[tuple[int, str]] = field(default_factory=set)
    confirmed_mode: set[tuple[int, str]] = field(default_factory=set)
    worked_dxcc: set[int] = field(default_factory=set)
    worked_band: set[tuple[int, str]] = field(default_factory=set)
    worked_mode: set[tuple[int, str]] = field(default_factory=set)  # (dxcc, CW / PHONE / DIGI)
    # paper cards from your logger's ADIF (QSL_RCVD Y or V), kept apart from the
    # LoTW ones so the tabs can mark them (✓*); they count as confirmed everywhere
    paper_dxcc: set[int] = field(default_factory=set)
    paper_band: set[tuple[int, str]] = field(default_factory=set)
    paper_mode: set[tuple[int, str]] = field(default_factory=set)
    # your logger's ADIF file, last imported: {"file", "when", "qsos"} (the "W" marks)
    adif_import: dict | None = None
    # grids by the grid YOU were in: {my_grid4 or "": {band: {grid4}}}
    grids_confirmed_by_loc: dict[str, dict[str, set[str]]] = field(
        default_factory=lambda: defaultdict(lambda: defaultdict(set)))
    grids_worked_by_loc: dict[str, dict[str, set[str]]] = field(
        default_factory=lambda: defaultdict(lambda: defaultdict(set)))
    # grid credits imported by hand (e.g. paper cards on LoTW's VUCC credits page),
    # per account name: {account: {band: {grid4}}}
    grids_imported: dict[str, dict[str, set[str]]] = field(
        default_factory=lambda: defaultdict(lambda: defaultdict(set)))
    # grids confirmed by a paper card in your ADIF import, by the grid you were in
    # (MY_GRIDSQUARE, "" when the file doesn't say): {my_grid4: {band: {grid4}}}
    paper_grids_by_loc: dict[str, dict[str, set[str]]] = field(
        default_factory=lambda: defaultdict(lambda: defaultdict(set)))
    # who sent each paper-card grid, like grid_credit
    paper_grid_credit: dict[str, dict[str, dict[str, list]]] = field(
        default_factory=lambda: defaultdict(lambda: defaultdict(dict)))
    marathon_dxcc: dict[int, set[int]] = field(default_factory=lambda: defaultdict(set))
    marathon_zones: dict[int, set[int]] = field(default_factory=lambda: defaultdict(set))
    # the Marathon Challenge (80-10 m): year -> {(dxcc or zone, band)}
    marathon_band_dxcc: dict[int, set[tuple[int, str]]] = field(default_factory=lambda: defaultdict(set))
    marathon_band_zones: dict[int, set[tuple[int, str]]] = field(default_factory=lambda: defaultdict(set))
    marathon_version: int = 2  # below 2: no band data yet; the saved LoTW files are read again once
    # WAS (engine/states.py): the other station's state, US / KL7 / KH6 QSOs only, DC as MD.
    # (state, slot, place): slot "" = Mixed, else a band or mode group; place = where YOU were,
    # "N4LR/MS" (station call / your state, LoTW's STATION_CALLSIGN and MY_STATE; "" = not known).
    state_worked: set[tuple[str, str, str]] = field(default_factory=set)
    state_confirmed: set[tuple[str, str, str]] = field(default_factory=set)  # LoTW
    state_paper: set[tuple[str, str, str]] = field(default_factory=set)  # paper card in your ADIF
    states_version: int = 2  # below 2 (saved by 0.9.32 test builds): no places; startup re-reads them
    # the WAS count's place ("N4LR/MS"), like a LoTW WAS award account; None = every place
    was_place: str | None = None

    # DXCC entity of your DXCC award record (291 for a US station). When set,
    # LoTW QSLs made from a station location in another entity don't count
    # toward DXCC, matching how LoTW counts them.
    dxcc_entity: int | None = None
    dxcc_account_id: int | None = None  # LoTW DXCC award account (ac_acct), if you have several

    # LoTW bookmarks for incremental downloads
    lotw_last_qsl: str | None = None
    lotw_last_qso_rx: str | None = None
    last_sync: str | None = None  # when LoTW was last synced, for display

    # who confirmed each grid, for the FFMA/VUCC lists:
    # {my_grid4 or "": {band: {grid4: [call, "YYYY-MM-DD"]}}}, earliest QSO kept
    grid_credit: dict[str, dict[str, dict[str, list]]] = field(
        default_factory=lambda: defaultdict(lambda: defaultdict(dict)))

    # ------------------------------------------------------------ grids per account

    def _merge(self, by_loc) -> dict[str, set[str]]:
        out: dict[str, set[str]] = defaultdict(set)
        for loc, bands in by_loc.items():
            if self.account is None or self.account.includes(loc):
                for b, gs in bands.items():
                    out[b] |= gs
        return out

    def touch(self) -> None:
        """Mark grid data changed (done automatically by the add/import methods)."""
        self._rev = getattr(self, "_rev", 0) + 1

    def _cached(self, key: str, build):
        stamp = (getattr(self, "_rev", 0), self.account)
        cache = self.__dict__.setdefault("_cache", {})
        hit = cache.get(key)
        if hit is None or hit[0] != stamp:
            hit = (stamp, build())
            cache[key] = hit
        return hit[1]

    @property
    def confirmed_grids(self) -> dict[str, set[str]]:
        """{band: grids} confirmed for the current account (LoTW + imported).
        Cached: rebuilt only when the logbook or the account changes."""

        def build():
            out = self._lotw_grids()
            for b, gs in self._merge(self.paper_grids_by_loc).items():  # paper cards count too
                out[b] |= gs
            return out

        return self._cached("confirmed_grids", build)

    def _lotw_grids(self) -> dict[str, set[str]]:
        """{band: grids} confirmed by LoTW (and hand-imported credits), not paper."""
        out = self._merge(self.grids_confirmed_by_loc)
        if self.account is not None:
            for b, gs in self.grids_imported.get(self.account.name, {}).items():
                out[b] |= gs
        return out

    def paper_grids(self, band: str) -> set[str]:
        """Grids on `band` confirmed only by a paper card, not (yet) by LoTW (✓*)."""
        return self._cached(f"paper_grids_{band}", lambda: set(self._merge(self.paper_grids_by_loc).get(band, set()))
                            - set(self._lotw_grids().get(band, set())))

    def compare_grids(self, band: str, text: str) -> dict[str, list[str]]:
        """Compare the app's confirmed grids on `band` with a grid list pasted
        from LoTW (its VUCC or FFMA page). {"only_app": [...], "only_lotw": [...],
        "same": n}. Your own account's grids are ignored on the LoTW side, as
        they show up in the account name (N4LR-EM50)."""
        found = {m.upper() for m in re.findall(r"\b([A-Ra-r]{2}[0-9]{2})(?![0-9])", text)}
        if self.account is not None:
            found -= {g.upper() for g in self.account.grids} - set(self.confirmed_grids.get(band, set()))
        ours = set(self.confirmed_grids.get(band, set()))
        return {"only_app": sorted(ours - found), "only_lotw": sorted(found - ours), "same": len(ours & found)}

    @property
    def all_confirmed_grids(self) -> frozenset[str]:
        """Every confirmed grid on any band, for the current account."""
        return self._cached("all_confirmed", lambda: frozenset().union(*self.confirmed_grids.values()))

    @property
    def worked_grids(self) -> dict[str, set[str]]:
        def build():
            out = self._merge(self.grids_worked_by_loc)
            for b, gs in self.confirmed_grids.items():
                out[b] |= gs
            return out

        return self._cached("worked_grids", build)

    def grid_details(self, band: str) -> dict[str, tuple[str, str]]:
        """{grid: (call, "YYYY-MM-DD")} of the earliest confirming QSO on
        `band`, for the current account (a paper card when LoTW has none)."""
        out: dict[str, tuple[str, str]] = {}
        for loc, bands in self.paper_grid_credit.items():
            if self.account is not None and not self.account.includes(loc):
                continue
            for g, (c, d) in bands.get(band, {}).items():
                if g not in out or (d and (not out[g][1] or d < out[g][1])):
                    out[g] = (c, d)
        lotw: dict[str, tuple[str, str]] = {}
        for loc, bands in self.grid_credit.items():
            if self.account is not None and not self.account.includes(loc):
                continue
            for g, (c, d) in bands.get(band, {}).items():
                if g not in lotw or (d and (not lotw[g][1] or d < lotw[g][1])):
                    lotw[g] = (c, d)
        out.update(lotw)  # LoTW wins where it has the grid
        return out

    def import_grid_credits(self, account_name: str, band: str, text: str) -> int:
        """Add grid credits from pasted text (e.g. LoTW's VUCC Account Credits
        page). Every 4-char grid found in the text is added. Returns how many
        were new."""
        band = norm_band(band) or band
        found = {m.upper() for m in re.findall(r"\b([A-Ra-r]{2}[0-9]{2})(?![0-9])", text)}
        target = self.grids_imported[account_name][band]
        new = found - target
        target |= found
        self.touch()
        return len(new)

    # ------------------------------------------------------------ input

    def add_qso(
        self,
        *,
        dxcc: int | None,
        band: str | None,
        mode_group: str | None = None,
        confirmed: bool = False,
        qso_date: date | None = None,
        grids: list[str] | tuple[str, ...] = (),
        my_grid: str | None = None,
        cq_zone: int | None = None,
        dxcc_confirmed: bool | None = None,
        call: str | None = None,
        state: str | None = None,
        place: str = "",
    ) -> None:
        """`confirmed` covers grids and DXCC; `dxcc_confirmed`, if given,
        overrides it for DXCC only (QSL from a location outside your entity).
        `state` is the other station's (STATE), for WAS."""
        band = norm_band(band)
        if dxcc_confirmed is None:
            dxcc_confirmed = confirmed
        self.add_state(state, dxcc, band, mode_group, lotw=confirmed, place=place)

        if dxcc:  # 0 = /MM etc: no entity
            self.worked_dxcc.add(dxcc)
            if band:
                self.worked_band.add((dxcc, band))
            if mode_group:
                self.worked_mode.add((dxcc, mode_group))
            if dxcc_confirmed:
                self.confirmed_dxcc.add(dxcc)
                if band:
                    self.confirmed_band.add((dxcc, band))
                if mode_group:
                    self.confirmed_mode.add((dxcc, mode_group))
            if qso_date and marathon_band(band):
                self.marathon_dxcc[qso_date.year].add(dxcc)
                if band in MARATHON_CHALLENGE_BANDS:
                    self.marathon_band_dxcc[qso_date.year].add((dxcc, band))

        if qso_date and cq_zone and marathon_band(band):
            self.marathon_zones[qso_date.year].add(cq_zone)
            if band in MARATHON_CHALLENGE_BANDS:
                self.marathon_band_zones[qso_date.year].add((cq_zone, band))

        if band and grids:
            loc = norm_grid(my_grid) or ""
            for g in grids:
                g4 = norm_grid(g)
                if not g4:
                    continue
                self.grids_worked_by_loc[loc][band].add(g4)
                if confirmed:
                    self.grids_confirmed_by_loc[loc][band].add(g4)
                    if call:
                        when = qso_date.isoformat() if qso_date else ""
                        have = self.grid_credit[loc][band].get(g4)
                        if have is None or (when and (not have[1] or when < have[1])):
                            self.grid_credit[loc][band][g4] = [call.upper(), when]
            self.touch()

    def add_state(self, state: str | None, dxcc: int | None, band: str | None, mode_group: str | None,
                  *, lotw: bool = False, paper: bool = False, place: str = "") -> None:
        """One QSO for WAS: worked, and confirmed by LoTW or a paper card."""
        st = was_state(state, dxcc)
        if not st:
            return
        slots = [(st, "", place)] + [(st, x, place) for x in (norm_band(band), mode_group) if x]
        self.state_worked.update(slots)
        if lotw:
            self.state_confirmed.update(slots)
        if paper:
            self.state_paper.update(slots)

    def add_lotw_states(self, text: str) -> int:
        """Only the states from a LoTW confirmations file (lotw-confirmations.adi),
        for logbooks synced before LRspots kept them. Returns QSOs with a state."""
        _header, records = parse_adif(text)
        n = 0
        for r in records:
            if (r.get("QSL_RCVD") or "").upper() != "Y" or not r.get("STATE"):
                continue
            try:
                dxcc = int(r.get("DXCC") or 0)
            except ValueError:
                continue
            if was_state(r.get("STATE"), dxcc):
                self.add_state(r.get("STATE"), dxcc, r.get("BAND"),
                               mode_group_of(r.get("MODE"), r.get("APP_LOTW_MODEGROUP")), lotw=True,
                               place=place_of(r))
                n += 1
        self.states_version = 2
        self.touch()
        return n

    def _here(self, place: str) -> bool:
        """Does a QSO from `place` count for the WAS place picked? A place
        not known ("", or no state in it) counts everywhere, like grids."""
        if not self.was_place:
            return True
        return place == self.was_place or not place.partition("/")[2]

    def was_places(self) -> list[tuple[str, int]]:
        """The places your LoTW confirmations were made from, with how many
        states each has confirmed (Mixed), most first: [("N4LR/MS", 50), ...]."""
        per: dict[str, set[str]] = defaultdict(set)
        for s, x, p in self.state_confirmed | self.state_paper:
            if x == "" and p.partition("/")[2]:
                per[p].add(s)
        return sorted(((p, len(v)) for p, v in per.items()), key=lambda kv: (-kv[1], kv[0]))

    def was(self) -> dict:
        """WAS totals for the place picked: {"confirmed", "paper", "worked"} (Mixed)."""
        conf = {s for s, x in self._marks("conf") if x == ""}
        paper = {s for s, x in self._marks("paper") if x == ""} - conf
        worked = {s for s, x in self._marks("worked") if x == ""}
        return {"confirmed": len(conf | paper), "paper": len(paper), "worked": len(worked)}

    def _marks(self, kind: str) -> set[tuple[str, str]]:
        src = {"conf": self.state_confirmed, "paper": self.state_paper, "worked": self.state_worked}[kind]
        memo = self.__dict__.setdefault("_was_memos", {})
        key = (kind, len(src), self.was_place, getattr(self, "_rev", 0))
        if memo.get(kind, (None,))[0] != key:
            memo[kind] = (key, {(s, x) for s, x, p in src if self._here(p)})
        return memo[kind][1]

    def state_mark(self, state: str, slot: str = "") -> str:
        """"conf" (LoTW), "paper" (card), "worked", or "" for one state and
        column ("" = Mixed, a band like "20m", or CW / PHONE / DIGI), counting
        only QSOs from the WAS place picked (was_place)."""
        key = (state, slot)
        if key in self._marks("conf"):
            return "conf"
        if key in self._marks("paper"):
            return "paper"
        return "worked" if key in self._marks("worked") else ""

    def add_lotw_adif(self, text: str) -> int:
        """Add a LoTW report (lotwreport.adi). Returns records added."""
        header, records = parse_adif(text)
        for r in records:
            try:
                dxcc = int(r.get("DXCC") or 0)
            except ValueError:
                dxcc = 0
            grids = [g for g in (r.get("VUCC_GRIDS") or "").split(",") if g.strip()]
            if not grids and r.get("GRIDSQUARE"):
                grids = [r["GRIDSQUARE"]]
            try:
                cq = int(r.get("CQZ") or 0) or None
            except ValueError:
                cq = None
            if cq is None and dxcc:  # unconfirmed: LoTW has no CQZ for the other station
                cq = _zone_of(r.get("CALL"))
            confirmed = r.get("QSL_RCVD", "").upper() == "Y"
            dxcc_ok = confirmed
            my_dxcc = r.get("MY_DXCC")
            if confirmed and self.dxcc_entity and my_dxcc and my_dxcc.isdigit():
                dxcc_ok = int(my_dxcc) == self.dxcc_entity
            self.add_qso(
                call=r.get("CALL"),
                dxcc=dxcc,
                band=r.get("BAND"),
                mode_group=mode_group_of(r.get("MODE"), r.get("APP_LOTW_MODEGROUP")),
                confirmed=confirmed,
                dxcc_confirmed=dxcc_ok,
                qso_date=_parse_date(r.get("QSO_DATE")),
                grids=grids,
                my_grid=r.get("MY_GRIDSQUARE"),
                cq_zone=cq,
                state=r.get("STATE"),
                place=place_of(r),
            )
        last_qsl = header.get("APP_LOTW_LASTQSL")
        if last_qsl and (self.lotw_last_qsl is None or last_qsl > self.lotw_last_qsl):
            self.lotw_last_qsl = last_qsl
        last_rx = header.get("APP_LOTW_LASTQSORX")
        if last_rx and (self.lotw_last_qso_rx is None or last_rx > self.lotw_last_qso_rx):
            self.lotw_last_qso_rx = last_rx
        return len(records)

    def add_dxcc_credits_adif(self, text: str) -> int:
        """Add the DXCC award record (LoTW qslcards.php): every credit the
        ARRL has granted, from QSL cards *and* LoTW. Returns records added."""
        header, records = parse_adif(text)
        records = [r for r in records if "DXCC" in r]  # drops the APP_LoTW_EOF trailer
        ent = header.get("APP_LOTW_DXCCRECORD_ENTITY")
        if ent and ent.isdigit():
            self.dxcc_entity = int(ent)
        for r in records:
            try:
                dxcc = int(r.get("DXCC") or 0)
            except ValueError:
                continue
            if not dxcc:
                continue
            tokens = {t.strip().upper() for t in (r.get("APP_LOTW_CREDIT_GRANTED") or "").split(",") if t.strip()}
            if not tokens:
                continue
            self.worked_dxcc.add(dxcc)
            self.confirmed_dxcc.add(dxcc)
            for t in tokens:
                if t in _CREDIT_MODE:
                    self.confirmed_mode.add((dxcc, _CREDIT_MODE[t]))
                elif t in _CREDIT_BAND:
                    self.confirmed_band.add((dxcc, _CREDIT_BAND[t]))
                    self.worked_band.add((dxcc, _CREDIT_BAND[t]))
            # Challenge credit names no band in the token; the record's BAND does.
            band = norm_band(r.get("BAND"))
            if band and "DXCC-CHAL" in tokens:
                self.confirmed_band.add((dxcc, band))
                self.worked_band.add((dxcc, band))
        return len(records)

    def add_paper_cards_csv(self, text: str, cty) -> tuple[int, list[str]]:
        """Paper QSLs: CSV with columns callsign, prefix, band, date
        (optional: mode, dxcc). The entity comes from the `dxcc` column if
        given, else from looking up `prefix` (or the callsign) in CTY.DAT.
        Returns (cards added, problems)."""
        added, problems = 0, []
        for i, row in enumerate(csv.DictReader(io.StringIO(text)), start=2):
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            call = row.get("callsign", "")
            dxcc = None
            if row.get("dxcc"):
                try:
                    dxcc = int(row["dxcc"])
                except ValueError:
                    problems.append(f"line {i}: bad dxcc {row['dxcc']!r}")
                    continue
            else:
                hit = cty.lookup(row.get("prefix") or call) if cty else None
                dxcc = hit.dxcc if hit else None
            if not dxcc:
                problems.append(f"line {i}: can't tell the entity for {call or row.get('prefix')!r}")
                continue
            band = norm_band(row.get("band"))
            if not band:
                problems.append(f"line {i}: bad band {row.get('band')!r}")
                continue
            self.add_qso(
                dxcc=dxcc,
                band=band,
                mode_group=mode_group_of(row.get("mode")) if row.get("mode") else None,
                confirmed=True,
                qso_date=_parse_date(row.get("date")),
            )
            added += 1
        return added, problems

    # ------------------------------------------------------------ queries

    def _current(self, codes) -> set[int]:
        return {c for c in codes if self.dxcc_list.is_current(c)}

    def stats(self) -> dict:
        conf = self._current(self.confirmed_dxcc | self.paper_dxcc)
        all_band, all_mode = self.confirmed_band | self.paper_band, self.confirmed_mode | self.paper_mode
        slots = {(d, b) for d, b in all_band if b in CHALLENGE_BANDS and self.dxcc_list.is_current(d)}
        by_band = {b: len({d for d, bb in slots if bb == b}) for b in CHALLENGE_BANDS}
        by_mode = {
            m: len({d for d, mm in all_mode if mm == m and self.dxcc_list.is_current(d)})
            for m in ("CW", "PHONE", "DIGI")
        }
        slots_60 = {d for d, b in all_band if b == "60m" and self.dxcc_list.is_current(d)}
        return {
            "dxcc_confirmed": len(conf),
            "dxcc_by_mode": by_mode,
            "slots_60m": len(slots_60),
            "dxcc_worked": len(self._current(self.worked_dxcc)),
            "dxcc_total": len(self.dxcc_list.current()),
            "challenge_slots": len(slots),
            "challenge_by_band": by_band,
            "grids_6m_confirmed": len(cg6 := self.confirmed_grids.get("6m", set())),
            "ffma_confirmed": len(cg6 & _ffma()),
            "ffma_total": len(_ffma()),
            "account": self.account.name if self.account else None,
        }

    def band_matrix(self) -> dict[int, set[str]]:
        """{entity code: bands confirmed} for every *current* entity
        (entities with nothing confirmed get an empty set)."""
        out: dict[int, set[str]] = {e.code: set() for e in self.dxcc_list.current()}
        for d, b in self.confirmed_band | self.paper_band:
            if d in out:
                out[d].add(b)
        return out

    def paper_band_matrix(self) -> dict[int, set[str]]:
        """{entity: bands confirmed only by a paper card, not LoTW} (✓*)."""
        out: dict[int, set[str]] = {}
        for d, b in self.paper_band - self.confirmed_band:
            out.setdefault(d, set()).add(b)
        return out

    def paper_mode_matrix(self) -> dict[int, set[str]]:
        """Like paper_band_matrix, for the DXCC tab's columns."""
        out: dict[int, set[str]] = {}
        for d in self.paper_dxcc - self.confirmed_dxcc:
            out.setdefault(d, set()).add("MIXED")
        for d, m in self.paper_mode - self.confirmed_mode:
            out.setdefault(d, set()).add(m)
        return out

    def is_confirmed(self, dxcc: int) -> bool:
        return dxcc in self.confirmed_dxcc or dxcc in self.paper_dxcc

    def add_worked_adif(self, text: str, cty=None, *, file: str = "", when: str = "") -> dict:
        """Your logger's ADIF export: every QSO counts as *worked* (the W marks
        on the DXCC and Challenge tabs), and one with a paper card received
        (QSL_RCVD Y or V) as *confirmed* (✓* on those tabs). LoTW
        confirmations still come from the LoTW sync. The entity is the
        record's DXCC field, or looked up from the call in CTY.DAT.

        Returns {"qsos", "used", "paper", "skipped", "skips"}; "skips" lists every QSO
        left out, as {"n" (its place in the file), "call", "date", "band",
        "mode", "reason"}."""
        _header, records = parse_adif(text)
        used = paper = 0
        skips: list[dict] = []
        for n, r in enumerate(records, 1):
            call = (r.get("CALL") or "").strip().upper()
            dxcc, reason = self._adif_entity(r, call, cty)
            if dxcc is None:
                skips.append({"n": n, "call": call, "date": (r.get("QSO_DATE") or "").strip(),
                              "band": (r.get("BAND") or "").strip(), "mode": (r.get("MODE") or "").strip(),
                              "reason": reason})
                continue
            band = norm_band(r.get("BAND"))
            group = mode_group_of(r.get("MODE"), None)
            self.worked_dxcc.add(dxcc)
            if band:
                self.worked_band.add((dxcc, band))
            if group:
                self.worked_mode.add((dxcc, group))
            paper_card = (r.get("QSL_RCVD") or "").strip().upper() in ("Y", "V")
            self.add_state(r.get("STATE"), dxcc, band, group, paper=paper_card, place=place_of(r))
            self._adif_grids(r, call, band, paper_card)
            self._adif_marathon(r, call, dxcc, cty)
            if paper_card:  # paper card received
                self.paper_dxcc.add(dxcc)
                if band:
                    self.paper_band.add((dxcc, band))
                if group:
                    self.paper_mode.add((dxcc, group))
                paper += 1
            used += 1
        self.adif_import = {"file": file, "when": when, "qsos": used, "paper": paper}
        self.touch()
        return {"qsos": len(records), "used": used, "paper": paper, "skipped": len(skips), "skips": skips}

    def _adif_grids(self, r: dict, call: str, band: str | None, paper: bool) -> None:
        """The QSO's grid(s) (VUCC_GRIDS for a grid line, else GRIDSQUARE): worked,
        and confirmed by paper when the card is in."""
        if not band:
            return
        raw = r.get("VUCC_GRIDS") or r.get("GRIDSQUARE") or ""
        grids = {g for g in (norm_grid(x) for x in raw.split(",")) if g}
        if not grids:
            return
        loc = norm_grid(r.get("MY_GRIDSQUARE")) or ""
        when = ""
        d = (r.get("QSO_DATE") or "").strip()
        if len(d) == 8 and d.isdigit():
            when = f"{d[:4]}-{d[4:6]}-{d[6:]}"
        for g in grids:
            self.grids_worked_by_loc[loc][band].add(g)
            if paper:
                self.paper_grids_by_loc[loc][band].add(g)
                have = self.paper_grid_credit[loc][band].get(g)
                if have is None or (when and (not have[1] or when < have[1])):
                    self.paper_grid_credit[loc][band][g] = [call, when]

    def _adif_marathon(self, r: dict, call: str, dxcc: int, cty) -> None:
        """DX Marathon: the entity and CQ zone worked in the QSO's year (the
        record's CQZ, else CTY.DAT for the call)."""
        qso_date = _parse_date(r.get("QSO_DATE"))
        band = norm_band(r.get("BAND"))
        if qso_date is None or not marathon_band(band):
            return
        self.marathon_dxcc[qso_date.year].add(dxcc)
        if band in MARATHON_CHALLENGE_BANDS:
            self.marathon_band_dxcc[qso_date.year].add((dxcc, band))
        try:
            cq = int(r.get("CQZ") or 0) or None
        except ValueError:
            cq = None
        if cq is None and cty is not None:
            hit = cty.lookup(call)
            cq = hit.cq if hit else None
        if cq is None:
            cq = _zone_of(call)
        if cq and 1 <= cq <= MARATHON_ZONES:
            self.marathon_zones[qso_date.year].add(cq)
            if band in MARATHON_CHALLENGE_BANDS:
                self.marathon_band_zones[qso_date.year].add((cq, band))

    def add_lotw_marathon(self, text: str) -> int:
        """The Marathon (and its Challenge's bands) from a saved LoTW download,
        for logbooks from before the Challenge was counted. Returns QSOs read."""
        _header, records = parse_adif(text)
        n = 0
        for r in records:
            qso_date = _parse_date(r.get("QSO_DATE"))
            band = norm_band(r.get("BAND"))
            try:
                dxcc = int(r.get("DXCC") or 0) or None
            except ValueError:
                dxcc = None
            if qso_date is None or not marathon_band(band):
                continue
            try:
                cq = int(r.get("CQZ") or 0) or None
            except ValueError:
                cq = None
            cq = cq or _zone_of(r.get("CALL"))
            y = qso_date.year
            if dxcc:
                self.marathon_dxcc[y].add(dxcc)
                if band in MARATHON_CHALLENGE_BANDS:
                    self.marathon_band_dxcc[y].add((dxcc, band))
            if cq and 1 <= cq <= MARATHON_ZONES:
                self.marathon_zones[y].add(cq)
                if band in MARATHON_CHALLENGE_BANDS:
                    self.marathon_band_zones[y].add((cq, band))
            n += 1
        self.marathon_version = 2
        self.touch()
        return n

    def marathon_challenge(self, year: int) -> dict:
        """The DX Marathon Challenge for a year: countries plus zones worked on
        each of 80-10 m (WARC included), any mode, added up. {"score",
        "bands": {"80m": {"countries", "zones"}, ...}} (current entities only)."""
        bands = {}
        dx = self.marathon_band_dxcc.get(year, set())
        zn = self.marathon_band_zones.get(year, set())
        for b in MARATHON_CHALLENGE_BANDS:
            c = len(self._current({d for d, bb in dx if bb == b}))
            z = len({q for q, bb in zn if bb == b and 1 <= q <= MARATHON_ZONES})
            bands[b] = {"countries": c, "zones": z}
        return {"score": sum(v["countries"] + v["zones"] for v in bands.values()), "bands": bands}

    def marathon(self, year: int) -> dict:
        """CQ DX Marathon for a year: worked counts, DXCC entities only (the
        CQ list's five WAE extras aren't counted). {"countries", "zones"
        (sorted list), "score", "years" (every year with QSOs)}."""
        countries = self._current(self.marathon_dxcc.get(year, set()))
        zones = sorted(z for z in self.marathon_zones.get(year, set()) if 1 <= z <= MARATHON_ZONES)
        years = sorted(set(self.marathon_dxcc) | set(self.marathon_zones))
        return {"countries": len(countries), "zones": zones, "score": len(countries) + len(zones), "years": years}

    def paper_count(self, what: str) -> int:
        """How many the paper cards add, LoTW not counting them yet: "dxcc"
        (entities), "slots" (Challenge band slots) or a band's grids ("6m")."""
        if what == "dxcc":
            return len(self._current(self.paper_dxcc - self.confirmed_dxcc))
        if what == "slots":
            return len({(d, b) for d, b in self.paper_band - self.confirmed_band
                        if b in CHALLENGE_BANDS and self.dxcc_list.is_current(d)})
        return len(self.paper_grids(what))

    def _adif_entity(self, r: dict, call: str, cty) -> tuple[int | None, str]:
        """(entity, "") or (None, why it was skipped)."""
        if not call:
            return None, "no CALL field"
        raw = (r.get("DXCC") or "").strip()
        if raw:
            if not raw.isdigit():
                looked = self._cty_entity(call, cty)
                if looked:
                    return looked, ""
                return None, f"DXCC field \"{raw}\" isn't a number, and CTY.DAT has no entity for the call"
            code = int(raw)
            if code == 0:
                return None, "DXCC 0: not a DXCC entity (maritime or aeronautical mobile, or none)"
            if self.dxcc_list.get(code) is None:
                return None, f"DXCC {code} isn't a known entity number"
            return code, ""
        if cty is None:
            return None, "no DXCC field, and CTY.DAT isn't loaded"
        looked = self._cty_entity(call, cty)
        if looked:
            return looked, ""
        return None, "no DXCC field, and CTY.DAT has no entity for the call"

    @staticmethod
    def _cty_entity(call: str, cty) -> int | None:
        if cty is None:
            return None
        hit = cty.lookup(call)
        return getattr(hit, "dxcc", None) if hit else None

    def worked_mode_matrix(self) -> dict[int, set[str]]:
        """Like mode_matrix, but worked (confirmed or not)."""
        out: dict[int, set[str]] = {e.code: set() for e in self.dxcc_list.current()}
        for d in self.worked_dxcc:
            if d in out:
                out[d].add("MIXED")
        for d, m in self.worked_mode:
            if d in out:
                out[d].add(m)
                out[d].add("MIXED")
        return out

    def worked_band_matrix(self) -> dict[int, set[str]]:
        out: dict[int, set[str]] = {e.code: set() for e in self.dxcc_list.current()}
        for d, b in self.worked_band:
            if d in out:
                out[d].add(b)
        return out

    def mode_matrix(self) -> dict[int, set[str]]:
        """{entity code: "MIXED" (confirmed at all) and the mode groups
        confirmed ("CW", "PHONE", "DIGI")} for every *current* entity, from
        the DXCC award record and LoTW confirmations (the DXCC tab)."""
        out: dict[int, set[str]] = {e.code: set() for e in self.dxcc_list.current()}
        for d in self.confirmed_dxcc | self.paper_dxcc:
            if d in out:
                out[d].add("MIXED")
        for d, m in self.confirmed_mode | self.paper_mode:
            if d in out:
                out[d].add(m)
                out[d].add("MIXED")
        return out

    # ------------------------------------------------------------ save / load

    def to_dict(self) -> dict:
        return {
            "version": 2,
            "account": self.account.to_dict() if self.account else None,
            "dxcc_entity": self.dxcc_entity,
            "dxcc_account_id": self.dxcc_account_id,
            "confirmed_dxcc": sorted(self.confirmed_dxcc),
            "confirmed_band": sorted(map(list, self.confirmed_band)),
            "confirmed_mode": sorted(map(list, self.confirmed_mode)),
            "worked_dxcc": sorted(self.worked_dxcc),
            "worked_band": sorted(map(list, self.worked_band)),
            "worked_mode": sorted(map(list, self.worked_mode)),
            "paper_dxcc": sorted(self.paper_dxcc),
            "paper_band": sorted(map(list, self.paper_band)),
            "paper_mode": sorted(map(list, self.paper_mode)),
            "adif_import": self.adif_import,
            "grids_confirmed_by_loc": _dump_nested(self.grids_confirmed_by_loc),
            "grids_worked_by_loc": _dump_nested(self.grids_worked_by_loc),
            "grids_imported": _dump_nested(self.grids_imported),
            "paper_grids_by_loc": _dump_nested(self.paper_grids_by_loc),
            "paper_grid_credit": {k: {b: g for b, g in bands.items() if g}
                                  for k, bands in self.paper_grid_credit.items()},
            "marathon_dxcc": {str(y): sorted(s) for y, s in self.marathon_dxcc.items()},
            "marathon_zones": {str(y): sorted(s) for y, s in self.marathon_zones.items()},
            "marathon_band_dxcc": {str(y): sorted(map(list, s)) for y, s in self.marathon_band_dxcc.items()},
            "marathon_band_zones": {str(y): sorted(map(list, s)) for y, s in self.marathon_band_zones.items()},
            "marathon_version": self.marathon_version,
            "state_worked": sorted(map(list, self.state_worked)),
            "state_confirmed": sorted(map(list, self.state_confirmed)),
            "state_paper": sorted(map(list, self.state_paper)),
            "states_version": self.states_version,
            "was_place": self.was_place,
            "lotw_last_qsl": self.lotw_last_qsl,
            "lotw_last_qso_rx": self.lotw_last_qso_rx,
            "last_sync": self.last_sync,
            "grid_credit": {k: {b: g for b, g in bands.items() if g} for k, bands in self.grid_credit.items()},
        }

    @classmethod
    def from_dict(cls, d: dict, dxcc_list: DxccList | None = None) -> "Logbook":
        acct = Account.from_dict(d["account"]) if d.get("account") else None
        lb = cls(account=acct, dxcc_list=dxcc_list or default_list())
        lb.dxcc_entity = d.get("dxcc_entity")
        lb.dxcc_account_id = d.get("dxcc_account_id")
        lb.confirmed_dxcc = set(d.get("confirmed_dxcc", []))
        lb.confirmed_band = {(a, b) for a, b in d.get("confirmed_band", [])}
        lb.confirmed_mode = {(a, b) for a, b in d.get("confirmed_mode", [])}
        lb.worked_dxcc = set(d.get("worked_dxcc", []))
        lb.worked_band = {(a, b) for a, b in d.get("worked_band", [])}
        lb.worked_mode = {(a, b) for a, b in d.get("worked_mode", [])}
        lb.paper_dxcc = set(d.get("paper_dxcc", []))
        lb.paper_band = {(a, b) for a, b in d.get("paper_band", [])}
        lb.paper_mode = {(a, b) for a, b in d.get("paper_mode", [])}
        lb.adif_import = d.get("adif_import")
        _load_nested(lb.grids_confirmed_by_loc, d.get("grids_confirmed_by_loc", {}))
        _load_nested(lb.grids_worked_by_loc, d.get("grids_worked_by_loc", {}))
        _load_nested(lb.grids_imported, d.get("grids_imported", {}))
        _load_nested(lb.paper_grids_by_loc, d.get("paper_grids_by_loc", {}))
        for loc, bands in d.get("paper_grid_credit", {}).items():
            for b, gs in bands.items():
                lb.paper_grid_credit[loc][b].update(gs)
        # version 1 files kept grids already filtered to one home grid
        old_home = (d.get("home_grid") or "").upper()[:4]
        for key, target in (("confirmed_grids", lb.grids_confirmed_by_loc), ("worked_grids", lb.grids_worked_by_loc)):
            for b, gs in d.get(key, {}).items():
                target[old_home][b] |= set(gs)
        for y, s in d.get("marathon_dxcc", {}).items():
            lb.marathon_dxcc[int(y)] = set(s)
        for y, s in d.get("marathon_zones", {}).items():
            lb.marathon_zones[int(y)] = set(s)
        for y, s in d.get("marathon_band_dxcc", {}).items():
            lb.marathon_band_dxcc[int(y)] = {(a, b) for a, b in s}
        for y, s in d.get("marathon_band_zones", {}).items():
            lb.marathon_band_zones[int(y)] = {(a, b) for a, b in s}
        lb.marathon_version = int(d.get("marathon_version", 0))  # < 2: app/runtime reads the files once
        def triples(key):  # 0.9.32 test builds kept (state, slot): place not known
            return {(x[0], x[1], x[2] if len(x) > 2 else "") for x in d.get(key, [])}
        lb.state_worked, lb.state_paper = triples("state_worked"), triples("state_paper")
        lb.state_confirmed = triples("state_confirmed")
        lb.states_version = int(d.get("states_version", 0))  # < 2: app/runtime reads them again
        lb.was_place = d.get("was_place")
        lb.lotw_last_qsl = d.get("lotw_last_qsl")
        lb.lotw_last_qso_rx = d.get("lotw_last_qso_rx")
        lb.last_sync = d.get("last_sync")
        for loc, bands in d.get("grid_credit", {}).items():
            for b, gs in bands.items():
                lb.grid_credit[loc][b].update(gs)
        return lb

    def save(self, path: str | Path) -> None:
        p = Path(path)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps(self.to_dict()), encoding="utf-8")
        tmp.replace(p)

    @classmethod
    def load(cls, path: str | Path) -> "Logbook":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def _dump_nested(d) -> dict:
    return {k: {b: sorted(gs) for b, gs in bands.items() if gs} for k, bands in d.items() if any(bands.values())}


def _load_nested(target, data: dict) -> None:
    for k, bands in data.items():
        for b, gs in bands.items():
            target[k][b] |= set(gs)


def _ffma() -> frozenset[str]:
    from .status import ffma_grids  # local import: status imports logbook

    return ffma_grids()


def skip_line(skip: dict) -> str:
    """One skipped ADIF QSO, for the Cluster Log and app.log."""
    what = " ".join(x for x in (skip.get("call") or "(no call)", skip.get("date"),
                                skip.get("band"), skip.get("mode")) if x)
    return f"QSO {skip.get('n')}: {what}: {skip.get('reason')}"


def place_of(r: dict, default_call: str | None = None) -> str:
    """Where you were for a QSO, for WAS: "N4LR/MS" from STATION_CALLSIGN (or
    OPERATOR, or your call) and MY_STATE. "N4LR/" when the record has no state."""
    call = (r.get("STATION_CALLSIGN") or r.get("OPERATOR") or default_call or "").strip().upper()
    st = (r.get("MY_STATE") or "").strip().upper()
    return f"{call}/{st}" if (call or st) else ""
