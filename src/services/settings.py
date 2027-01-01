"""User settings, and where all the app's data lives.

Portable: everything is in a "userdata" folder beside the app, so each copy
of the app has its own settings, alerts and LoTW data:

  built app:    <folder with the .exe>\\userdata
  from source:  <project folder>\\userdata   (git ignores it)

Until 0.9.23 it was the "data" folder, which Flutter also uses for its own
files (app.so, icudtl.dat, flutter_assets). On the first start of 0.9.24 the
user's files are moved out of it (move_old_files); Flutter's stay.

If that folder can't be written to (e.g. the app is under Program Files)
the old per-user folder is used instead: %APPDATA%\\N4LR-DX-Client
(~/.config/n4lr-dx-client elsewhere). N4LR_DATA_DIR overrides both.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from engine.accounts import Account

log = logging.getLogger(__name__)
_DATA_DIR: Path | None = None
USER_DIR, OLD_DIR = "userdata", "data"  # the user's folder; where it was until 0.9.23
MOVED: list[str] = []  # what move_old_files moved on this start (logged once logging is set up)
MOVE_FAILED = ""  # why the move from data\\ couldn't finish, if it couldn't (the app says so)

# the user's files and the app's downloads and logs: moved from data\ to userdata\
_MOVE_FILES = ("alerts.json", "watch.json", "blocks.json", "logbook.json", "triggers.json",
               "dxcc_credits.adi", "cty.dat", "lotw-user-activity.csv", "clusters.json")
_MOVE_GLOBS = ("app.log*", "cluster.log*", "spots.log*")
_MOVE_DIRS = ("history",)


def legacy_dir() -> Path:
    """Where 0.8.6 and earlier kept everything; now only the fallback when the
    folder beside the app can't be written to."""
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "N4LR-DX-Client"
    return Path.home() / ".config" / "n4lr-dx-client"


def _exe_path() -> Path | None:
    """The running program. In a built app Python runs inside the app's own
    program (lrspots.exe; lrspots on Linux); from source it is python."""
    if sys.platform.startswith("linux"):
        try:
            return Path(os.readlink("/proc/self/exe"))  # sys.executable isn't the app there
        except OSError:
            pass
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
        return exe.parent / USER_DIR  # built app
    return Path(__file__).resolve().parents[2] / USER_DIR  # from source: <project>/userdata


def _move_one(src: Path, dst: Path) -> None:
    """Move a file or folder. If Windows won't let it go (something has it
    open: Explorer, an editor, OneDrive), copy it instead and leave the old
    one. A folder merges into one already there (a move cut short)."""
    import shutil  # noqa: PLC0415

    if src.is_dir():
        if not dst.exists():
            try:
                src.rename(dst)
                return
            except OSError:
                pass
        shutil.copytree(src, dst, dirs_exist_ok=True,
                        ignore=lambda d, names: [n for n in names if (dst / Path(d).relative_to(src) / n).is_file()])
        shutil.rmtree(src, ignore_errors=True)
        return
    try:
        src.rename(dst)
    except OSError:
        shutil.copy2(src, dst)
        try:
            src.unlink()
        except OSError:
            pass


def move_old_files(new: Path) -> list[str]:
    """Move the user's files from the old data folder beside `new` (data\\ ->
    userdata\\), once: only when `new` has no settings yet and the old folder
    has. Flutter's own files in data\\ aren't touched. Anything locked is
    copied instead. settings.json goes last, and only when everything else
    made it, so a move cut short is finished on the next start; raises
    OSError naming what couldn't be moved or copied."""
    old = new.parent / OLD_DIR
    if (new / "settings.json").exists() or not (old / "settings.json").is_file():
        return []
    new.mkdir(parents=True, exist_ok=True)
    names = [n for n in _MOVE_FILES if (old / n).is_file()]
    names += sorted({p.name for g in _MOVE_GLOBS for p in old.glob(g) if p.is_file()})
    names += [d for d in _MOVE_DIRS if (old / d).is_dir()]
    moved, failed = [], []
    for n in names:
        if (new / n).is_file():
            continue  # already there (a move cut short): keep the new one
        try:
            _move_one(old / n, new / n)
            moved.append(n)
        except OSError as e:
            failed.append(f"{n}: {e}")
    if failed:
        raise OSError("; ".join(failed))
    _move_one(old / "settings.json", new / "settings.json")
    moved.append("settings.json")
    return moved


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
    global _DATA_DIR, MOVE_FAILED
    if _DATA_DIR is None:
        override = os.environ.get("N4LR_DATA_DIR")
        d = Path(override) if override else portable_dir()
        if not override:
            try:
                MOVED[:] = move_old_files(d)
            except OSError as e:  # never stop the app: it tries again next start
                MOVE_FAILED = str(e)
                MOVED[:] = [f"(couldn't finish: {e})"]
        if not _writable(d):
            log.warning("can't write to %s; using %s instead", d, legacy_dir())
            d = legacy_dir()
            d.mkdir(parents=True, exist_ok=True)
        _DATA_DIR = d
    return _DATA_DIR


