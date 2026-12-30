"""Triggers: data-driven filters, HamAlert style.

A trigger is JSON like:

    {
      "id": "ja-high-bands",
      "name": "JA on 17/12m heard in NA",
      "enabled": true,
      "conditions": {
        "band":         {"any": ["17m", "12m"]},
        "dx_dxcc":      {"any": [339]},
        "spotter_cont": {"any": ["NA"]},
        "mode_group":   {"none": ["DIGI"]}
      },
      "actions": [{"type": "highlight", "color": "#ffd54f"},
                  {"type": "voice", "text": "{call} {band}"}],
      "cooldown_min": 10
    }

Rules:
  * Fields are ANDed together.
  * Inside a field, `any` is OR ("band is 17m OR 12m").
  * `none` excludes ("mode group is NOT DIGI"). A field can have both.
  * An empty or missing list means "no restriction" (nothing ticked in the UI).
  * If the spot doesn't know a value (None): `any` fails, `none` passes.
  * Unknown fields, bad patterns or bad ranges raise TriggerError when the
    trigger is loaded, not when a spot arrives.

Triggers are compiled once into a tuple of small predicate functions, so
matching a spot is just calling them.
"""

from __future__ import annotations

import fnmatch
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

from .spot import Spot

Predicate = Callable[[Spot], bool]


class TriggerError(ValueError):
    pass


# field name -> kind
_UPPER_SET = "upper_set"
_LOWER_SET = "lower_set"
_INT_SET = "int_set"
_PATTERN = "pattern"  # wildcard: VP8*, J?1*, [JK]A*
_RANGE = "range"  # [[lo, hi], ...]
_REGEX = "regex"  # case-insensitive search in text
_TAGS = "tags"  # spot value is a set
_WATCH = "watch"  # list of {"call": pattern, "bands": [...]}: call AND (no bands = all bands)
_PREFIX = "prefix"  # call starts with: EA8 matches EA8ABC, EA8/DL1ABC and DL1ABC/EA8

FIELDS: dict[str, str] = {
    "dx_call": _PATTERN,
    "dx_prefix": _PREFIX,
    "dx_base_call": _PATTERN,  # the call without /P, EA8/ etc.
    "spotter": _PATTERN,
    "dx_grid": _PATTERN,
    "dx_state": _UPPER_SET,  # US state / VE province (CC Cluster's spots carry it)
    "band": _LOWER_SET,
    "source": _LOWER_SET,
    "mode": _UPPER_SET,
    "mode_group": _UPPER_SET,
    "dx_cont": _UPPER_SET,
    "spotter_cont": _UPPER_SET,
    "dx_dxcc": _INT_SET,
    "spotter_dxcc": _INT_SET,
    "dx_cq": _INT_SET,
    "spotter_cq": _INT_SET,
    "dx_itu": _INT_SET,
    "spotter_itu": _INT_SET,
    "freq_khz": _RANGE,
    "utc_hhmm": _RANGE,  # spot time as HHMM UTC, e.g. [[2200, 2359], [0, 600]]
    "comment": _REGEX,
    "needs": _TAGS,
    # Watch-list style: each entry is a call pattern with its own bands.
    # {"watch_list": {"any": [{"call": "3W9A"}, {"call": "VP8*", "bands": ["20m", "17m"]}]}}
    "watch_list": _WATCH,
}

# Fields that make sense in a cooldown key (single, hashable values).
_KEYABLE = {f for f, k in FIELDS.items() if k not in (_REGEX, _TAGS, _RANGE, _WATCH, _PREFIX)}
_SUFFIXES = {"P", "M", "MM", "AM", "QRP", "A", "B", "LH"}


def base_call(call: str) -> str:
    """DL1ABC/P -> DL1ABC, EA8/DL1ABC -> DL1ABC: the longest part."""
    parts = [p for p in (call or "").upper().split("/") if p]
    return max(parts, key=len) if parts else ""


# fields that test something derived from the spot
_ATTR: dict[str, Callable[[Spot], Any]] = {
    "dx_prefix": lambda s: s.dx_call,
    "dx_base_call": lambda s: base_call(s.dx_call) if s.dx_call else None,
    "utc_hhmm": lambda s: s.time.hour * 100 + s.time.minute if s.time else None,
}
DEFAULT_COOLDOWN_KEY = ("dx_call", "band", "mode")


# ---------------------------------------------------------------- testers
# Each builder turns a list of condition values into fn(spot_value) -> bool
# meaning "the spot value matches at least one of them".


