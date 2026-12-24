"""Edit the call lists behind the Watch and Voice triggers.

Each list is the trigger's "watch_list" condition: entries of
{"call": pattern, "bands": [...]} where no bands means all bands.
Older trigger files kept a plain {"dx_call": {"any": [calls]}}; those are
read as all-bands entries and written back in the new form.
"""

from __future__ import annotations

from dataclasses import replace

from engine import Trigger

BANDS = ("160m", "80m", "60m", "40m", "30m", "20m", "17m", "15m", "12m", "10m", "6m", "4m", "2m")


def entries_of(trigger: Trigger) -> list[dict]:
    cond = trigger.conditions
    if "watch_list" in cond:
        return [{"call": e["call"].upper(), "bands": list(e.get("bands") or []),
                 "history": bool(e.get("history")), "phone": bool(e.get("phone"))}
                for e in cond["watch_list"].get("any") or []]
    calls = (cond.get("dx_call") or {}).get("any") or []
    return [{"call": c.upper(), "bands": [], "history": False, "phone": False} for c in calls]


def with_entries(trigger: Trigger, entries: list[dict]) -> Trigger:
    """A copy of the trigger using these entries. The list is kept even when
    empty: an empty watch list matches no spots, so the trigger stays on."""
    cond = {k: v for k, v in trigger.conditions.items() if k not in ("dx_call", "watch_list")}
    clean = []
    for e in entries:
        ent = {"call": e["call"].strip().upper()}
        bands = [b for b in BANDS if b in set(e.get("bands") or [])]
        if bands and len(bands) < len(BANDS):
            ent["bands"] = bands
        if e.get("history"):
            ent["history"] = True
        if e.get("phone"):
            ent["phone"] = True
        clean.append(ent)
    cond["watch_list"] = {"any": clean}
    return Trigger(id=trigger.id, name=trigger.name, enabled=True, conditions=cond,
                   actions=list(trigger.actions), cooldown_min=trigger.cooldown_min,
                   cooldown_key=trigger.cooldown_key)


def normalise_call(text: str) -> str | None:
    """Upper-case, no spaces; letters, digits, / and the wildcards * ? only."""
    c = (text or "").strip().upper()
    if not c or any(ch not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/*?" for ch in c):
        return None
    return c


def split_calls(text: str) -> tuple[list[str], list[str]]:
    """Several calls in one go, separated by spaces or commas:
    ("vp8pj, 3y0j k1abc", ...) -> (["VP8PJ", "3Y0J", "K1ABC"], the bad ones)."""
    good, bad = [], []
    for part in (text or "").replace(",", " ").replace(";", " ").split():
        c = normalise_call(part)
        if c is None:
            bad.append(part)
        elif c not in good:
            good.append(c)
    return good, bad


def add(entries: list[dict], call: str, bands: list[str]) -> list[dict]:
    """Add or replace `call` (no bands / all bands = every band)."""
    out = [e for e in entries if e["call"] != call]
    out.append({"call": call, "bands": [b for b in BANDS if b in set(bands)]})
    return sorted(out, key=lambda e: e["call"])


def remove(entries: list[dict], call: str) -> list[dict]:
    return [e for e in entries if e["call"] != call]


def set_band(entries: list[dict], call: str, band: str, on: bool) -> list[dict]:
    out = []
    for e in entries:
        if e["call"] == call:
            cur = set(e["bands"]) if e["bands"] else set(BANDS)  # [] means all
            cur = cur | {band} if on else cur - {band}
            if not cur:  # unticking the last band: keep it on that band rather than "all"
                cur = {band}
            e = {**e, "call": call, "bands": [] if cur == set(BANDS) else [b for b in BANDS if b in cur]}
        out.append(e)
    return out


# ---------------------------------------------------------------- one list, Voice per call
# The Watch tab shows a single list. Calls with Voice ticked live in the
# Voice trigger (purple + spoken), the rest in the Watch trigger (red).


def unified(watch: Trigger, voice: Trigger) -> list[dict]:
    """[{"call", "bands", "voice"}] sorted by call. Every watched call is in
    the Watch trigger (it gives the red highlight); the Voice trigger holds
    the ones to speak. A call only in Voice (files from before 0.8.1) is
    still listed, with voice on."""
    out = {e["call"]: {**e, "voice": False} for e in entries_of(watch)}  # history lives on the Watch entries
    for e in entries_of(voice):
        if e["call"] in out:
            out[e["call"]]["voice"] = True
        else:
            out[e["call"]] = {**e, "voice": True, "history": False, "phone": False}
    return [out[c] for c in sorted(out)]


def split(entries: list[dict]) -> tuple[list[dict], list[dict]]:
    """Back into (watch entries = every call, voice entries = the spoken ones)."""
    strip = lambda e: {"call": e["call"], "bands": e.get("bands") or []}  # noqa: E731
    return ([{**strip(e), "history": bool(e.get("history")), "phone": bool(e.get("phone"))} for e in entries],
            [strip(e) for e in entries if e.get("voice")])


def add_entry(entries: list[dict], call: str, bands: list[str], voice: bool,
              history: bool = False, phone: bool = False) -> list[dict]:
    out = [e for e in entries if e["call"] != call]
    out.append({"call": call, "bands": [b for b in BANDS if b in set(bands)], "voice": voice,
                "history": history, "phone": phone})
    return sorted(out, key=lambda e: e["call"])


def set_voice(entries: list[dict], call: str, on: bool) -> list[dict]:
    return [{**e, "voice": on} if e["call"] == call else e for e in entries]


def set_history(entries: list[dict], call: str, on: bool) -> list[dict]:
    return [{**e, "history": on} if e["call"] == call else e for e in entries]


def set_phone(entries: list[dict], call: str, on: bool) -> list[dict]:
    return [{**e, "phone": on} if e["call"] == call else e for e in entries]
