"""Carrying settings between versions, and backups.

A new version is usually unzipped into a new folder (Windows "Extract All"
names the folder after the zip), so it starts with an empty data folder.
`find_previous` looks in the folders beside it for an earlier copy of the
app that has settings, so the new one can offer to copy them over.

Backups are zips of your own files (settings, alerts, watch list, block
list, LoTW log) in a folder of their own, by default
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

from services import userfiles  # noqa: E402

# Your own files: in backups and copied from a previous version. triggers.json
# is the pre-0.9.13 alerts + watch list, still taken from older copies.
USER_FILES = userfiles.USER_FILES + userfiles.OLD_FILES
# Downloads: copied from a previous version too (saves fetching them again).
CACHE_FILES = ("cty.dat", "lotw-user-activity.csv", "clusters.json")
INFO = "backup-info.json"
_NAME = re.compile(r"^n4lr-dx-client-backup-(\d{4}-\d{2}-\d{2}-\d{4,6})(?:-(.+))?\.zip$")


# --------------------------------------------------------------- previous version
def _is_app_folder(d: Path) -> bool:
    """A folder holding a built copy of the app (its .exe), not just any app:
    lrspots.exe since 0.9.23, n4lr-dx-client.exe before."""
    try:
        return any(re.sub(r"[^a-z0-9]", "", p.stem.lower()).startswith(("lrspots", "n4lrdxclient"))
                   for p in d.glob("*.exe"))
    except OSError:
        return False


_FOLDERS = ("userdata", "data")  # where a copy keeps your files: userdata since 0.9.24, data before


def user_folder_of(app_dir: Path) -> Path | None:
    """The folder of a copy of the app that holds your settings: userdata\\
    (0.9.24 on), or data\\ (0.9.2 to 0.9.23). None if it has none."""
    for name in _FOLDERS:
        if (app_dir / name / "settings.json").is_file():
            return app_dir / name
    return None


def find_previous(data: Path) -> Path | None:
    """The data folder of the most recently used other copy of the app beside
    this one, if this copy has no settings yet."""
    found = find_previous_all(data)
    return found[0] if found else None


def find_previous_all(data: Path) -> list[Path]:
    """The data folders of every other copy of the app beside this one that
    has settings, most recently used first (none if this copy already has
    settings). Looks at the folders next to this app's folder, one level
    inside them, and the folder this copy sits in: Windows' Extract All adds
    the zip's name as a folder, so unzipping into the old copy's folder puts
    the new one inside it."""
    data = Path(data)
    if (data / "settings.json").exists():
        return []
    app_dir = data.parent
    found = []
    outer = app_dir.parent  # e.g. C:\Ham\LRspots when this is C:\Ham\LRspots\LRspots-v0.9.24-windows
    try:
        d = user_folder_of(outer)
        if d is not None and _is_app_folder(outer) and outer.resolve() != app_dir.resolve():
            found.append(((d / "settings.json").stat().st_mtime, d))
    except OSError:
        pass
    try:
        siblings = [d for d in app_dir.parent.iterdir() if d.is_dir()]
    except OSError:
        return []
    for d in siblings:
        try:
            if d.resolve() == app_dir.resolve():
                continue
            candidates = [d] + [c for c in d.iterdir() if c.is_dir() and c.name not in _FOLDERS]
        except OSError:
            continue
        for c in candidates:
            u = user_folder_of(c)
            if u is not None and _is_app_folder(c) and c.resolve() != app_dir.resolve():
                found.append(((u / "settings.json").stat().st_mtime, u))
    return [d for _, d in sorted(found, key=lambda t: t[0], reverse=True)]


def copy_previous(src: Path, dst: Path) -> list[str]:
    """Copy your files, downloads and spot history from an earlier copy's
    folder (userdata, or data before 0.9.24)."""
    dst.mkdir(parents=True, exist_ok=True)
    copied = []
    for name in USER_FILES + CACHE_FILES:
        if (src / name).is_file():
            shutil.copy2(src / name, dst / name)
            copied.append(name)
    for sub in ("history", "lotw"):  # spot history, LoTW files and new confirmations too
        if (src / sub).is_dir() and not (dst / sub).exists():
            shutil.copytree(src / sub, dst / sub)
            copied.append(sub)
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
        files = read_backup(path)
        with zipfile.ZipFile(path) as z:
            info = json.loads(z.read(INFO)) if INFO in z.namelist() else {}
        info.setdefault("files", sorted(files))
        parts = userfiles.parts_of(files)
        info["parts"] = {p: userfiles.describe(p, parts[p]) for p in userfiles.PARTS if p in parts}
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


def read_backup(path: Path) -> dict[str, bytes]:
    """A backup's own files, by name (nothing else, no folders)."""
    with zipfile.ZipFile(path) as z:
        return {n: z.read(n) for n in z.namelist() if n in USER_FILES}


def restore_backup(path: Path, data: Path, dest: Path, *, parts: list[str] | None = None,
                   version: str = "") -> tuple[list[str], Path | None]:
    """Put a backup's parts back into `data`: all of them, or just `parts`
    (keys of userfiles.PARTS). Whatever is there now is saved first as a
    "before-restore" backup in `dest`. Works with backups from before 0.9.13
    too. Returns (the parts restored, that safety backup or None)."""
    available = userfiles.parts_of(read_backup(path))
    if not available:
        raise ValueError("that isn't an N4LR DX Client backup (nothing in it to restore)")
    chosen = [p for p in (parts or list(userfiles.PARTS)) if p in available]
    if not chosen:
        raise ValueError("none of the chosen parts are in that backup")
    safety = None
    if (data / "settings.json").is_file():
        safety = make_backup(data, dest, version=version, note="before-restore")
    data.mkdir(parents=True, exist_ok=True)
    for part in chosen:
        for name, content in available[part].items():
            tmp = data / (name + ".restoring")
            tmp.write_bytes(content)
            tmp.replace(data / name)
    old = data / userfiles.OLD_TRIGGERS
    if old.exists() and ("alerts" in chosen or "watch" in chosen):
        old.unlink()  # superseded by the restored alerts.json / watch.json
    return chosen, safety
