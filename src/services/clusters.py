"""Cluster server list for the Settings drop-down: CC Cluster, DXSpider and
AR-Cluster nodes, each with its software.

Source: https://dxcluster.info/telnet/DXCLUSTER.htm, a list that is checked
automatically and shows, per node, the software and whether the last
connection attempt failed. We keep the nodes that:
  * run CC Cluster, DXSpider or AR-Cluster (the software is kept with each
    node: Settings can pick by type, and the app knows what the node is), and
  * have no error in the status column.
Lists saved before 0.9.28 have no software: they were all CC Cluster.
A node shown without a port uses telnet port 23 (the page's own checker
does the same).

The list ships with the app (data/clusters_all.json). Once a week the app
downloads the current copy of that same file from the project's GitHub
repo into the app data folder. (dxcluster.info now answers automated
downloads with a "One moment, please..." browser check, so the app no longer
reads it directly.) The repo copy is refreshed with tools/update_clusters.py
from the page saved in a browser. A download is only accepted if it holds a
sensible number of servers; otherwise the last good list stays.
"""

from __future__ import annotations

import html as htmllib
import json
import logging
import re
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)

PAGE_URL = "https://dxcluster.info/telnet/DXCLUSTER.htm"  # where the list comes from
# clusters_all.json has every type (0.9.28 on). clusters.json stays CC Cluster only, for the
# copies of 0.9.27 and earlier that download it: they'd list other nodes with no type shown.
FILE = "clusters_all.json"
CC_ONLY_FILE = "clusters.json"
URL = f"https://raw.githubusercontent.com/gmacie/n4lr-dx-client/main/src/services/data/{FILE}"
BUNDLED = Path(__file__).with_name("data") / FILE
DEFAULT_NODE = "N4ZKF-1"
REFRESH_DAYS = 7
MIN_SERVERS = 10  # a download that yields fewer is treated as broken

_ERROR_WORDS = ("unknown remote host", "problem connecting", "refused", "timed out", "timed-out",
                "error", "failed", "unreachable")


@dataclass(frozen=True)
class ClusterServer:
    node: str
    host: str
    port: int
    software: str = "cc"  # "cc", "dxspider" or "arcluster" (see SOFTWARE)

    @property
    def label(self) -> str:
        return f"{self.node}   {self.host}:{self.port}   ({SOFTWARE.get(self.software, self.software)})"


# the node software we know, and how the list and the nodes' welcome text spell it
SOFTWARE = {"cc": "CC Cluster", "dxspider": "DXSpider", "arcluster": "AR-Cluster", "gocluster": "GoCluster"}
_SOFTWARE_RE = (
    ("cc", re.compile(r"\bcc[\s-]?cluster\b|\bcc-?user\b", re.IGNORECASE)),
    ("dxspider", re.compile(r"\bdx[\s-]?spider\b", re.IGNORECASE)),
    ("arcluster", re.compile(r"\bar[\s-]?cluster\b", re.IGNORECASE)),
    ("gocluster", re.compile(r"\bgo[\s-]?cluster\b", re.IGNORECASE)),  # "<CLUSTER> GoCluster DX Cluster"
)


def detect_software(text: str) -> str:
    """"cc", "dxspider", "arcluster", "gocluster", or "" if the text names none of them
    (a list row, or a node's welcome text: "running AR-Cluster 6.6.269")."""
    text = text or ""
    # "Running CC Cluster software" says what this node runs; a node can name another first
    # ("consider changing your connection to EA2CW-2 DXSpider ... Running CC Cluster software")
    for m in _RUNNING.finditer(text):
        said = detect_software(m.group(1)) if m.group(1) != text else ""
        if said:
            return said
    hits = [(m.start(), key) for key, rx in _SOFTWARE_RE if (m := rx.search(text))]
    return min(hits)[1] if hits else ""


_RUNNING = re.compile(r"running\s+(?:the\s+)?([A-Za-z][\w-]*(?:[\s-]+cluster)?)", re.IGNORECASE)


# ---------------------------------------------------------------- parsing

_ROW_SPLIT = re.compile(r"<(?:li|tr|br|p|div)\b[^>]*>", re.IGNORECASE)
_TAG = re.compile(r"<[^>]+>")
_TELNET = re.compile(r"""telnet://([A-Za-z0-9.\-]+)(?::(\d+))?""", re.IGNORECASE)
_CALL = re.compile(r"^[A-Z0-9]{1,3}[0-9][A-Z0-9]*[A-Z](?:-\d{1,2})?$|^[A-Z0-9]+(?:-\d{1,2})?$")
_HOSTPORT = re.compile(r"^([A-Za-z0-9.\-]+\.[A-Za-z0-9\-]+)(?::(\d+))?$")


def parse_nodes_json(text: str) -> tuple[list[ClusterServer], str]:
    """The node list as JSON (DXCLUSTER_NODES.json, from the same site):
    {"generated": "...", "nodes": [{"Node", "Address", "Port", "Active",
    "Software"}]}. Keeps the active CC Cluster, DXSpider and AR-Cluster
    nodes (and GoCluster). Returns (servers, the date it was generated)."""
    d = json.loads(text)
    out: dict[str, ClusterServer] = {}
    for n in d.get("nodes") or []:
        if str(n.get("Active", "")).strip().lower() not in ("yes", "true", "1"):
            continue
        software = detect_software(str(n.get("Software") or ""))
        node, host = str(n.get("Node") or "").strip().upper(), str(n.get("Address") or "").strip().lower()
        try:
            port = int(n.get("Port") or 23)
        except (TypeError, ValueError):
            continue
        if software and node and host and _CALL.match(node):
            out[node] = ClusterServer(node=node, host=host, port=port, software=software)
    return sorted(out.values(), key=lambda s: s.node), str(d.get("generated") or "")[:10]


