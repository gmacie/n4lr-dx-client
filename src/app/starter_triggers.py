"""The triggers a new install starts with.

They reproduce the old app's five highlight types, in the old priority
order (first match picks the row colour), with the old colours:
Watch (yellow since 0.9.20), Challenge (orange since 0.9.20), FFMA (cyan),
VUCC (blue).
Since 0.9.18 also ATNO and ATNO MODE (red; purple in 0.9.18), ahead of
Challenge, with the DXCC tab. Voice has no
colour of its own: its calls are also on the Watch list (red), and the
Voice trigger only speaks them.
"""

from __future__ import annotations

from engine import Trigger

RED_400 = "#EF5350"
ORANGE_400 = "#FFA726"
PURPLE_400 = "#AB47BC"
AMBER_200 = "#FFE082"
CYAN_200 = "#80DEEA"
BLUE_700 = "#1976D2"
LAVENDER_200 = "#B39DDB"  # WAS (0.9.32)
TEAL_200 = "#80CBC4"  # CQ DX Marathon (0.9.34)
LIGHT_GREEN_200 = "#C5E1A5"  # its Challenge


def starter_triggers(watch: list[str] | None = None, voice: list[str] | None = None) -> list[Trigger]:
    watch = [c.upper() for c in (watch or [])]
    voice = [c.upper() for c in (voice or [])]
    watch = watch + [c for c in voice if c not in watch]
    return [
        Trigger(
            id="watch", name="Watch",
            conditions={"watch_list": {"any": [{"call": c} for c in watch]}},
            actions=[{"type": "highlight", "color": AMBER_200}, {"type": "show_always"}],
        ),
        Trigger(
            id="voice", name="Voice",
            conditions={"watch_list": {"any": [{"call": c} for c in voice]}},
            actions=[{"type": "voice", "text": "{call} on {band}"}],
            cooldown_min=10,
        ),
        *atno_triggers(),
        Trigger(
            id="challenge", name="Challenge",
            # 60m isn't an ARRL Challenge band, but its slots are flagged too (0.9.14)
            conditions={"needs": {"any": ["new_band_dxcc"]}},
            actions=[{"type": "highlight", "color": ORANGE_400}, {"type": "bold"}],
        ),
        was_trigger(),
        *marathon_triggers(),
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


def atno_triggers() -> list[Trigger]:
    """ATNO: an entity you haven't confirmed. ATNO MODE: one you still need
    confirmed on this mode (CW, SSB or digital). Both red; they follow the
    DXCC tab. The Alerts column adds " - W" when you've worked it (alert_label)."""
    return [
        Trigger(
            id="atno", name="ATNO",
            conditions={"needs": {"any": ["new_dxcc", "unconfirmed_dxcc"]}},
            actions=[{"type": "highlight", "color": RED_400}, {"type": "bold"}],
        ),
        Trigger(
            id="atno_mode", name="ATNO MODE",
            conditions={"needs": {"any": ["new_mode_dxcc"], "none": ["new_dxcc", "unconfirmed_dxcc"]}},
            actions=[{"type": "highlight", "color": RED_400}, {"type": "bold"}],
        ),
    ]


def was_trigger() -> Trigger:
    """WAS: a spot of a US state you haven't confirmed (needs the spot's
    state, which CC Cluster's spots carry). Follows the States tab switch."""
    return Trigger(
        id="was", name="WAS",
        conditions={"needs": {"any": ["new_state"]}},
        actions=[{"type": "highlight", "color": LAVENDER_200}, {"type": "bold"}],
    )


def marathon_triggers() -> list[Trigger]:
    """CQ DX Marathon: a country or zone not worked yet this year (follows the
    Marathon tab's switch), and the Challenge: not yet on this band, 80-10 m
    (follows the Challenge switch on that tab). Worked is enough."""
    return [
        Trigger(id="marathon", name="Marathon", enabled=False,  # on with the Marathon tab
                conditions={"needs": {"any": ["new_marathon_dxcc", "new_marathon_zone"]}},
                actions=[{"type": "highlight", "color": TEAL_200}, {"type": "bold"}]),
        Trigger(id="marathon_challenge", name="Marathon Challenge", enabled=False,  # and its Challenge
                conditions={"needs": {"any": ["new_marathon_band_dxcc", "new_marathon_band_zone"]}},
                actions=[{"type": "highlight", "color": LIGHT_GREEN_200}]),
    ]


OPTIONAL = {"ffma": "show_ffma", "vucc": "show_vucc", "atno": "show_dxcc", "atno_mode": "show_dxcc",
            "was": "show_states", "marathon": "show_marathon", "marathon_challenge": "marathon_challenge"}


# built-in highlight colours, set again on every start so older files follow
# 0.9.20: Watch yellow and Challenge orange (swapped)
BUILTIN_COLORS = {"watch": AMBER_200, "challenge": ORANGE_400, "atno": RED_400, "atno_mode": RED_400,
                  "was": LAVENDER_200, "marathon": TEAL_200, "marathon_challenge": LIGHT_GREEN_200}


def apply_switches(triggers: list[Trigger], show_ffma: bool, show_vucc: bool,
                   show_dxcc: bool = True, show_states: bool = True, show_marathon: bool = False,
                   marathon_challenge: bool = False) -> list[Trigger]:
    """The colour labels on Live Spots are labels, not switches, so every
    trigger is on, except FFMA / VUCC when those are turned off in Settings.
    Also repairs older files: a Watch / Voice trigger left with no call list
    (it used to be switched off instead) gets an empty one, which matches no
    spots rather than every spot. And the Challenge trigger no longer
    leaves out 60m (it did until 0.9.13)."""
    want = {"ffma": show_ffma, "vucc": show_vucc, "atno": show_dxcc, "atno_mode": show_dxcc,
            "was": show_states, "marathon": show_marathon,
            "marathon_challenge": show_marathon and marathon_challenge}
    if not any(t.id == "atno" for t in triggers):  # files from before 0.9.18
        triggers = list(triggers) + atno_triggers()
    if not any(t.id == "was" for t in triggers):  # files from before 0.9.32
        triggers = list(triggers) + [was_trigger()]
    if not any(t.id == "marathon" for t in triggers):  # files from before 0.9.34
        triggers = list(triggers) + marathon_triggers()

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
        if t.id in BUILTIN_COLORS:  # 0.9.19: Watch orange (was red), ATNO red (was purple)
            actions = [{**a, "color": BUILTIN_COLORS[t.id]}
                       if isinstance(a, dict) and a.get("type") == "highlight" else a for a in actions]
        if t.id == "watch" and "voice" in conds:
            have = {e.get("call") for e in cond["watch_list"].get("any") or []}
            extra = [e for e in (conds["voice"]["watch_list"].get("any") or []) if e.get("call") not in have]
            if extra:
                cond["watch_list"] = {"any": list(cond["watch_list"].get("any") or []) + extra}
        on = t.enabled if t.id.startswith("user-") else want.get(t.id, True)  # user alerts keep their switch
        out.append(Trigger(id=t.id, name=t.name, enabled=on, conditions=cond,
                           actions=actions, cooldown_min=t.cooldown_min, cooldown_key=t.cooldown_key))
    return out
