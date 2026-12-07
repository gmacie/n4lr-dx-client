"""User settings, and where all the app's data lives.

Portable: everything is in a "data" folder beside the app, so each copy
of the app has its own settings, alerts and LoTW data:

  built app:    <folder with the .exe>\\data
  from source:  <project folder>\\data   (git ignores it)

If that folder can't be written to (e.g. the app is under Program Files)
the old per-user folder is used instead: %APPDATA%\\N4LR-DX-Client
(~/.config/n4lr-dx-client elsewhere). N4LR_DATA_DIR overrides both.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from engine.accounts import Account

log = logging.getLogger(__name__)
_DATA_DIR: Path | None = None
LEGACY_FILES = ("settings.json", "triggers.json", "logbook.json", "dxcc_credits.adi", "cty.dat",
                "lotw-user-activity.csv", "clusters.json")


def legacy_dir() -> Path:
    """Where 0.8.6 and earlier kept everything."""
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "N4LR-DX-Client"
    return Path.home() / ".config" / "n4lr-dx-client"


def _exe_path() -> Path | None:
    """The running program. In a built app Python runs inside the app's own
    .exe, so this is n4lr_dx_client.exe; from source it is python.exe."""
    if sys.platform == "win32":
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(32768)
            if ctypes.windll.kernel32.GetModuleFileNameW(None, buf, len(buf)):
                return Path(buf.value)
        except Exception:
            pass
    return Path(sys.executable) if sys.executable else None


def portable_dir() -> Path:
    exe = _exe_path()
    if exe is not None and not exe.name.lower().startswith("python"):
        return exe.parent / "data"  # built app
    return Path(__file__).resolve().parents[2] / "data"  # from source: <project>/data


def _writable(d: Path) -> bool:
    try:
        d.mkdir(parents=True, exist_ok=True)
        probe = d / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def data_dir() -> Path:
    global _DATA_DIR
    if _DATA_DIR is None:
        override = os.environ.get("N4LR_DATA_DIR")
        d = Path(override) if override else portable_dir()
        if not _writable(d):
            log.warning("can't write to %s; using %s instead", d, legacy_dir())
            d = legacy_dir()
            d.mkdir(parents=True, exist_ok=True)
        _DATA_DIR = d
    return _DATA_DIR


def legacy_to_import() -> Path | None:
    """The old AppData folder, if this data folder is brand new and the old one
    has settings in it (so the user can be asked whether to bring them over)."""
    d, old = data_dir(), legacy_dir()
    if d.resolve() == old.resolve() or (d / "settings.json").exists():
        return None
    return old if (old / "settings.json").exists() else None


def import_legacy(src: Path) -> list[str]:
    """Copy the app's files from the old folder into the data folder."""
    copied = []
    for name in LEGACY_FILES:
        if (src / name).exists():
            shutil.copy2(src / name, data_dir() / name)
            copied.append(name)
    return copied


@dataclass
class Settings:
    callsign: str = ""  # cluster login, may include SSID: "N4LR-22"
    cluster_host: str = "dxc.n4zkf.com"
    cluster_port: int = 7373
    cluster_init: list[str] = field(default_factory=lambda: ["set/ve7cc"])
    # bearings / distances: your grid (6 chars is more precise); blank = default account's grid
    my_grid: str = ""
    distance_unit: str = "mi"  # "mi" | "km"
    theme: str = "dark"  # "dark" | "light"
    # optional award tabs (and their spot highlights); most users won't want them
    show_ffma: bool = False
    show_vucc: bool = False
    # blocked DX calls / spotters / nodes: {"calls": [...], "spotters": [...], "nodes": [...]}
    blocklist: dict = field(default_factory=dict)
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
