"""FilterEngine: runs every spot against the loaded triggers.

Two separate answers per spot, on purpose:

  * hits   - every trigger the spot matches. The UI uses this to colour /
             tag rows. No cooldown: a row should always show why it matched.
  * alerts - hits that also passed their trigger's cooldown. This is what
             drives voice / popup / push, so you don't hear the same JA on
             17m forty times as every skimmer reports him.

Keeping "does it match" apart from "should it make noise" is what stops
highlighting and alerting from tripping over each other.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Iterable

from .spot import Spot
from .triggers import Trigger, TriggerError


@dataclass(frozen=True, slots=True)
class Alert:
    trigger: Trigger
    spot: Spot


@dataclass(frozen=True, slots=True)
class MatchResult:
    hits: tuple[Trigger, ...]
    alerts: tuple[Alert, ...]

    @property
    def matched(self) -> bool:
        return bool(self.hits)


class FilterEngine:
    PRUNE_EVERY = 2000  # spots between cooldown-table cleanups

    def __init__(self, triggers: Iterable[Trigger] = (), clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._last_fired: dict[tuple, float] = {}
        self._since_prune = 0
        self._triggers: tuple[Trigger, ...] = ()
        self._max_cooldown = 0.0
        self.load(triggers)

    # -- trigger set --

    def load(self, triggers: Iterable[Trigger]) -> None:
        """Swap in a new trigger set. Cooldown memory is kept for any
        trigger id that's still present, so editing one trigger doesn't
        make every other one re-announce."""
        new = tuple(triggers)
        ids = [t.id for t in new]
        dupes = {i for i in ids if ids.count(i) > 1}
        if dupes:
            raise TriggerError(f"duplicate trigger ids: {sorted(dupes)}")
        keep = set(ids)
        self._last_fired = {k: v for k, v in self._last_fired.items() if k[0] in keep}
        self._triggers = new
        self._max_cooldown = max((t.cooldown_s for t in new), default=0.0)

    @property
    def triggers(self) -> tuple[Trigger, ...]:
        return self._triggers

    # -- matching --

    def matching(self, spot: Spot) -> list[Trigger]:
        return [t for t in self._triggers if t.matches(spot)]

    def process(self, spot: Spot) -> MatchResult:
        hits = self.matching(spot)
        if not hits:
            self._tick()
            return MatchResult((), ())

        now = self._clock()
        alerts = []
        for t in hits:
            if t.cooldown_s > 0:
                key = (t.id,) + tuple(getattr(spot, f) for f in t.cooldown_key)
                last = self._last_fired.get(key)
                if last is not None and now - last < t.cooldown_s:
                    continue
                self._last_fired[key] = now
            alerts.append(Alert(t, spot))

        self._tick(now)
        return MatchResult(tuple(hits), tuple(alerts))

    def reset_cooldowns(self) -> None:
        self._last_fired.clear()

    # -- housekeeping --

    def _tick(self, now: float | None = None) -> None:
        self._since_prune += 1
        if self._since_prune < self.PRUNE_EVERY:
            return
        self._since_prune = 0
        if now is None:
            now = self._clock()
        cutoff = now - self._max_cooldown
        self._last_fired = {k: v for k, v in self._last_fired.items() if v >= cutoff}