def _chunks(page: str) -> list[str]:
    """One chunk per listed node. Works whether the page uses list items,
    table rows, <br> lines or plain preformatted lines."""
    parts = _ROW_SPLIT.split(page)
    if len(parts) < 5:
        parts = page.splitlines()
    return parts


def parse_page(page: str) -> list[ClusterServer]:
    out: dict[str, ClusterServer] = {}
    for chunk in _chunks(page):
        text = htmllib.unescape(_TAG.sub(" ", chunk))
        words = text.split()
        software = detect_software(text)
        if len(words) < 3 or not software:
            continue
        low = text.lower()
        if any(w in low for w in _ERROR_WORDS):
            continue  # last check failed: leave it out
        node = words[0].upper()
        if not _CALL.match(node):
            continue
        m = _TELNET.search(chunk)
        if m:
            host, port = m.group(1), m.group(2)
        else:
            hp = next((_HOSTPORT.match(w) for w in words[1:4] if _HOSTPORT.match(w)), None)
            if not hp:
                continue
            host, port = hp.group(1), hp.group(2)
        out[node] = ClusterServer(node=node, host=host.lower(), port=int(port) if port else 23, software=software)
    return sorted(out.values(), key=lambda s: s.node)


# ---------------------------------------------------------------- the list

_servers: tuple[ClusterServer, ...] = ()
_fetched: str = ""


def _read(path: Path) -> tuple[tuple[ClusterServer, ...], str]:
    d = json.loads(path.read_text(encoding="utf-8"))
    return tuple(ClusterServer(r["node"], r["host"], int(r["port"]), r.get("software") or "cc")
                 for r in d["clusters"]), d.get("fetched", "")


def load(cache: Path | None = None) -> str:
    """Use the cached weekly list if there is a good one, else the bundled copy."""
    global _servers, _fetched
    for path in ([cache] if cache else []) + [BUNDLED]:
        try:
            if path and path.exists():
                s, f = _read(path)
                if len(s) >= MIN_SERVERS:
                    _servers, _fetched = s, f
                    return f"{len(s)} cluster servers{_by_type(s)} (list from {f})"
        except (OSError, ValueError, KeyError) as e:
            log.warning("cluster list %s unreadable: %s", path, e)
    return "no cluster list"


def _by_type(found) -> str:
    n = {k: sum(1 for x in found if x.software == k) for k in SOFTWARE}
    if n["cc"] == len(found):
        return ", all CC Cluster"
    return ": " + ", ".join(f"{c} {SOFTWARE[k]}" for k, c in n.items() if c)


def servers(software: str | None = None) -> tuple[ClusterServer, ...]:
    """Every listed server, or only those running one software ("cc", ...)."""
    if not _servers:
        load()
    if software:
        return tuple(x for x in _servers if x.software == software)
    return _servers


def fetched() -> str:
    return _fetched


def refresh_if_old(cache: Path, opener: Callable = urllib.request.urlopen, force: bool = False) -> str:
    """Download a new list if the cache is a week old (or missing). Never
    raises; on any problem the current list stays."""
    fresh = cache.exists() and (time.time() - cache.stat().st_mtime) < REFRESH_DAYS * 86400
    if fresh and not force:
        return load(cache)
    try:
        req = urllib.request.Request(URL, headers={"User-Agent": "N4LR-DX-Client"})
        with opener(req, timeout=30) as resp:
            text = resp.read().decode("utf-8", errors="replace")
        try:
            d = json.loads(text)
            found = [ClusterServer(r["node"], r["host"].lower(), int(r["port"]), r.get("software") or "cc")
                     for r in d["clusters"]]
            listed = d.get("fetched") or date.today().isoformat()
        except (ValueError, KeyError, TypeError, AttributeError):
            found, listed = [], ""
        if len(found) < MIN_SERVERS:
            log.warning("cluster list download gave only %d servers; keeping the old list. "
                        "The reply was %d characters and began: %r", len(found), len(text), _page_start(text))
            return load(cache) + " (update skipped: download looked wrong)"
        write_list(cache, found, listed)
        return load(cache)
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        log.warning("cluster list download failed: %s", e)
        return load(cache)


def write_list(path: Path, found: list[ClusterServer], listed: str) -> None:
    """Save a list in the clusters.json format (the app's cache, or the copy
    in the repo)."""
    data = {"source": PAGE_URL, "fetched": listed, "clusters": [asdict(s) for s in found]}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)


def _page_start(page: str, n: int = 160) -> str:
    """The page's title and first words, to see what the site sent when the
    list couldn't be read (an error or "checking your browser" page, say)."""
    title = re.search(r"<title[^>]*>(.*?)</title>", page, re.IGNORECASE | re.DOTALL)
    body = " ".join(htmllib.unescape(_TAG.sub(" ", page)).split())
    start = (f"[title: {title.group(1).strip()}] " if title else "") + body
    return start[:n]


def find(host: str, port: int) -> ClusterServer | None:
    h = host.strip().lower()
    return next((s for s in servers() if s.host == h and s.port == port), None)


def by_node(node: str) -> ClusterServer | None:
    return next((s for s in servers() if s.node == node), None)
