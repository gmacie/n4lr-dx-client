"""The triggers a new install starts with.

They reproduce the old app's five highlight types, in the old priority
order (first match picks the row colour), with the old colours:
Watch (red), Voice (purple), Challenge (amber), FFMA (cyan), VUCC (blue).

An empty `any` list means "no restriction", so the Watch and Voice
triggers are disabled until they have calls in them.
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
    return [
        Trigger(
            id="watch", name="Watch", enabled=bool(watch),
            conditions={"watch_list": {"any": [{"call": c} for c in watch]}},
            actions=[{"type": "highlight", "color": RED_400}, {"type": "show_always"}],
        ),
        Trigger(
            id="voice", name="Voice", enabled=bool(voice),
            conditions={"watch_list": {"any": [{"call": c} for c in voice]}},
            actions=[{"type": "highlight", "color": PURPLE_400}, {"type": "show_always"},
                     {"type": "voice", "text": "{call} on {band}"}],
            cooldown_min=10,
        ),
        Trigger(
            id="challenge", name="Challenge",
            conditions={"needs": {"any": ["new_band_dxcc"]}, "band": {"none": ["60m"]}},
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
