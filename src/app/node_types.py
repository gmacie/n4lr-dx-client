"""What LRspots knows about each kind of cluster node software.

LRspots's Cluster node settings, its Cluster Log buttons and its command
help are built for CC Cluster. On DXSpider and AR-Cluster those pages show
a note instead (NOTE), with that software's own manual, until they're built
out for it. Commands typed in the Command box go to any node as they are.

Only what's been seen on real nodes or in their documentation is here:
  AR-Cluster: WS7I-1's welcome text names arcluster.org and its sample
    filters page, and gives "Set Dx Filter Not Skimmer and SpotterCont=NA
    or Call=<you>" as an example.
  DXSpider: dxcluster.org's manual; "sh/filter" shows your filters.
"""

from __future__ import annotations

from dataclasses import dataclass

from services.clusters import SOFTWARE


@dataclass(frozen=True)
class NodeType:
    key: str
    name: str
    links: tuple[tuple[str, str], ...]  # (text, url): the software's manual and filter help
    examples: tuple[tuple[str, str], ...]  # (command, what it does): from the node or its manual


TYPES = {
    "arcluster": NodeType(
        "arcluster", "AR-Cluster",
        (("AR-Cluster documentation", "https://arcluster.org"),
         ("AR-Cluster sample filters", "https://arcluster.org/user-guide/sample-filters.html")),
        (("Set Dx Filter Not Skimmer and SpotterCont=NA or Call={call}",
          "Human spots from North America, plus spots of you (the node's own example)"),
         ("Show/Dx", "Recent spots"),
         ("Help", "The node's own list of commands"))),
    "dxspider": NodeType(
        "dxspider", "DXSpider",
        # the wiki lives at wiki.dxspider.net/wiki/... now (the old index.php/ and dxcluster.org
        # addresses say Access denied / Not Found)
        (("DXSpider user manual", "https://wiki.dxspider.net/wiki/DXSpider_User_Manual"),
         ("Command reference", "https://wiki.dxspider.net/wiki/DXSpider_User_Command_Reference"),
         ("Filtering manual", "https://wiki.dxspider.net/wiki/DXSpider_Filtering_Manual")),
        (("sh/filter", "Show your filters"),
         ("help filtering", "The node explains its filters (help <command> for any other)"),
         ("sh/dx", "Recent spots"),
         ("help", "The node's own list of commands"))),
    "gocluster": NodeType(
        "gocluster", "GoCluster",
        (("GoCluster commands", "https://www.n2wq.com/commands/"),
         ("Filter recipes", "https://www.n2wq.com/filter-recipes/"),
         ("Filter Lab", "https://www.n2wq.com/filter-lab/")),
        (("SHOW FILTER", "Show your rules (new logins pass CW, SSB, RTTY and more, but not FT8/FT4)"),
         ("REJECT RULE 9 SOURCE=SKIMMER AND MODE=CW,RTTY AND SNR<10",
          "Drop weak skimmer spots: cuts the flood a lot (GoCluster's own example)"),
         ("REJECT RULE 8 DXCONT=EU", "Drop spots of Europe (any continent: NA, SA, EU, AF, AS, OC, AN)"),
         ("SHOW DEDUPE", "How long repeats of a spot are held back (SET DEDUPE SLOW holds them longest)"),
         ("HELP", "The node's own list of commands"))),
}

COMMON = (("DX <freq> <call> <comment>", "Send a spot, e.g. DX 14025 VP8PJ TNX QSO (the same on every node)"),)


def other(software: str) -> NodeType | None:
    """The NodeType for a node that isn't CC Cluster (DXSpider, AR-Cluster),
    else None: CC Cluster, or not known yet, gets LRspots's CC pages."""
    return TYPES.get(software)


def note(software: str, what: str = "These settings") -> str:
    """"These settings are for CC Cluster nodes. Your server runs AR-Cluster..."."""
    t = other(software)
    name = t.name if t else SOFTWARE.get(software, software)
    return (f"{what} are for CC Cluster nodes. Your server runs {name}, which LRspots doesn't have its own "
            f"settings for yet: use {name}'s commands in the Command box instead. Its manual explains them.")


def with_call(cmd: str, call: str) -> str:
    """Put the user's login call, SSID and all ("N4LR-22"), where a command
    says {call}; "<your call>" until Settings has one."""
    return cmd.replace("{call}", call.strip().upper() or "<your call>")
