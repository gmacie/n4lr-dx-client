"""Blocked DX calls, spotters and cluster nodes.

A blocked spot is dropped before anything else sees it: it never shows,
never highlights, never alerts or speaks, whatever the Watch list or the
Alerts say. Entries may use the wildcards * and ?.

  DX calls:  matched on the main call, so D2UY also blocks D2UY/P and EA8/D2UY
  spotters:  matched on the spotter's call without -SSID and without the RBN "-#"
  nodes:     the cluster node the spot came through (CC Cluster spots carry it)
"""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field

from engine import Spot
from engine.triggers import base_call

KINDS = ("calls", "spotters", "nodes")
LABELS = {"calls": "DX calls", "spotters": "Spotters", "nodes": "Nodes"}
_OK = re.compile(r"[A-Z0-9/*?#-]+")


def normalise(entry: str) -> str | None:
    """'  d2uy ' -> 'D2UY'; None if it isn't a call / pattern."""
    e = (entry or "").strip().upper()
    return e if e and _OK.fullmatch(e) else None


def _spotter_call(s: str | None) -> str:
    s = (s or "").upper()
    if s.endswith("-#"):
        s = s[:-2]
    return s.split("-")[0] if "-" in s else s


@dataclass
class BlockList:
    calls: list[str] = field(default_factory=list)
    spotters: list[str] = field(default_factory=list)
    nodes: list[str] = field(default_factory=list)

    def __post_init__(self):
        self._compile()

    def _compile(self) -> None:
        def rx(items):
            pats = [fnmatch.translate(p.upper()) for p in items if p]
            return re.compile("|".join(pats)) if pats else None

        self._calls, self._spotters, self._nodes = rx(self.calls), rx(self.spotters), rx(self.nodes)

    def items(self, kind: str) -> list[str]:
        return getattr(self, kind)

    def add(self, kind: str, entry: str) -> bool:
        e = normalise(entry)
        lst = self.items(kind)
        if e is None or e in lst:
            return False
        lst.append(e)
        lst.sort()
        self._compile()
        return True

    def remove(self, kind: str, entry: str) -> None:
        setattr(self, kind, [x for x in self.items(kind) if x != entry])
        self._compile()

    def reason(self, spot: Spot) -> str | None:
        """Why a spot is blocked ("DX call", "spotter", "node"), or None."""
        if self._calls and spot.dx_call:
            c = spot.dx_call.upper()
            if self._calls.fullmatch(c) or self._calls.fullmatch(base_call(c)):
                return "DX call"
        if self._spotters and spot.spotter:
            sp = _spotter_call(spot.spotter)
            if self._spotters.fullmatch(sp) or self._spotters.fullmatch(spot.spotter.upper()):
                return "spotter"
        if self._nodes and spot.node and self._nodes.fullmatch(spot.node.upper()):
            return "node"
        return None

    def blocks(self, spot: Spot) -> bool:
        return self.reason(spot) is not None

    def to_dict(self) -> dict:
        return {k: list(self.items(k)) for k in KINDS}

    @classmethod
    def from_dict(cls, d: dict | None) -> "BlockList":
        d = d or {}
        return cls(**{k: [e for e in (normalise(x) for x in d.get(k) or []) if e] for k in KINDS})
