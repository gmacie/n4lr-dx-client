"""The files a LoTW sync leaves in userdata\\lotw:

  lotw-confirmations.adi    every LoTW confirmation so far, in one ADIF file
                            (each sync adds what's new; a full download
                            fills it with all of them)
  new-confirmations.json    what each sync newly confirmed, newest first
                            (Challenge tab > New confirmations)
  downloads\\                each download as LoTW sent it, the latest
                            KEEP of each kind:
                              20261222-151030Z-confirmations.adi
                              20261222-151030Z-dxcc-credits.adi
                              20261222-151030Z-qsos.adi

dxcc_credits.adi (the DXCC award record) stays in userdata, as before.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from engine.adif import parse_adif
from engine.fills import Fill

log = logging.getLogger(__name__)

FOLDER = "lotw"
MERGED = "lotw-confirmations.adi"
FILLS = "new-confirmations.json"
DOWNLOADS = "downloads"
KEEP = 10  # downloads of each kind
FILLS_KEEP = 1000
NAMES = {"confirmations": "confirmations", "credits": "dxcc-credits", "qsos": "qsos"}


def folder(data: Path) -> Path:
    return Path(data) / FOLDER


def save_download(data: Path, kind: str, text: str, when: float | None = None) -> Path:
    """Keep a download as LoTW sent it; only the latest KEEP of each kind stay."""
    d = folder(data) / DOWNLOADS
    d.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%SZ", time.gmtime(when if when is not None else time.time()))
    path = d / f"{stamp}-{NAMES.get(kind, kind)}.adi"
    path.write_text(text, encoding="utf-8")
    old = sorted(d.glob(f"*-{NAMES.get(kind, kind)}.adi"), reverse=True)[KEEP:]
    for p in old:
        try:
            p.unlink()
        except OSError:
            pass
    return path


def _key(r: dict) -> tuple:
    return tuple((r.get(k) or "").strip().upper() for k in ("CALL", "QSO_DATE", "TIME_ON", "BAND", "MODE"))


def _field(name: str, value: str) -> str:
    return f"<{name}:{len(value)}>{value}"  # length in characters, as engine.adif reads it


def to_adif(records: list[dict], title: str) -> str:
    head = (f"{title}\n{_field('ADIF_VER', '3.1.4')} {_field('PROGRAMID', 'LRspots')}\n"
            f"{_field('CREATED_TIMESTAMP', time.strftime('%Y%m%d %H%M%S', time.gmtime()))}\n<EOH>\n")
    lines = [" ".join(_field(k, str(v)) for k, v in r.items() if v not in (None, "")) + " <EOR>" for r in records]
    return head + "\n".join(lines) + "\n"


def merge_confirmations(data: Path, text: str) -> int:
    """Add a confirmations download to lotw-confirmations.adi. A QSO already
    there is replaced by the newer copy. Returns how many it now holds."""
    path = folder(data) / MERGED
    have: dict[tuple, dict] = {}
    if path.exists():
        try:
            _, old = parse_adif(path.read_text(encoding="utf-8", errors="replace"))
            have = {_key(r): r for r in old}
        except Exception as e:  # noqa: BLE001 (start it again rather than fail the sync)
            log.warning("LoTW: couldn't read %s (%s); starting it again", path, e)
    _, new = parse_adif(text)
    for r in new:
        if r.get("CALL"):
            have[_key(r)] = r
    recs = sorted(have.values(), key=lambda r: (r.get("QSO_DATE", ""), r.get("TIME_ON", "")))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(to_adif(recs, "LoTW confirmations, saved by LRspots after each sync"), encoding="utf-8")
    tmp.replace(path)
    return len(recs)


def load_fills(data: Path) -> list[Fill]:
    path = folder(data) / FILLS
    try:
        return [Fill.from_dict(d) for d in json.loads(path.read_text(encoding="utf-8"))]
    except (OSError, ValueError, TypeError):
        return []


def add_fills(data: Path, fills: list[Fill]) -> list[Fill]:
    """Put the newest first and keep the latest FILLS_KEEP. Returns them all."""
    allf = (list(fills) + load_fills(data))[:FILLS_KEEP]
    path = folder(data) / FILLS
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps([f.to_dict() for f in allf], indent=1), encoding="utf-8")
    tmp.replace(path)
    return allf
