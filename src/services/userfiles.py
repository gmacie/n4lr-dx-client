"""Your own files in the data folder, one per kind of thing (0.9.13 on):

  settings.json   app settings: cluster, columns, colours, bands...
  alerts.json     your alarms (Alarms tab) and the built-in ones (Challenge, FFMA, ...)
  watch.json      the Watch tab's calls (and which of them are spoken)
  blocks.json     the Block tab's calls, spotters and nodes
  logbook.json    your LoTW log

Before 0.9.13 the alerts and the watch list shared triggers.json, and the
block list sat inside settings.json. `migrate` splits those on the first
start (after a safety backup) and the rest of the app only sees the new
files. `parts_of` reads either layout, so old backups can still be
restored part by part.
"""

from __future__ import annotations

import json
import logging
from dataclasses import replace
from pathlib import Path

from engine import Trigger, load_triggers, save_triggers

log = logging.getLogger(__name__)

SETTINGS, ALERTS, WATCH, BLOCKS, LOGBOOK = "settings.json", "alerts.json", "watch.json", "blocks.json", "logbook.json"
OLD_TRIGGERS = "triggers.json"
CREDITS = "dxcc_credits.adi"
WATCH_IDS = ("watch", "voice")  # the triggers whose call lists live in watch.json

# The parts a backup can restore, in the order shown, and their files.
PARTS = {
    "settings": ("Settings", (SETTINGS,)),
    "alerts": ("Alarms", (ALERTS,)),
    "watch": ("Watch list", (WATCH,)),
    "blocks": ("Block list", (BLOCKS,)),
    "logbook": ("LoTW log", (LOGBOOK, CREDITS)),
}
USER_FILES = (SETTINGS, ALERTS, WATCH, BLOCKS, LOGBOOK, CREDITS)
OLD_FILES = (OLD_TRIGGERS,)  # still read from older copies and backups


# ------------------------------------------------------------ watch lists
def split_watch(triggers: list[Trigger]) -> tuple[list[Trigger], dict]:
    """(triggers with the Watch/Voice call lists taken out, those lists)."""
    lists: dict[str, list] = {}
    out = []
    for t in triggers:
        if t.id in WATCH_IDS and "watch_list" in t.conditions:
            lists[t.id] = list(t.conditions["watch_list"].get("any") or [])
            cond = dict(t.conditions)
            cond["watch_list"] = {"any": []}
            t = replace(t, conditions=cond)
        out.append(t)
    return out, lists


def join_watch(triggers: list[Trigger], lists: dict) -> list[Trigger]:
    """Put the call lists from watch.json back into the Watch/Voice triggers."""
    out = []
    for t in triggers:
        if t.id in WATCH_IDS and t.id in lists:
            cond = dict(t.conditions)
            cond["watch_list"] = {"any": list(lists[t.id] or [])}
            t = replace(t, conditions=cond)
        out.append(t)
    return out


