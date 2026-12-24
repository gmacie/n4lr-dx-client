"""Spot history: a CSV file per spotted call, for calls you're tracking.

    data/history/watch/3Y0J.csv   spots of a watch-list call with History ticked
    data/history/alarm/3Y0J.csv   spots caught by an alarm with "Save spots to history"

Every spot is kept (a line each), oldest first, until you delete the file in
the History tab. A call with a / in it is saved with _ instead
(VP2V/K1ABC -> VP2V_K1ABC.csv).
"""

from __future__ import annotations

import csv
import fnmatch
import io
import logging
import re
import threading
from dataclasses import dataclass
from pathlib import Path

from engine import Spot, Trigger

log = logging.getLogger(__name__)

FOLDERS = ("watch", "alarm")
COLUMNS = ["utc", "freq_khz", "call", "band", "mode", "spotter", "comment", "entity", "alarm"]
HISTORY_ACTION = "history"  # alarm action: {"type": "history"}


def file_name(call: str) -> str:
    """The file for a call: VP2V/K1ABC -> VP2V_K1ABC.csv (only letters, digits and _)."""
    safe = re.sub(r"[^A-Z0-9]+", "_", (call or "").upper()).strip("_")
    return f"{safe or 'UNKNOWN'}.csv"


def watch_wants(trigger: Trigger, spot: Spot, flag: str = "history") -> bool:
    """Is the spot's call (and band) on the watch list with this box ticked
    (History, or Phone for notify)?"""
    entries = ((trigger.conditions.get("watch_list") or {}).get("any")) or []
    call, band = (spot.dx_call or "").upper(), (spot.band or "").lower()
    for e in entries:
        if not e.get(flag):
            continue
        bands = {str(b).lower() for b in e.get("bands") or []}
        if fnmatch.fnmatchcase(call, str(e.get("call", "")).upper()) and (not bands or band in bands):
            return True
    return False


def alarm_wants(trigger: Trigger) -> bool:
    return any(isinstance(a, dict) and a.get("type") == HISTORY_ACTION for a in trigger.actions)


def where_to(spot: Spot, hits: list[Trigger]) -> dict[str, list[str]]:
    """{folder: [names of what caught it]} for the spot's matched triggers."""
    out: dict[str, list[str]] = {}
    for t in hits:
        if t.id == "watch" and watch_wants(t, spot):
            out.setdefault("watch", []).append("Watch")
        elif t.id.startswith("user-") and alarm_wants(t):
            out.setdefault("alarm", []).append(t.name)
    return out


@dataclass
class FileInfo:
    folder: str
    name: str  # 3Y0J.csv
    call: str  # 3Y0J (as in the file's last line, or from the name)
    spots: int
    last: str  # UTC of the newest spot
    size: int


class History:
    def __init__(self, root: Path):
        self.root = Path(root)
        self._lock = threading.Lock()

    def path(self, folder: str, name: str) -> Path:
        if folder not in FOLDERS or "/" in name or "\\" in name or name.startswith("."):
            raise ValueError(f"bad history file {folder}/{name}")
        return self.root / folder / name

    # ------------------------------------------------------------ writing

    def record_spot(self, spot: Spot, hits: list[Trigger], entity: str | None = None) -> None:
        """Add the spot to each history it belongs in. Never raises."""
        for folder, names in where_to(spot, hits).items():
            self.append(folder, spot, entity, ", ".join(names))

    def append(self, folder: str, spot: Spot, entity: str | None, alarm: str) -> None:
        when = spot.time.strftime("%Y-%m-%d %H:%M") if spot.time else ""
        row = [when, f"{spot.freq_khz:.1f}" if spot.freq_khz else "", spot.dx_call or "", spot.band or "",
               spot.mode or "", spot.spotter or "", (spot.comment or "").strip(), entity or "", alarm]
        try:
            with self._lock:
                p = self.path(folder, file_name(spot.dx_call))
                p.parent.mkdir(parents=True, exist_ok=True)
                new = not p.exists()
                with p.open("a", newline="", encoding="utf-8") as f:
                    w = csv.writer(f)
                    if new:
                        w.writerow(COLUMNS)
                    w.writerow(row)
        except Exception as e:  # a full disk or locked file mustn't stop the spots
            log.warning("history: couldn't save a %s spot to %s: %s", spot.dx_call, folder, e)

    # ------------------------------------------------------------ reading

    def files(self, folder: str) -> list[FileInfo]:
        """Every file in a folder, newest spot first."""
        d = self.root / folder
        out = []
        for p in sorted(d.glob("*.csv")) if d.is_dir() else []:
            rows = self._rows(p)
            # the newest spot, wherever it is in the file (a file edited in Excel may be re-sorted)
            last = max(rows, key=lambda r: r.get("utc") or "") if rows else {}
            out.append(FileInfo(folder, p.name, last.get("call") or p.stem.replace("_", "/"),
                                len(rows), last.get("utc", ""), p.stat().st_size))
        return sorted(out, key=lambda i: i.last, reverse=True)

    def read(self, folder: str, name: str) -> list[dict]:
        """The file's spots, newest first."""
        return list(reversed(self._rows(self.path(folder, name))))

    def delete_line(self, folder: str, name: str, row: dict) -> bool:
        """Remove one spot (the first line equal to `row`). The file goes too when
        it was the last one. Returns False if the line wasn't there."""
        with self._lock:
            p = self.path(folder, name)
            rows = self._rows(p)
            want = {k: row.get(k, "") or "" for k in COLUMNS}
            for i, r in enumerate(rows):
                if {k: r.get(k, "") or "" for k in COLUMNS} == want:
                    break
            else:
                return False
            del rows[i]
            if not rows:
                p.unlink(missing_ok=True)
                return True
            tmp = p.with_suffix(".tmp")
            with tmp.open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
                w.writeheader()
                w.writerows(rows)
            tmp.replace(p)
            return True

    def delete(self, folder: str, name: str) -> None:
        with self._lock:
            self.path(folder, name).unlink(missing_ok=True)

    @staticmethod
    def _rows(p: Path) -> list[dict]:
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return []
        return [r for r in csv.DictReader(io.StringIO(text)) if r.get("call") is not None]


# band order for sorting: low to high, anything else after
_BAND_ORDER = ["2200m", "630m", "160m", "80m", "60m", "40m", "30m", "20m", "17m", "15m", "12m", "10m",
               "6m", "4m", "2m", "1.25m", "70cm", "23cm"]
SORT_KEYS = ("utc", "freq_khz", "call", "band", "mode", "spotter", "comment", "entity", "alarm")


def sort_rows(rows: list[dict], key: str = "utc", desc: bool = True) -> list[dict]:
    """The History tab's sort: by date (utc), band (in band order), frequency
    (as a number) or any other column (A to Z, any case). Ties: newest first."""
    if key not in SORT_KEYS:
        key = "utc"
    newest = sorted(rows, key=lambda r: r.get("utc") or "", reverse=True)
    if key == "utc":
        return newest if desc else list(reversed(newest))

    def value(r):
        v = (r.get(key) or "").strip()
        if key == "band":
            b = v.lower()
            return (0, _BAND_ORDER.index(b)) if b in _BAND_ORDER else (1, len(_BAND_ORDER)) if b else (2, 0)
        if key == "freq_khz":
            try:
                return (0, float(v))
            except ValueError:
                return (1, 0.0)
        return (0, v.upper()) if v else (1, "")

    # stable sort, so within the same band / mode the newest stays on top
    return sorted(newest, key=value, reverse=desc)