def _build_tester(fname: str, kind: str, values: list[Any]) -> Callable[[Any], bool]:
    if kind == _UPPER_SET:
        s = frozenset(str(v).strip().upper() for v in values)
        return lambda v: v.upper() in s

    if kind == _LOWER_SET:
        s = frozenset(str(v).strip().lower() for v in values)
        return lambda v: v.lower() in s

    if kind == _INT_SET:
        try:
            s = frozenset(int(v) for v in values)
        except (TypeError, ValueError):
            raise TriggerError(f"{fname}: values must be whole numbers, got {values!r}")
        return lambda v: v in s

    if kind == _PREFIX:
        pre = tuple(str(p).strip().upper() for p in values if str(p).strip())
        if len(pre) != len(values):
            raise TriggerError(f"{fname}: empty prefix in {values!r}")

        def starts(v: str) -> bool:
            v = v.upper()
            if v.startswith(pre):
                return True
            # EA8/DL1ABC is caught above; DL1ABC/EA8 here (but not by /P, /M ...)
            return "/" in v and any(p.startswith(pre) for p in v.split("/")[1:] if p not in _SUFFIXES)
        return starts

    if kind == _PATTERN:
        parts = []
        for p in values:
            if not isinstance(p, str) or not p.strip():
                raise TriggerError(f"{fname}: empty or non-text pattern {p!r}")
            parts.append(fnmatch.translate(p.strip().upper()))
        rx = re.compile("|".join(parts))
        return lambda v: rx.match(v.upper()) is not None

    if kind == _RANGE:
        ranges = []
        for r in values:
            try:
                lo, hi = (float(x) for x in r)
            except (TypeError, ValueError):
                raise TriggerError(f"{fname}: each range must be [low, high], got {r!r}")
            if lo > hi:
                raise TriggerError(f"{fname}: range low > high in {r!r}")
            ranges.append((lo, hi))
        ranges_t = tuple(ranges)
        return lambda v: any(lo <= v <= hi for lo, hi in ranges_t)

    if kind == _REGEX:
        for p in values:
            try:
                re.compile(p)
            except (re.error, TypeError) as e:
                raise TriggerError(f"{fname}: bad pattern {p!r}: {e}")
        rx = re.compile("|".join(f"(?:{p})" for p in values), re.IGNORECASE)
        return lambda v: rx.search(v) is not None

    if kind == _TAGS:
        s = frozenset(str(v).strip().lower() for v in values)
        return lambda v: not s.isdisjoint(v)

    raise AssertionError(kind)  # pragma: no cover


def _compile_watch(fname: str, entries: list[Any]) -> Callable[[Spot], bool]:
    compiled = []
    for ent in entries:
        if not isinstance(ent, dict) or not isinstance(ent.get("call"), str) or not ent["call"].strip():
            raise TriggerError(f"{fname}: each entry needs a call, got {ent!r}")
        extra = set(ent) - {"call", "bands", "history", "phone"}  # the app's spot history / phone alert, not match rules
        if extra:
            raise TriggerError(f"{fname}: unknown keys {sorted(extra)} in {ent!r}")
        bands = ent.get("bands") or []
        if not isinstance(bands, list):
            raise TriggerError(f"{fname}: bands must be a list in {ent!r}")
        rx = re.compile(fnmatch.translate(ent["call"].strip().upper()))
        compiled.append((rx, frozenset(str(b).strip().lower() for b in bands)))

    def test(spot: Spot) -> bool:
        call = spot.dx_call.upper()
        for rx, bands in compiled:
            if rx.match(call) and (not bands or (spot.band or "") in bands):
                return True
        return False

    return test


