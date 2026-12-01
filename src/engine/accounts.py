"""Award accounts for grid awards (VUCC, FFMA), like LoTW's.

LoTW ties VUCC credit to a VUCC award account such as "N4LR-EM50": the
QSOs made from one place. Here an account is a name, a callsign, and the
4-char grid(s) you operated from. Grid credit only counts QSOs whose
MY_GRIDSQUARE is one of those grids. QSOs with no MY_GRIDSQUARE count for
every account, as in the old app.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Account:
    name: str  # "N4LR-EM50"
    callsign: str  # "N4LR"
    grids: tuple[str, ...] = field(default=())  # ("EM50",)

    def __post_init__(self) -> None:
        object.__setattr__(self, "callsign", self.callsign.strip().upper())
        object.__setattr__(self, "grids", tuple(sorted({g.strip().upper()[:4] for g in self.grids if g.strip()})))

    @classmethod
    def simple(cls, callsign: str, grid: str) -> "Account":
        """N4LR + EM50 -> account "N4LR-EM50"."""
        call = callsign.split("-")[0].strip().upper()
        g = grid.strip().upper()[:4]
        return cls(name=f"{call}-{g}", callsign=call, grids=(g,))

    def includes(self, my_grid: str) -> bool:
        """Does a QSO made from `my_grid` ("" = unknown) count for this account?"""
        return not self.grids or not my_grid or my_grid in self.grids

    def to_dict(self) -> dict:
        return {"name": self.name, "callsign": self.callsign, "grids": list(self.grids)}

    @classmethod
    def from_dict(cls, d: dict) -> "Account":
        return cls(name=d["name"], callsign=d.get("callsign", ""), grids=tuple(d.get("grids", ())))
