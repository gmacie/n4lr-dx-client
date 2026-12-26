"""New confirmations: what a LoTW sync filled in, and which QSO did it.

Before a sync, take snapshot(logbook); after it, new_fills(before, logbook,
downloads) says what's new (a DXCC entity, a Challenge slot, a mode slot,
a VUCC or FFMA grid) and finds the QSO for each in what was just
downloaded: call, QSO date, band, mode. One QSO that fills several (a new
entity is also a new band and mode slot) is one fill listing them all.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from .adif import parse_adif
from .logbook import CHALLENGE_BANDS, Logbook, mode_group_of, norm_band, norm_grid

# VUCC is 6m and up (FFMA is the 6m grids of the lower 48)
VUCC_BANDS = ("6m", "4m", "2m", "1.25m", "70cm", "33cm", "23cm", "13cm", "9cm", "6cm", "3cm")
MODE_WORD = {"CW": "CW", "PHONE": "Phone", "DIGI": "Digital"}


def snapshot(lb: Logbook) -> dict[str, set]:
    """What's confirmed now (LoTW and paper cards), current entities only."""
    cur = lb.dxcc_list.is_current
    grids = lb.confirmed_grids
    return {
        "dxcc": {d for d in lb.confirmed_dxcc | lb.paper_dxcc if cur(d)},
        "challenge": {(d, b) for d, b in lb.confirmed_band | lb.paper_band if b in CHALLENGE_BANDS and cur(d)},
        "mode": {(d, m) for d, m in lb.confirmed_mode | lb.paper_mode if cur(d)},
        "grid": {(b, g) for b in VUCC_BANDS for g in grids.get(b, ())},
    }


@dataclass
class Fill:
    filled: list[str]  # ["New DXCC", "Challenge 20m", "CW"]
    call: str = ""
    entity: str = ""
    dxcc: int | None = None
    band: str = ""
    mode: str = ""
    qso_date: str = ""  # YYYY-MM-DD
    grid: str = ""
    synced: str = ""  # when the sync found it
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("extra")
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Fill":
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__ and k != "extra"}
        return cls(**{"filled": [], **known})

    def line(self) -> str:
        """"3Y0J (Bouvet I.) 20m CW, worked 2026-02-14: New DXCC, Challenge 20m, CW"."""
        who = self.call or "(no QSO found)"
        if self.entity:
            who += f" ({self.entity})"
        bits = " ".join(x for x in (self.band, self.mode) if x)
        when = f", worked {self.qso_date}" if self.qso_date else ""
        return f"{who} {bits}{when}: {', '.join(self.filled)}".replace("  ", " ")


def _ffma() -> frozenset[str]:
    from .status import ffma_grids  # noqa: PLC0415 (status imports logbook)

    return ffma_grids()


AWARDS = ("challenge", "dxcc", "vucc", "ffma")
AWARD_NAMES = {"challenge": "Challenge", "dxcc": "DXCC", "vucc": "VUCC", "ffma": "FFMA"}


def for_award(f: "Fill", award: str | None, band: str = "6m") -> bool:
    """Did this confirmation fill something for the award (a tab's New
    confirmations)? None or "all": yes. Works on lists saved by 0.9.25 too."""
    if award in (None, "all"):
        return True
    if award == "challenge":
        return any(x.startswith("Challenge") for x in f.filled)
    if award == "dxcc":
        return any(x == "New DXCC" or x.startswith("DXCC ") for x in f.filled)
    if award == "vucc":
        return bool(f.grid) and f.band == band
    if award == "ffma":
        return bool(f.grid) and f.band == "6m" and f.grid in _ffma()
    return False


def _date(s: str | None) -> str:
    s = (s or "").strip()
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) >= 8 and s[:8].isdigit() else ""


def _records(downloads: list[tuple[str, str]]) -> list[dict]:
    """The downloaded records, newest confirmation first: confirmations, then
    the DXCC credits record (which has the paper-card credits too)."""
    out = []
    order = {"confirmations": 0, "credits": 1, "qsos": 2}
    for kind, text in sorted(downloads, key=lambda d: order.get(d[0], 9)):
        try:
            _, recs = parse_adif(text)
        except Exception:  # noqa: BLE001 (a bad file: just no details)
            continue
        recs = [r for r in recs if kind != "qsos" or (r.get("QSL_RCVD") or "").upper() == "Y"]
        recs.sort(key=lambda r: r.get("QSLRDATE") or r.get("APP_LOTW_CREDIT_GRANTED_DATE") or "", reverse=True)
        out.extend(recs)
    return out


def _dxcc(r: dict) -> int | None:
    try:
        return int(r.get("DXCC") or 0) or None
    except ValueError:
        return None


def _grids(r: dict) -> set[str]:
    raw = [g for g in (r.get("VUCC_GRIDS") or "").split(",") if g.strip()] or [r.get("GRIDSQUARE") or ""]
    return {g for g in (norm_grid(x) for x in raw) if g}


def _find(kind: str, key, records: list[dict]) -> dict | None:
    for r in records:
        band, d = norm_band(r.get("BAND")), _dxcc(r)
        if kind == "dxcc" and d == key:
            return r
        if kind == "challenge" and (d, band) == key:
            return r
        if kind == "mode" and d == key[0] and mode_group_of(r.get("MODE"), r.get("APP_LOTW_MODEGROUP")) == key[1]:
            return r
        if kind == "grid" and band == key[0] and key[1] in _grids(r):
            return r
    return None


def new_fills(before: dict[str, set], lb: Logbook, downloads: list[tuple[str, str]], synced: str = "") -> list[Fill]:
    """What's confirmed now that wasn't in `before`, one Fill per QSO."""
    after = snapshot(lb)
    records = _records(downloads)
    by_qso: dict[tuple, Fill] = {}
    order = []

    def label(kind, key) -> str:
        if kind == "dxcc":
            return "New DXCC"
        if kind == "challenge":
            return f"Challenge {key[1]}"
        if kind == "mode":
            return f"DXCC {MODE_WORD.get(key[1], key[1])}"
        if key[0] == "6m" and key[1] in _ffma():
            return f"VUCC 6m {key[1]}, FFMA {key[1]}"
        return f"VUCC {key[0]} {key[1]}"

    for kind in ("dxcc", "challenge", "mode", "grid"):
        for key in sorted(after[kind] - before.get(kind, set()), key=str):
            r = _find(kind, key, records)
            if r is not None:
                qso = (r.get("CALL", "").upper(), r.get("QSO_DATE", ""), r.get("TIME_ON", ""), norm_band(r.get("BAND")))
            else:
                qso = ("", kind, str(key), "")
            if qso not in by_qso:
                d = _dxcc(r) if r else (key if kind == "dxcc" else key[0] if kind in ("challenge", "mode") else None)
                by_qso[qso] = Fill(
                    filled=[], call=(r.get("CALL") or "").upper() if r else "",
                    entity=lb.dxcc_list.name(d) or "" if d else "", dxcc=d,
                    band=norm_band(r.get("BAND")) or "" if r else (key[1] if kind == "challenge" else
                                                                   key[0] if kind == "grid" else ""),
                    mode=(r.get("MODE") or "").upper() if r else "",
                    qso_date=_date(r.get("QSO_DATE")) if r else "",
                    grid=key[1] if kind == "grid" else "", synced=synced)
                order.append(qso)
            f = by_qso[qso]
            if kind == "grid" and not f.grid:
                f.grid = key[1]
            f.filled.append(label(kind, key))
    return [by_qso[q] for q in order]