def _compile_condition(fname: str, spec: Any) -> Predicate | None:
    kind = FIELDS.get(fname)
    if kind is None:
        raise TriggerError(f"unknown field {fname!r}")
    if kind == _WATCH:
        if not isinstance(spec, dict) or set(spec) - {"any", "none"}:
            raise TriggerError(f"{fname}: expected {{'any': [...], 'none': [...]}}, got {spec!r}")
        any_e, none_e = spec.get("any") or [], spec.get("none") or []
        if not any_e and not none_e:
            # an empty call list matches no spots: unlike other fields, "no calls
            # listed" must never mean "every call" (a whole screen of alerts)
            return lambda spot: False
        any_t = _compile_watch(fname, any_e) if any_e else None
        none_t = _compile_watch(fname, none_e) if none_e else None

        def watch_pred(spot: Spot) -> bool:
            if any_t is not None and not any_t(spot):
                return False
            return not (none_t is not None and none_t(spot))

        return watch_pred
    if not isinstance(spec, dict):
        raise TriggerError(f"{fname}: expected {{'any': [...], 'none': [...]}}, got {spec!r}")
    extra = set(spec) - {"any", "none"}
    if extra:
        raise TriggerError(f"{fname}: unknown keys {sorted(extra)}")

    any_vals = spec.get("any") or []
    none_vals = spec.get("none") or []
    for label, vals in (("any", any_vals), ("none", none_vals)):
        if not isinstance(vals, list):
            raise TriggerError(f"{fname}.{label}: expected a list, got {vals!r}")
    if not any_vals and not none_vals:
        return None

    any_t = _build_tester(fname, kind, any_vals) if any_vals else None
    none_t = _build_tester(fname, kind, none_vals) if none_vals else None
    has_any = any_t is not None

    def pred(spot: Spot) -> bool:
        v = _ATTR[fname](spot) if fname in _ATTR else getattr(spot, fname)
        if v is None:
            return not has_any
        if any_t is not None and not any_t(v):
            return False
        if none_t is not None and none_t(v):
            return False
        return True

    pred.__name__ = f"cond_{fname}"
    return pred


# ---------------------------------------------------------------- Trigger


@dataclass
class Trigger:
    id: str
    name: str
    enabled: bool = True
    conditions: dict[str, Any] = field(default_factory=dict)
    actions: list[Any] = field(default_factory=list)
    cooldown_min: float = 0.0
    cooldown_key: tuple[str, ...] = DEFAULT_COOLDOWN_KEY
    _preds: tuple[Predicate, ...] = field(default=(), init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip():
            raise TriggerError("trigger needs a non-empty id")
        if not isinstance(self.conditions, dict):
            raise TriggerError(f"{self.id}: conditions must be an object")
        try:
            self.cooldown_min = float(self.cooldown_min)
        except (TypeError, ValueError):
            raise TriggerError(f"{self.id}: cooldown_min must be a number")
        if self.cooldown_min < 0:
            raise TriggerError(f"{self.id}: cooldown_min can't be negative")
        self.cooldown_key = tuple(self.cooldown_key)
        bad = [f for f in self.cooldown_key if f not in _KEYABLE]
        if bad:
            raise TriggerError(f"{self.id}: can't use {bad} in cooldown_key")

        preds = []
        for fname, spec in self.conditions.items():
            try:
                p = _compile_condition(fname, spec)
            except TriggerError as e:
                raise TriggerError(f"{self.id}: {e}") from None
            if p is not None:
                preds.append(p)
        self._preds = tuple(preds)

    @property
    def cooldown_s(self) -> float:
        return self.cooldown_min * 60.0

    def matches(self, spot: Spot) -> bool:
        if not self.enabled:
            return False
        for p in self._preds:
            if not p(spot):
                return False
        return True

    # -- JSON round trip --

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Trigger":
        if not isinstance(d, dict):
            raise TriggerError(f"trigger must be an object, got {d!r}")
        known = {"id", "name", "enabled", "conditions", "actions", "cooldown_min", "cooldown_key"}
        extra = set(d) - known
        if extra:
            raise TriggerError(f"{d.get('id', '?')}: unknown keys {sorted(extra)}")
        return cls(
            id=d.get("id", ""),
            name=d.get("name") or d.get("id", ""),
            enabled=bool(d.get("enabled", True)),
            conditions=d.get("conditions") or {},
            actions=list(d.get("actions") or []),
            cooldown_min=d.get("cooldown_min", 0),
            cooldown_key=tuple(d.get("cooldown_key") or DEFAULT_COOLDOWN_KEY),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "enabled": self.enabled,
            "conditions": self.conditions,
            "actions": self.actions,
            "cooldown_min": self.cooldown_min,
        }
        if self.cooldown_key != DEFAULT_COOLDOWN_KEY:
            out["cooldown_key"] = list(self.cooldown_key)
        return out


def load_triggers(path: str | Path) -> list[Trigger]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    items = data.get("triggers", data) if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise TriggerError("trigger file must hold a list (or {'triggers': [...]})")
    return [Trigger.from_dict(d) for d in items]


def save_triggers(path: str | Path, triggers: Iterable[Trigger]) -> None:
    data = {"triggers": [t.to_dict() for t in triggers]}
    p = Path(path)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(p)  # atomic: a crash mid-save can't leave a half file
