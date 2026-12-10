"""The triggers a new install starts with.

They reproduce the old app's five highlight types, in the old priority
order (first match picks the row colour), with the old colours:
Watch (red), Challenge (amber), FFMA (cyan), VUCC (blue). Voice has no
colour of its own: its calls are also on the Watch list (red), and the
Voice trigger only speaks them.
"""

from __future__ import annotations

from engine import Trigger

RED_400 = "#EF5350"
PURPLE_400 = "#AB47BC"
AMBER_200 = "#FFE082"
CYAN_200 = "#80DEEA"
BLUE_700 = "#1976D2"


def starter_triggers(watch: list[str] | None = None, voice: list[str] | None = None) -> list[Trigger]:
    watch = [c.upper() for c in (watch or [])]
    voice = [c.upper() for c in (voice or [])]
    watch = watch + [c for c in voice if c not in watch]
    return [
        Trigger(
            id="watch", name="Watch",
            conditions={"watch_list": {"any": [{"call": c} for c in watch]}},
            actions=[{"type": "highlight", "color": RED_400}, {"type": "show_always"}],
        ),
        Trigger(
            id="voice", name="Voice",
            conditions={"watch_list": {"any": [{"call": c} for c in voice]}},
            actions=[{"type": "voice", "text": "{call} on {band}"}],
            cooldown_min=10,
        ),
        Trigger(
            id="challenge", name="Challenge",
            # 60m isn't an ARRL Challenge band, but its slots are flagged too (0.9.14)
            conditions={"needs": {"any": ["new_band_dxcc"]}},
            actions=[{"type": "highlight", "color": AMBER_200}, {"type": "bold"}],
        ),
        Trigger(
            id="ffma", name="FFMA",
            conditions={"needs": {"any": ["new_ffma_grid"]}},
            actions=[{"type": "highlight", "color": CYAN_200}, {"type": "bold"}],
        ),
        Trigger(
            id="vucc", name="VUCC",
            conditions={"needs": {"any": ["new_band_grid"]}, "band": {"any": ["6m"]}},
            actions=[{"type": "highlight", "color": BLUE_700}],
        ),
    ]


OPTIONAL = {"ffma": "show_ffma", "vucc": "show_vucc"}  # trigger id -> Settings switch


def apply_switches(triggers: list[Trigger], show_ffma: bool, show_vucc: bool) -> list[Trigger]:
    """The colour labels on Live Spots are labels, not switches, so every
    trigger is on, except FFMA / VUCC when those are turned off in Settings.
    Also repairs older files: a Watch / Voice trigger left with no call list
    (it used to be switched off instead) gets an empty one, which matches no
    spots rather than every spot. And the Challenge trigger no longer
    leaves out 60m (it did until 0.9.13)."""
    want = {"ffma": show_ffma, "vucc": show_vucc}

    def calls_list(t: Trigger) -> dict:
        """Watch / Voice conditions as a watch_list. 0.4-0.6 kept these lists as
        dx_call, switched off when empty; an empty dx_call means "any call", so
        once 0.7.3 switched them on for good they matched every spot. In a
        watch_list, empty means none."""
        cond = dict(t.conditions)
        old = cond.pop("dx_call", None)
        if "watch_list" not in cond:
            calls = [str(c).upper() for c in ((old or {}).get("any") or [])]
            cond["watch_list"] = {"any": [{"call": c} for c in calls]}
        return cond

    conds = {t.id: (calls_list(t) if t.id in ("watch", "voice") else dict(t.conditions)) for t in triggers}
    out = []
    for t in triggers:
        cond = conds[t.id]
        if t.id == "challenge" and cond.get("band") == {"none": ["60m"]}:
            cond = {k: v for k, v in cond.items() if k != "band"}
        actions = list(t.actions)
        if t.id == "voice":
            # since 0.8.1 Voice only speaks; its calls are highlighted by Watch
            actions = [a for a in actions if not (isinstance(a, dict) and a.get("type") in
                                                  ("highlight", "bold", "show_always"))]
        if t.id == "watch" and "voice" in conds:
            have = {e.get("call") for e in cond["watch_list"].get("any") or []}
            extra = [e for e in (conds["voice"]["watch_list"].get("any") or []) if e.get("call") not in have]
            if extra:
                cond["watch_list"] = {"any": list(cond["watch_list"].get("any") or []) + extra}
        on = t.enabled if t.id.startswith("user-") else want.get(t.id, True)  # user alerts keep their switch
        out.append(Trigger(id=t.id, name=t.name, enabled=on, conditions=cond,
                           actions=actions, cooldown_min=t.cooldown_min, cooldown_key=t.cooldown_key))
    return out
