"""The ARRL DXCC list: the one place that says what a DXCC entity is.

Entity codes here are the ARRL numbers, which are also what LoTW and ADIF
use (Japan 339, USA 291, ...). Counting DXCC means counting distinct
*current* codes, never counting CTY.DAT entries: CTY.DAT also carries
WAE-only entries (Sicily, Shetland, ...) that are not DXCC entities.

Data: engine/data/dxcc_entities.json, built by tools/build_dxcc.py from
the ARRL DXCC List (340 current, 62 deleted).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).with_name("data") / "dxcc_entities.json"


@dataclass(frozen=True, slots=True)
class Entity:
    code: int
    name: str
    prefix: str
    cont: tuple[str, ...]
    deleted: bool


class DxccList:
    def __init__(self, path: str | Path = DATA):
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        self._by_code = {
            e["code"]: Entity(e["code"], e["name"], e["prefix"], tuple(e["cont"]), e["deleted"]) for e in raw
        }

    def get(self, code: int | None) -> Entity | None:
        return self._by_code.get(code) if code is not None else None

    def name(self, code: int | None) -> str | None:
        e = self.get(code)
        return e.name if e else None

    def is_current(self, code: int | None) -> bool:
        e = self.get(code)
        return e is not None and not e.deleted

    def current(self) -> list[Entity]:
        return [e for e in self._by_code.values() if not e.deleted]

    def deleted(self) -> list[Entity]:
        return [e for e in self._by_code.values() if e.deleted]

    def __len__(self) -> int:
        return len(self._by_code)

    def __iter__(self):
        return iter(self._by_code.values())


@lru_cache(maxsize=1)
def default_list() -> DxccList:
    return DxccList()
