"""Carrying settings between versions, and backups.

A new version is usually unzipped into a new folder (Windows "Extract All"
names the folder after the zip), so it starts with an empty data folder.
`find_previous` looks in the folders beside it for an earlier copy of the
app that has settings, so the new one can offer to copy them over.

Backups are zips of your own files (settings, alerts, watch and block
lists, LoTW log) in a folder of their own, by default
Documents\\N4LR DX Client backups. Downloaded files (CTY.DAT, LoTW user
list, cluster list) aren't included: the app fetches them again.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import zipfile
from datetime import datetime
from pathlib import Path

# Your own files: in backups and copied from a previous version.
USER_FILES = ("settings.json", "triggers.json", "logbook.json", "dxcc_credits.adi")
# Downloads: copied from a previous version too (saves fetching them again).
CACHE_FILES = ("cty.dat", "lotw-user-activity.csv", "clusters.json")
INFO = "backup-info.json"
_NAME = re.compile(r"^n4lr-dx-client-backup-(\d{4}-\d{2}-\d{2}-\d{4,6})(?:-(.+))?\.zip$")


# --------------------------------------------------------------- previous version
def _is_app_folder(d: Path) -> bool:
    """A folder holding a built N4LR DX Client (its .exe), not just any app."""
    try:
        return any(re.sub(r"[^a-z0-9]", "", p.stem.lower()).startswith("n4lrdxclient")
                   for p in d.glob("*.exe"))
    except OSError:
        return False


def find_previous(data: Path) -> Path | None:
    """The data folder of the most recently used other copy of the app beside
    this one, if this copy has no settings yet. Looks at the folders next to
    this app's folder, and one level inside them."""
    data = Path(data)
    if (data / "settings.json").exists():
        return None
    app_dir = data.parent
    found = []
    try:
        siblings = [d for d in app_dir.parent.iterdir() if d.is_dir()]
    except OSError:
        return None
    for d in siblings:
        try:
            if d.resolve() == app_dir.resolve():
                continue
            candidates = [d] + [c for c in d.iterdir() if c.is_dir() and c.name != "data"]
        except OSError:
            continue
        for c in candidates:
            s = c / "data" / "settings.json"
            if s.is_file() and _is_app_folder(c) and c.resolve() != app_dir.resolve():
                found.append((s.stat().st_mtime, c / "data"))
    if not found:
        return None
    return max(found)[1]


def copy_previous(src: Path, dst: Path) -> list[str]:
    """Copy your files and downloads from an earlier copy's data folder."""
    dst.mkdir(parents=True, exist_ok=True)
    copied = []
    for name in USER_FILES + CACHE_FILES:
        if (src / name).is_file():
            shutil.copy2(src / name, dst / name)
            copied.append(name)
    return copied


# ----------------------------------------------------------------------- backups
def default_backup_dir() -> Path:
    """Documents\\N4LR DX Client backups (the real Documents folder on
    Windows, even when OneDrive has moved it)."""
    docs = None
    if sys.platform == "win32":
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0:  # CSIDL_PERSONAL
                docs = Path(buf.value)
        except Exception:
            docs = None
    if docs is None:
        docs = Path.home() / "Documents"
    return docs / "N4LR DX Client backups"


def backup_dir() -> Path:
    override = os.environ.get("N4LR_BACKUP_DIR")
    return Path(override) if override else default_backup_dir()


def make_backup(data: Path, dest: Path, *, version: str = "", note: str = "",
                now: datetime | None = None) -> Path:
    """Zip your files from `data` into `dest`. Returns the zip's path."""
    now = now or datetime.now()
    dest.mkdir(parents=True, exist_ok=True)
    stamp = now.strftime("%Y-%m-%d-%H%M%S")
    name = f"n4lr-dx-client-backup-{stamp}{'-' + note if note else ''}.zip"
    path = dest / name
    files = [n for n in USER_FILES if (data / n).is_file()]
    if "settings.json" not in files:
        raise FileNotFoundError("there are no settings to back up yet")
    callsign = ""
    try:
        callsign = json.loads((data / "settings.json").read_text(encoding="utf-8")).get("callsign", "")
    except (OSError, ValueError):
        pass
    info = {"app_version": version, "made": now.isoformat(timespec="seconds"),
            "callsign": callsign, "files": files, "from": str(data)}
    tmp = path.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for n in files:
            z.write(data / n, n)
        z.writestr(INFO, json.dumps(info, indent=2))
    tmp.replace(path)
    return path


def backup_info(path: Path) -> dict:
    """What's in a backup: its info, or a best guess from the name."""
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            info = json.loads(z.read(INFO)) if INFO in names else {}
            info.setdefault("files", [n for n in names if n in USER_FILES])
    except (OSError, ValueError, zipfile.BadZipFile, KeyError):
        return {}
    if "made" not in info:
        info["made"] = datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")
    return info


def list_backups(dest: Path) -> list[tuple[Path, dict]]:
    """Backups in `dest`, newest first."""
    try:
        paths = [p for p in dest.iterdir() if p.is_file() and _NAME.match(p.name)]
    except OSError:
        return []
    out = []
    for p in paths:
        info = backup_info(p)
        if info:
            out.append((p, info))
    out.sort(key=lambda t: t[1].get("made", ""), reverse=True)
    return out


def restore_backup(path: Path, data: Path, dest: Path, *, version: str = "") -> tuple[list[str], Path | None]:
    """Put a backup's files back into `data`. Whatever is there now is saved
    first as a "before-restore" backup in `dest`. Returns (files restored,
    that safety backup or None if there was nothing to save)."""
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n in USER_FILES]  # nothing else, no paths
        if "settings.json" not in names:
            raise ValueError("that isn't an N4LR DX Client backup (no settings in it)")
        safety = None
        if (data / "settings.json").is_file():
            safety = make_backup(data, dest, version=version, note="before-restore")
        data.mkdir(parents=True, exist_ok=True)
        for n in names:
            tmp = data / (n + ".restoring")
            tmp.write_bytes(z.read(n))
            tmp.replace(data / n)
    return names, safety
