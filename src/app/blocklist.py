"""Blocked DX calls, spotters, cluster nodes and comment words.

A blocked spot is dropped before anything else sees it: it never shows,
never highlights, never alerts or speaks, whatever the Watch list or the
Alerts say. Entries may use the wildcards * and ?.

  DX calls:  matched on the main call, so D2UY also blocks D2UY/P and EA8/D2UY
  spotters:  matched on the spotter's call without -SSID; "VU2OY" blocks him and
             his skimmer, "VU2OY-#" only his skimmer (RBN) spots
  nodes:     the cluster node the spot came through (CC Cluster spots carry it)
  words:     words or phrases in the spot's comment, as whole words and
             ignoring case; * stands for any letters ("idiot*" also
             blocks "idiots"), ? for one letter
"""

from __future__ import annotations

import fnmatch
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from engine import Spot
from engine.triggers import base_call

KINDS = ("calls", "spotters", "nodes", "words")
LABELS = {"calls": "DX calls", "spotters": "Spotters", "nodes": "Nodes", "words": "Comment words"}
_OK = re.compile(r"[A-Z0-9/*?#-]+")


def normalise(entry: str, kind: str = "calls") -> str | None:
    """'  d2uy ' -> 'D2UY'; None if it isn't a call / pattern. For comment
    words: lower case, spaces tidied, at least one letter or digit."""
    if kind == "words":
        e = " ".join((entry or "").lower().split())
        return e if re.search(r"[^\W_]", e) else None
    e = (entry or "").strip().upper()
    return e if e and _OK.fullmatch(e) else None


def _word_rx(words: list[str]):
    """Whole words or phrases, any case: '*' = any letters, '?' = one letter."""
    pats = []
    for w in words:
        parts = []
        for ch in w:
            if ch == "*":
                parts.append(r"\w*")
            elif ch == "?":
                parts.append(r"\w")
            elif ch == " ":
                parts.append(r"\s+")
            else:
                parts.append(re.escape(ch))
        pats.append(r"(?<!\w)" + "".join(parts) + r"(?!\w)")
    return re.compile("|".join(pats), re.IGNORECASE) if pats else None


def _spotter_call(s: str | None) -> str:
    s = (s or "").upper()
    if s.endswith("-#"):
        s = s[:-2]
    return s.split("-")[0] if "-" in s else s


BEACONS_FILE = Path(__file__).resolve().parent.parent / "services" / "data" / "ncdxf_beacons.json"
BEACON_SLACK_KHZ = 1.5  # skimmers read the beacon frequency a little off


def load_beacons(path: Path = BEACONS_FILE) -> tuple[frozenset[str], tuple[float, ...]]:
    """The NCDXF/IARU beacons (calls, frequencies in kHz) from ncdxf_beacons.json."""
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return (frozenset(c.strip().upper() for c in d.get("calls", []) if c.strip()),
                tuple(float(f) for f in d.get("freqs_khz", [])))
    except (OSError, ValueError, TypeError):
        return frozenset(), ()


BEACON_CALLS, BEACON_FREQS = load_beacons()


def is_ncdxf_beacon(spot: Spot) -> bool:
    """One of the 18 NCDXF beacons on (or near) one of its five frequencies.
    The same call elsewhere (KH6RS working a pileup) isn't a beacon."""
    call = base_call((spot.dx_call or "").upper())
    if call not in BEACON_CALLS or not spot.freq_khz:
        return False
    return any(abs(spot.freq_khz - f) <= BEACON_SLACK_KHZ for f in BEACON_FREQS)


@dataclass
class BlockList:
    calls: list[str] = field(default_factory=list)
    spotters: list[str] = field(default_factory=list)
    nodes: list[str] = field(default_factory=list)
    words: list[str] = field(default_factory=list)
    beacons: bool = False  # hide the NCDXF/IARU beacons (ncdxf_beacons.json)

    def __post_init__(self):
        self._compile()

    def _compile(self) -> None:
        def rx(items):
            pats = [fnmatch.translate(p.upper()) for p in items if p]
            return re.compile("|".join(pats)) if pats else None

        self._calls, self._spotters, self._nodes = rx(self.calls), rx(self.spotters), rx(self.nodes)
        self._words = _word_rx(self.words)

    def items(self, kind: str) -> list[str]:
        return getattr(self, kind)

    def add(self, kind: str, entry: str) -> bool:
        e = normalise(entry, kind)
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
        """Why a spot is blocked ("NCDXF beacon", "DX call", "spotter", "node",
        "comment"), or None."""
        if self.beacons and is_ncdxf_beacon(spot):
            return "NCDXF beacon"
        if self._calls and spot.dx_call:
            c = spot.dx_call.upper()
            if self._calls.fullmatch(c) or self._calls.fullmatch(base_call(c)):
                return "DX call"
        if self._spotters and spot.spotter:
            sp = _spotter_call(spot.spotter)
            # the spot's spotter has its RBN "-#" taken off (the spot is marked rbn
            # instead), so "VU2OY-#" in the list is checked against "VU2OY" + "-#":
            # it blocks his skimmer only; "VU2OY" blocks both
            tries = {sp, spot.spotter.upper()}
            if spot.source == "rbn":
                tries |= {sp + "-#", spot.spotter.upper() + "-#"}
            if any(self._spotters.fullmatch(t) for t in tries):
                return "spotter"
        if self._nodes and spot.node and self._nodes.fullmatch(spot.node.upper()):
            return "node"
        if self._words and spot.comment and self._words.search(spot.comment):
            return "comment"
        return None

    def blocks(self, spot: Spot) -> bool:
        return self.reason(spot) is not None

    def to_dict(self) -> dict:
        return {**{k: list(self.items(k)) for k in KINDS}, "beacons": self.beacons}

    @classmethod
    def from_dict(cls, d: dict | None) -> "BlockList":
        d = d or {}
        return cls(**{k: [e for e in (normalise(x, k) for x in d.get(k) or []) if e] for k in KINDS},
                   beacons=bool(d.get("beacons")))
