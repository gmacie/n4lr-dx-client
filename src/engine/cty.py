"""CTY.DAT (AD1C, country-files.com) callsign -> entity lookup.

CTY.DAT gives prefixes, exact calls, zones and continent, but no DXCC
numbers. We tie each CTY.DAT entry to its ARRL code by name, using
data/cty_to_dxcc.json. Then:

  * WAE-only entries (primary prefix starts with "*": Sicily, Shetland,
    Bear Island, African Italy, European Turkey, Vienna Intl Ctr) keep
    their own zones/continent for display, but report the *parent*
    DXCC code (Italy, Scotland, Svalbard, ...). They are never counted
    as DXCC entities.
  * Any non-WAE entry whose name isn't in the table is listed in
    `CtyDat.unmapped`, so a renamed entity in a new CTY.DAT shows up
    as an error instead of quietly breaking the count.

Keep CTY.DAT current: replace it with the latest from country-files.com
(it's updated several times a year for new DXpeditions and exact calls).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .dxcc import DxccList, default_list

MAPPING = Path(__file__).with_name("data") / "cty_to_dxcc.json"

_OVERRIDE = re.compile(r"\((\d+)\)|\[(\d+)\]|<([^>]*)>|\{([A-Z]{2})\}|~([^~]*)~")

# Suffixes that don't change the entity.
_IGNORE_SUFFIX = {"P", "M", "QRP", "A", "B", "LH", "J", "R", "T"}
# Suffixes that mean "no DXCC entity".
_NO_ENTITY_SUFFIX = {"MM", "AM"}


@dataclass(frozen=True, slots=True)
class CtyEntity:
    name: str  # CTY.DAT name, e.g. "Sicily"
    primary: str  # primary prefix without "*", e.g. "IT9"
    cq: int
    itu: int
    cont: str
    lat: float  # north positive
    lon: float  # east positive (CTY.DAT stores west positive; flipped here)
    utc_offset: float
    wae_only: bool
    dxcc: int | None  # ARRL entity code (parent code for WAE-only)


@dataclass(frozen=True, slots=True)
class Lookup:
    """Result for one callsign. Overrides from CTY.DAT are already applied."""

    call: str
    entity: CtyEntity
    dxcc: int | None
    cq: int
    itu: int
    cont: str
    lat: float
    lon: float


@dataclass(frozen=True, slots=True)
class _Rule:
    entity: CtyEntity
    cq: int | None = None
    itu: int | None = None
    cont: str | None = None
    lat: float | None = None
    lon: float | None = None


class CtyDat:
    def __init__(self, path: str | Path, mapping_path: str | Path = MAPPING, dxcc: DxccList | None = None):
        self.dxcc_list = dxcc or default_list()
        name_to_code: dict[str, int] = json.loads(Path(mapping_path).read_text(encoding="utf-8"))
        self.entities: list[CtyEntity] = []
        self.unmapped: list[str] = []
        self._prefix: dict[str, _Rule] = {}
        self._exact: dict[str, _Rule] = {}
        self._parse(Path(path).read_text(encoding="latin-1"), name_to_code)
        self._max_prefix = max((len(p) for p in self._prefix), default=0)

    # ------------------------------------------------------------ parsing

    def _parse(self, text: str, name_to_code: dict[str, int]) -> None:
        entity: CtyEntity | None = None
        buf = ""
        for line in text.splitlines():
            if not line.strip():
                continue
            if not line[0].isspace():
                f = [x.strip() for x in line.split(":")]
                name, primary = f[0], f[7]
                wae = primary.startswith("*")
                primary = primary.lstrip("*")
                code = name_to_code.get(name)
                if code is None and not wae:
                    self.unmapped.append(name)
                entity = CtyEntity(
                    name=name,
                    primary=primary,
                    cq=int(f[1]),
                    itu=int(f[2]),
                    cont=f[3],
                    lat=float(f[4]),
                    lon=-float(f[5]),
                    utc_offset=float(f[6]),
                    wae_only=wae,
                    dxcc=code,
                )
                self.entities.append(entity)
                buf = ""
                continue
            buf += line.strip()
            if buf.endswith(";"):
                assert entity is not None
                for tok in buf[:-1].split(","):
                    if tok:
                        self._add_alias(entity, tok.strip())
                buf = ""

    def _add_alias(self, entity: CtyEntity, tok: str) -> None:
        exact = tok.startswith("=")
        if exact:
            tok = tok[1:]
        kw: dict = {}
        for m in _OVERRIDE.finditer(tok):
            cq, itu, latlon, cont, _tz = m.groups()
            if cq:
                kw["cq"] = int(cq)
            if itu:
                kw["itu"] = int(itu)
            if cont:
                kw["cont"] = cont
            if latlon:
                la, lo = latlon.split("/")
                kw["lat"], kw["lon"] = float(la), -float(lo)
        key = _OVERRIDE.sub("", tok).upper()
        rule = _Rule(entity, **kw)
        table = self._exact if exact else self._prefix
        # WAE-only entries come after their parent in CTY.DAT and are more
        # specific, so later wins.
        table[key] = rule

    # ------------------------------------------------------------ lookup

    def lookup(self, call: str) -> Lookup | None:
        call = clean_call(call)
        if not call:
            return None

        rule = self._exact.get(call)
        if rule is None:
            base = _effective_prefix_call(call)
            if base is None:
                return None
            rule = self._exact.get(base) or self._longest_prefix(base)
        if rule is None:
            return None

        e = rule.entity
        return Lookup(
            call=call,
            entity=e,
            dxcc=e.dxcc,
            cq=rule.cq if rule.cq is not None else e.cq,
            itu=rule.itu if rule.itu is not None else e.itu,
            cont=rule.cont or e.cont,
            lat=rule.lat if rule.lat is not None else e.lat,
            lon=rule.lon if rule.lon is not None else e.lon,
        )

    def _longest_prefix(self, s: str) -> _Rule | None:
        for n in range(min(len(s), self._max_prefix), 0, -1):
            r = self._prefix.get(s[:n])
            if r is not None:
                return r
        return None

    def prefix_for(self, dxcc: int) -> str | None:
        """The usual prefix for an entity, from CTY.DAT (e.g. 247 -> "1S")."""
        for e in self.entities:
            if e.dxcc == dxcc and not e.wae_only:
                return e.primary
        return None

    # ------------------------------------------------------------ counting

    def dxcc_codes(self) -> set[int]:
        """Distinct current DXCC codes this CTY.DAT covers (WAE excluded)."""
        return {
            e.dxcc for e in self.entities if not e.wae_only and e.dxcc is not None and self.dxcc_list.is_current(e.dxcc)
        }


# ---------------------------------------------------------------- helpers


def clean_call(call: str) -> str:
    """Upper-case, drop cluster SSIDs and RBN '-#' ("W3LPL-2", "K1TTT-#")."""
    call = call.strip().upper()
    if "-" in call:
        call = call.split("-", 1)[0]
    return call


def _effective_prefix_call(call: str) -> str | None:
    """Turn a portable call into the string to prefix-match.

    W1AW/P -> W1AW, W1AW/4 -> W4AW, VP2E/W1AW -> VP2E, W1AW/VP2E -> VP2E,
    W1AW/MM -> None (maritime mobile: no entity).
    """
    parts = [p for p in call.split("/") if p]
    if not parts:
        return None
    if any(p in _NO_ENTITY_SUFFIX for p in parts[1:]):
        return None
    parts = [parts[0]] + [p for p in parts[1:] if p not in _IGNORE_SUFFIX]
    if len(parts) == 1:
        return parts[0]

    a, b = parts[0], parts[1]
    if b.isdigit() and len(b) == 1:
        # Call-area change: swap the first digit in the call.
        return re.sub(r"\d", b, a, count=1) if re.search(r"\d", a) else a + b
    # Prefix/call or call/prefix: the shorter part is the location.
    return a if len(a) <= len(b) else b