# commands sent after logging in, for nodes that aren't CC Cluster (Settings.cluster_startup).
# GoCluster speaks CC Cluster's spot format (CC11) after SET/VE7CC, which LRspots reads.
STARTUP = {
    "arcluster": ["set announce output off", "set beacon output off"],
    "gocluster": ["SET/VE7CC"],
}


@dataclass
class Settings:
    callsign: str = ""  # cluster login, may include SSID: "N4LR-22"
    cluster_host: str = "dxc.n4zkf.com"
    # the server's software: "cc", "dxspider", "arcluster" (services.clusters.SOFTWARE),
    # from the server list or the node's welcome text; "" = not known yet
    cluster_software: str = "cc"
    cluster_list_type: str = ""  # Settings' server-type pick for the drop-down ("" = all types)
    cluster_port: int = 7373
    cluster_init: list[str] = field(default_factory=lambda: ["set/ve7cc"])
    # commands sent after logging in to a node that isn't CC Cluster, per software
    # (Settings > Cluster node shows the box for the node you're on)
    cluster_startup: dict = field(default_factory=lambda: {k: list(v) for k, v in STARTUP.items()})
    # your details for the node's user database, sent at login (all optional; the grid is my_grid)
    station_name: str = ""
    station_qth: str = ""
    # bearings / distances: your grid (6 chars is more precise); blank = default account's grid
    my_grid: str = ""
    distance_unit: str = "mi"  # "mi" | "km"
    column_widths: dict | None = None  # Live Spots: {column key: width} you dragged; others use the default
    theme: str = "dark"  # "dark" | "light"
    band_colors: dict = field(default_factory=dict)
    # Live Spots band filter: the bands unticked (so a band added later starts ticked)
    hidden_bands: list[str] = field(default_factory=list)
    lotw_all_qsos: bool = False  # LoTW sync: also download all QSOs (slow)
    spot_minutes: int = 20  # Live Spots: how long spots are kept (in memory)
    # the node's band filter as it last reported it (DXBM rejects); None = not known yet
    node_rejected: list[str] | None = None  # band -> colour name (app.band_colors)
    # optional award tabs (and their spot highlights); most users won't want them
    show_ffma: bool = False
    show_vucc: bool = False
    show_dxcc: bool = True  # the DXCC tab (Mixed, Digital, SSB, CW)
    show_states: bool = True  # the States tab (WAS) and its spot colour; Alarms keep their State field
    show_marathon: bool = False  # the CQ DX Marathon tab and its spot colour (every country is new on Jan 1)
    marathon_challenge: bool = False  # and its Challenge (80-10 m by band), switched on that tab
    was_place: str = ""  # WAS counts QSOs made from here ("N4LR/MS", like a LoTW WAS account); "" = all
    adif_file: str | None = None  # last ADIF imported (Settings > Data > Import ADIF)
    # phone notifications: WhatsApp (CallMeBot) / ntfy, see services/notify.NotifySettings
    notify: dict = field(default_factory=dict)
    whats_new_seen: str = ""  # the last version whose What's new you were shown
    # blocked DX calls / spotters / nodes: {"calls": [...], "spotters": [...], "nodes": [...]}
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
        s = cls(**known)
        if not isinstance(s.cluster_startup, dict):
            s.cluster_startup = {}
        for k, v in STARTUP.items():  # a node type added since: its defaults (a box you emptied stays empty)
            s.cluster_startup.setdefault(k, list(v))
        return s

    def save(self, path: Path | None = None) -> None:
        path = path or data_dir() / "settings.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        tmp.replace(path)
