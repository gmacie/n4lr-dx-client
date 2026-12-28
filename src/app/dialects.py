"""What each kind of cluster server understands: its "dialect".

LRspots's screens ask the dialect of the node you're connected to for the
commands to send, and give it the node's replies to read, instead of
sending CC Cluster commands of their own. A new kind of server is one more
Dialect here; the others don't change.

  CC Cluster   band/mode (DXBM) and band-time filters, quick buttons,
               set/ve7cc at login. Also used while the software isn't known.
  DXSpider,    no filter pages yet: a note with their commands (node_types)
  AR-Cluster,  and the user's own startup commands (Settings.cluster_startup).
  GoCluster

No Flet here, so it's tested like the rest of src/app.
"""

from __future__ import annotations

from dataclasses import dataclass

from app import bandtime, dxbm
from app.node_types import NodeType, TYPES, with_call


@dataclass(frozen=True)
class Reply:
    """Something a node line told us (Dialect.read):
    kind "rejected": slots = the band slots the node leaves out (DXBM)
    kind "refused":  slot = one the node didn't accept ("Invalid Filter = 2-FM")
    kind "time":     band, start, stop = one band's time filter"""
    kind: str
    slots: frozenset[str] = frozenset()
    slot: str = ""
    band: str = ""
    start: str = ""
    stop: str = ""


@dataclass(frozen=True)
class Station:
    """Your details, for the node's user database (all optional): Settings >
    This app. latlon like "34 52 N 92 10 W" (degrees, minutes)."""
    name: str = ""
    qth: str = ""
    grid: str = ""
    latlon: str = ""


def latlon_text(lat: float, lon: float) -> str:
    """34.87, -92.17 -> "34 52 N 92 10 W": the form cluster nodes take."""
    def part(v: float, pos: str, neg: str) -> str:
        m = round(abs(v) * 60)
        return f"{m // 60} {m % 60} {pos if v >= 0 else neg}"
    return f"{part(lat, 'N', 'S')} {part(lon, 'E', 'W')}"


@dataclass(frozen=True)
class QuickButton:
    label: str
    command: str
    tooltip: str


class Dialect:
    """A server with no LRspots pages of its own: none of CC Cluster's
    commands are sent, and Settings shows a note with its own commands."""
    key = ""
    name = ""
    band_filter = False  # Settings > Cluster node: Bands (Ask / Tell)
    time_filter = False  # and Time filter
    user_startup = True  # the "Your startup commands" box
    # the commands that set your station details: name, qth, grid, latlon (None = not on this node)
    station_set: tuple[str | None, str | None, str | None, str | None] = (None, None, None, None)
    station_show: str | None = None  # the command that shows them back

    def __init__(self, note: NodeType | None = None):
        self.note = note  # links and example commands (node_types), shown instead of CC pages
        if note is not None:
            self.key, self.name = note.key, note.name

    def startup(self, cc_init: list[str], user: dict, call: str) -> list[str]:
        """Sent once logged in: the user's commands for this kind of node,
        with {call} filled in."""
        return [with_call(c.strip(), call) for c in user.get(self.key, []) if c.strip()]

    def station(self, st: Station) -> list[str]:
        """Sent at login after the startup commands: the details you filled in,
        each with this node's own command."""
        out = []
        for cmd, value in zip(self.station_set, (st.name, st.qth, st.grid, st.latlon)):
            value = " ".join((value or "").split())  # one line, no doubled spaces
            if cmd and value:
                out.append(f"{cmd} {value.upper() if cmd.upper().endswith(('QRA', 'GRID')) else value}")
        return out

    def ask_bands(self) -> str | None:
        return None

    def tell_bands(self, rejected: set[str]) -> list[str]:
        return []

    def ask_times(self) -> str | None:
        return None

    def tell_times(self, times: dict[str, tuple[str, str]]) -> list[str]:
        return []

    def read(self, line: str) -> Reply | None:
        """A reply LRspots acts on, or None (most lines: spots, chat...)."""
        return None

    def quick_buttons(self) -> tuple[QuickButton, ...]:
        """Cluster Log's buttons (on other nodes, just Show my station)."""
        if not self.station_show:
            return ()
        return (QuickButton("Show my station", self.station_show,
                            f"Sends {self.station_show}: the name, QTH, grid and location the node has\n"
                            "for you (LRspots sends yours at login: Settings > This app)."),)


class CCCluster(Dialect):
    key = "cc"
    name = "CC Cluster"
    band_filter = True
    time_filter = True
    user_startup = False  # CC's own set/ve7cc (Settings.cluster_init)
    station_set = ("SET/NAME", "SET/QTH", "SET/QRA", "SET/LOCATION")

    def startup(self, cc_init: list[str], user: dict, call: str) -> list[str]:
        return list(cc_init)

    def ask_bands(self) -> str:
        return "SH/FILTER DXBM"

    def tell_bands(self, rejected: set[str]) -> list[str]:
        return dxbm.tell_commands(rejected)

    def ask_times(self) -> str:
        return "SH/FILTER BANDTIME"

    def tell_times(self, times: dict[str, tuple[str, str]]) -> list[str]:
        return bandtime.tell_commands(times)

    def read(self, line: str) -> Reply | None:
        bt = bandtime.parse_line(line)
        if bt is not None:
            return Reply("time", band=bt[0], start=bt[1], stop=bt[2])
        bad = dxbm.parse_invalid_line(line)
        if bad is not None:
            return Reply("refused", slot=bad)
        rejected = dxbm.parse_reject_line(line)
        if rejected is not None:
            return Reply("rejected", slots=frozenset(rejected))
        return None

    def quick_buttons(self) -> tuple[QuickButton, ...]:
        return (
            QuickButton("Show my settings", "SH/SETTINGS",
                        "Sends SH/SETTINGS: shows your stored profile (name, QTH, grid square, home node)\n"
                        "and your display options (skimmer spots, states/zones, line width,\n"
                        "frequency resolution). The node's answer appears below."),
            QuickButton("Show my filters", "SH/FILTER",
                        "Sends SH/FILTER: lists all your active band, mode, country and state spot\n"
                        "filters (kept by the node, separately from your settings).\n"
                        "The node's answer appears below."),
        )


class DXSpider(Dialect):
    station_set = ("set/name", "set/qth", "set/qra", "set/location")  # wiki.dxcluster.org
    station_show = "show/station"


class ARCluster(Dialect):
    station_set = ("SET STATION NAME", "SET STATION QTH", "SET STATION GRID", "SET STATION LATLON")  # V6
    station_show = "SHOW STATION"


class GoCluster(Dialect):
    station_set = (None, None, "SET GRID", None)  # GoCluster keeps only your grid


CC = CCCluster()
_KINDS = {"dxspider": DXSpider, "arcluster": ARCluster, "gocluster": GoCluster}
_OTHERS = {key: _KINDS.get(key, Dialect)(t) for key, t in TYPES.items()}


def dialect_for(software: str) -> Dialect:
    """The dialect for a node's software ("cc", "dxspider", "arcluster",
    "gocluster"). Not known yet ("") or not one we know: CC Cluster, as
    LRspots has always done (one "unknown command" line is harmless)."""
    return _OTHERS.get(software or "", CC)
