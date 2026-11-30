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

from .adif import parse_adif
from .dxcc import DxccList, default_list

# ARRL DXCC Challenge bands (60m is not part of the Challenge).
CHALLENGE_BANDS = ("160m", "80m", "40m", "30m", "20m", "17m", "15m", "12m", "10m", "6m")

_GRID4 = re.compile(r"^[A-R]{2}[0-9]{2}$")
_PHONE_MODES = {"SSB", "USB", "LSB", "AM", "FM", "PHONE", "DIGITALVOICE", "C4FM", "DSTAR"}


_BANDS = {
    "2190m", "630m", "560m", "160m", "80m", "60m", "40m", "30m", "20m", "17m", "15m", "12m", "10m",
    "8m", "6m", "5m", "4m", "2m", "1.25m", "70cm", "33cm", "23cm", "13cm", "9cm", "6cm", "3cm",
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
    home_grid: str | None = None  # grids only count from here (4-char); None = from anywhere
    dxcc_list: DxccList = field(default_factory=default_list, repr=False)

    confirmed_dxcc: set[int] = field(default_factory=set)
    confirmed_band: set[tuple[int, str]] = field(default_factory=set)
    confirmed_mode: set[tuple[int, str]] = field(default_factory=set)
    worked_dxcc: set[int] = field(default_factory=set)
    worked_band: set[tuple[int, str]] = field(default_factory=set)
    confirmed_grids: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    worked_grids: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    marathon_dxcc: dict[int, set[int]] = field(default_factory=lambda: defaultdict(set))
    marathon_zones: dict[int, set[int]] = field(default_factory=lambda: defaultdict(set))

    # LoTW bookmarks for incremental downloads
    lotw_last_qsl: str | None = None
    lotw_last_qso_rx: str | None = None

    def __post_init__(self) -> None:
        if self.home_grid:
            self.home_grid = self.home_grid.strip().upper()[:4]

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
    ) -> None:
        band = norm_band(band)

        if dxcc:  # 0 = /MM etc: no entity
            self.worked_dxcc.add(dxcc)
            if band:
                self.worked_band.add((dxcc, band))
            if confirmed:
                self.confirmed_dxcc.add(dxcc)
                if band:
                    self.confirmed_band.add((dxcc, band))
                if mode_group:
                    self.confirmed_mode.add((dxcc, mode_group))
            if qso_date:
                self.marathon_dxcc[qso_date.year].add(dxcc)

        if qso_date and cq_zone:
            self.marathon_zones[qso_date.year].add(cq_zone)

        if band and grids and self._grid_counts_from(my_grid):
            for g in grids:
                g4 = norm_grid(g)
                if not g4:
                    continue
                self.worked_grids[band].add(g4)
                if confirmed:
                    self.confirmed_grids[band].add(g4)

    def _grid_counts_from(self, my_grid: str | None) -> bool:
        if not self.home_grid or not my_grid:
            return True
        return my_grid.strip().upper()[:4] == self.home_grid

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
            self.add_qso(
                dxcc=dxcc,
                band=r.get("BAND"),
                mode_group=mode_group_of(r.get("MODE"), r.get("APP_LOTW_MODEGROUP")),
                confirmed=(r.get("QSL_RCVD", "").upper() == "Y"),
                qso_date=_parse_date(r.get("QSO_DATE")),
                grids=grids,
                my_grid=r.get("MY_GRIDSQUARE"),
                cq_zone=cq,
            )
        last_qsl = header.get("APP_LOTW_LASTQSL")
        if last_qsl and (self.lotw_last_qsl is None or last_qsl > self.lotw_last_qsl):
            self.lotw_last_qsl = last_qsl
        last_rx = header.get("APP_LOTW_LASTQSORX")
        if last_rx and (self.lotw_last_qso_rx is None or last_rx > self.lotw_last_qso_rx):
            self.lotw_last_qso_rx = last_rx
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
        conf = self._current(self.confirmed_dxcc)
        slots = {(d, b) for d, b in self.confirmed_band if b in CHALLENGE_BANDS and self.dxcc_list.is_current(d)}
        by_band = {b: len({d for d, bb in slots if bb == b}) for b in CHALLENGE_BANDS}
        return {
            "dxcc_confirmed": len(conf),
            "dxcc_worked": len(self._current(self.worked_dxcc)),
            "dxcc_total": len(self.dxcc_list.current()),
            "challenge_slots": len(slots),
            "challenge_by_band": by_band,
            "grids_6m_confirmed": len(self.confirmed_grids.get("6m", ())),
        }

    # ------------------------------------------------------------ save / load

    def to_dict(self) -> dict:
        return {
            "version": 1,
            "home_grid": self.home_grid,
            "confirmed_dxcc": sorted(self.confirmed_dxcc),
            "confirmed_band": sorted(map(list, self.confirmed_band)),
            "confirmed_mode": sorted(map(list, self.confirmed_mode)),
            "worked_dxcc": sorted(self.worked_dxcc),
            "worked_band": sorted(map(list, self.worked_band)),
            "confirmed_grids": {b: sorted(g) for b, g in self.confirmed_grids.items() if g},
            "worked_grids": {b: sorted(g) for b, g in self.worked_grids.items() if g},
            "marathon_dxcc": {str(y): sorted(s) for y, s in self.marathon_dxcc.items()},
            "marathon_zones": {str(y): sorted(s) for y, s in self.marathon_zones.items()},
            "lotw_last_qsl": self.lotw_last_qsl,
            "lotw_last_qso_rx": self.lotw_last_qso_rx,
        }

    @classmethod
    def from_dict(cls, d: dict, dxcc_list: DxccList | None = None) -> "Logbook":
        lb = cls(home_grid=d.get("home_grid"), dxcc_list=dxcc_list or default_list())
        lb.confirmed_dxcc = set(d.get("confirmed_dxcc", []))
        lb.confirmed_band = {(a, b) for a, b in d.get("confirmed_band", [])}
        lb.confirmed_mode = {(a, b) for a, b in d.get("confirmed_mode", [])}
        lb.worked_dxcc = set(d.get("worked_dxcc", []))
        lb.worked_band = {(a, b) for a, b in d.get("worked_band", [])}
        for b, gs in d.get("confirmed_grids", {}).items():
            lb.confirmed_grids[b] = set(gs)
        for b, gs in d.get("worked_grids", {}).items():
            lb.worked_grids[b] = set(gs)
        for y, s in d.get("marathon_dxcc", {}).items():
            lb.marathon_dxcc[int(y)] = set(s)
        for y, s in d.get("marathon_zones", {}).items():
            lb.marathon_zones[int(y)] = set(s)
        lb.lotw_last_qsl = d.get("lotw_last_qsl")
        lb.lotw_last_qso_rx = d.get("lotw_last_qso_rx")
        return lb

    def save(self, path: str | Path) -> None:
        p = Path(path)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps(self.to_dict()), encoding="utf-8")
        tmp.replace(p)

    @classmethod
    def load(cls, path: str | Path) -> "Logbook":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
