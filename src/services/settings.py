"""User settings, stored outside the repo.

Windows: %APPDATA%\\N4LR-DX-Client\\settings.json
Other:   ~/.config/n4lr-dx-client/settings.json
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from engine.accounts import Account


def data_dir() -> Path:
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        d = Path(os.environ["APPDATA"]) / "N4LR-DX-Client"
    else:
        d = Path.home() / ".config" / "n4lr-dx-client"
    d.mkdir(parents=True, exist_ok=True)
    return d


@dataclass
class Settings:
    callsign: str = ""  # cluster login, may include SSID: "N4LR-22"
    cluster_host: str = "dxc.n4zkf.com"
    cluster_port: int = 7373
    cluster_init: list[str] = field(default_factory=lambda: ["set/ve7cc"])
    # bearings / distances: your grid (6 chars is more precise); blank = default account's grid
    my_grid: str = ""
    distance_unit: str = "mi"  # "mi" | "km"
    # optional award tabs (and their spot highlights); most users won't want them
    show_ffma: bool = False
    show_vucc: bool = False
    # last cluster commands typed on Live Spots, newest first
    command_history: list[str] = field(default_factory=list)
    # spot table columns, in display order (keys from ui/live_spots.COLUMNS)
    columns: list[str] = field(default_factory=lambda: [
        "time", "band", "freq", "dx_call", "dxcc", "dx_grid", "deg", "dist", "spotter", "alerts", "comment"])

    def home_grid(self) -> str | None:
        if self.my_grid.strip():
            return self.my_grid.strip().upper()
        acct = self.get_default_account()
        return acct.grids[0] if acct and acct.grids else None

    # award accounts for grid credit (the GUI drop-down), and the one used by default
    accounts: list[dict] = field(default_factory=list)
    default_account: str = ""

    def get_accounts(self) -> list[Account]:
        return [Account.from_dict(a) for a in self.accounts]

    def get_default_account(self) -> Account | None:
        accts = self.get_accounts()
        for a in accts:
            if a.name == self.default_account:
                return a
        return accts[0] if accts else None

    def add_account(self, account: Account, make_default: bool = False) -> None:
        self.accounts = [a for a in self.accounts if a.get("name") != account.name] + [account.to_dict()]
        if make_default or not self.default_account:
            self.default_account = account.name

    def remember_command(self, cmd: str, keep: int = 10) -> None:
        """Newest first, no repeats (case-insensitive), at most `keep`."""
        cmd = cmd.strip()
        if cmd:
            rest = [c for c in self.command_history if c.upper() != cmd.upper()]
            self.command_history = ([cmd] + rest)[:keep]

    @property
    def base_call(self) -> str:
        """Callsign without SSID, for LoTW: "N4LR-22" -> "N4LR"."""
        return self.callsign.split("-")[0].upper()

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":  # noqa: D102
        path = path or data_dir() / "settings.json"
        if not path.exists():
            return cls()
        raw = json.loads(path.read_text(encoding="utf-8"))
        known = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    def save(self, path: Path | None = None) -> None:
        path = path or data_dir() / "settings.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        tmp.replace(path)