def _write_json(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(path)


def save_alerts_and_watch(folder: Path, triggers: list[Trigger]) -> None:
    alerts, lists = split_watch(list(triggers))
    save_triggers(folder / ALERTS, alerts)
    _write_json(folder / WATCH, {"watch": lists.get("watch", []), "voice": lists.get("voice", [])})


def read_watch(path: Path) -> dict:
    d = json.loads(path.read_text(encoding="utf-8"))
    return {k: list(d.get(k) or []) for k in WATCH_IDS}


def load_alerts_and_watch(folder: Path) -> list[Trigger] | None:
    """Your alerts with the watch lists in, or None if there are none yet."""
    if not (folder / ALERTS).exists():
        return None
    triggers = load_triggers(folder / ALERTS)
    if (folder / WATCH).exists():
        triggers = join_watch(triggers, read_watch(folder / WATCH))
    return triggers


# ------------------------------------------------------------ block list
EMPTY_BLOCKS = {"calls": [], "spotters": [], "nodes": [], "words": []}


def load_blocks(folder: Path) -> dict:
    p = folder / BLOCKS
    if not p.exists():
        return dict(EMPTY_BLOCKS)
    return json.loads(p.read_text(encoding="utf-8"))


def save_blocks(folder: Path, blocks: dict) -> None:
    _write_json(folder / BLOCKS, blocks)


# ------------------------------------------------------------ migration
def needs_migration(folder: Path) -> bool:
    if (folder / OLD_TRIGGERS).exists() and not (folder / ALERTS).exists():
        return True
    return _old_blocklist(folder) is not None and not (folder / BLOCKS).exists()


def _old_blocklist(folder: Path) -> dict | None:
    p = folder / SETTINGS
    try:
        raw = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except (OSError, ValueError):
        return None
    return raw.get("blocklist") if isinstance(raw.get("blocklist"), dict) else None


def migrate(folder: Path) -> list[str]:
    """Split triggers.json into alerts.json + watch.json, and move the block
    list out of settings.json into blocks.json. Returns what was done. The
    old triggers.json is removed only after the new files are written."""
    done = []
    old = folder / OLD_TRIGGERS
    if old.exists() and not (folder / ALERTS).exists():
        save_alerts_and_watch(folder, load_triggers(old))
        old.unlink()
        done.append("triggers.json -> alerts.json + watch.json")
    bl = _old_blocklist(folder)
    if bl is not None:
        if not (folder / BLOCKS).exists():
            save_blocks(folder, bl)
            done.append("block list -> blocks.json")
        raw = json.loads((folder / SETTINGS).read_text(encoding="utf-8"))
        raw.pop("blocklist", None)
        _write_json(folder / SETTINGS, raw)
    if done:
        log.info("data folder updated to separate files: %s", "; ".join(done))
    return done


# ------------------------------------------------------------ backups: parts
def parts_of(files: dict[str, bytes]) -> dict[str, dict[str, bytes]]:
    """Which parts a set of files (a backup's, by name) can restore, as the
    files each part would write. Reads the old layout too: triggers.json
    (alerts + watch list) and a block list inside settings.json."""
    out: dict[str, dict[str, bytes]] = {}
    settings = files.get(SETTINGS)
    raw = None
    if settings is not None:
        try:
            raw = json.loads(settings)
        except ValueError:
            raw = None
    if raw is not None:
        old_bl = raw.pop("blocklist", None)
        out["settings"] = {SETTINGS: json.dumps(raw, indent=2).encode()}
        if BLOCKS not in files and isinstance(old_bl, dict):
            out["blocks"] = {BLOCKS: json.dumps(old_bl, indent=2).encode()}
    if ALERTS in files:
        out["alerts"] = {ALERTS: files[ALERTS]}
    if WATCH in files:
        out["watch"] = {WATCH: files[WATCH]}
    if BLOCKS in files:
        out["blocks"] = {BLOCKS: files[BLOCKS]}
    if OLD_TRIGGERS in files and (ALERTS not in files or WATCH not in files):
        try:
            d = json.loads(files[OLD_TRIGGERS])
            items = d.get("triggers", d) if isinstance(d, dict) else d
            alerts, lists = split_watch([Trigger.from_dict(x) for x in items])
        except Exception:  # an unreadable old file: those parts just aren't offered
            log.warning("backup's triggers.json couldn't be read")
            alerts, lists = None, None
    else:
        alerts = lists = None
    if alerts is not None:
        if ALERTS not in files:
            out["alerts"] = {ALERTS: json.dumps({"triggers": [t.to_dict() for t in alerts]}, indent=2).encode()}
        if WATCH not in files:
            out["watch"] = {WATCH: json.dumps({"watch": lists.get("watch", []), "voice": lists.get("voice", [])},
                                              indent=2).encode()}
    lb = {n: files[n] for n in (LOGBOOK, CREDITS) if n in files}
    if LOGBOOK in lb:
        out["logbook"] = lb
    return out


def describe(part: str, files: dict[str, bytes]) -> str:
    """A short count for the restore list, e.g. "12 entries"."""
    try:
        if part == "alerts":
            d = json.loads(files[ALERTS])
            items = d.get("triggers", d) if isinstance(d, dict) else d
            mine = [x for x in items if str(x.get("id", "")).startswith("user-")]
            return f"{len(mine)} of your own, plus the built-in ones"
        if part == "watch":
            d = json.loads(files[WATCH])
            calls = {e.get("call") for k in WATCH_IDS for e in d.get(k) or []}
            return f"{len(calls)} calls"
        if part == "blocks":
            d = json.loads(files[BLOCKS])
            n = sum(len(d.get(k) or []) for k in ("calls", "spotters", "nodes", "words"))
            return f"{n} entries"
        if part == "settings":
            d = json.loads(files[SETTINGS])
            return d.get("callsign") or ""
        if part == "logbook":
            d = json.loads(files[LOGBOOK])
            return f"last sync {d.get('last_sync') or '?'}"
    except (ValueError, KeyError, AttributeError, TypeError):
        pass
    return ""
