import io
import json
import os
import time

import pytest

from services import clusters
from services.clusters import ClusterServer, parse_page

# Rows as the page shows them: node, host[:port], software, last seen, status.
ROWS = [
    ("N4ZKF-1", "dxc.n4zkf.com:7373", "CC Cluster", "2026-12-01", ""),
    ("VE7CC-1", "ve7cc.net", "CC Cluster", "2026-12-01", ""),  # no port -> 23
    ("AE5E", "dxspots.com:7300", "CC Cluster", "2026-12-01", ""),
    ("W8AEF", "w8aef.ddns.net:7373", "CC Cluster", "", "unknown remote host: w8aef.ddns.net"),
    ("KI5T-2", "98.181.43.23:7300", "CC Cluster", "",
     'problem connecting to "98.181.43.23", port 7300: Connection refused'),
    ("N3HYM-4", "n3hym.ddns.net:7373", "CC Cluster", "2026-11-17",
     'problem connecting to "n3hym.ddns.net", port 7373: connect timed-out'),
    ("7N4TWL-7", "7n4twl.homeip.net:7300", "DX Spider", "2026-12-01", ""),
    ("6L0NJ", "dxc.dx.or.kr", "AR-Cluster", "2026-12-01", ""),
]
EXPECT = [ClusterServer("6L0NJ", "dxc.dx.or.kr", 23, "arcluster"), ClusterServer("7N4TWL-7", "7n4twl.homeip.net", 7300,
                                                                                 "dxspider"),
          ClusterServer("AE5E", "dxspots.com", 7300), ClusterServer("N4ZKF-1", "dxc.n4zkf.com", 7373),
          ClusterServer("VE7CC-1", "ve7cc.net", 23)]


def as_list_items(rows):
    li = "".join(f'<li><a href="https://www.qrz.com/db/{n}">{n}</a> <a href="telnet://{h}">{h}</a> '
                 f"{sw} {seen} {st}</li>\n" for n, h, sw, seen, st in rows)
    return f"<html><body><p>Node Address Software Last Seen Status</p><ul>\n{li}</ul></body></html>"


def as_table(rows):
    tr = "".join(f"<tr><td>{n}</td><td><a href='telnet://{h}'>{h}</a></td><td>{sw}</td><td>{seen}</td>"
                 f"<td>{st.replace(chr(34), '&quot;')}</td></tr>" for n, h, sw, seen, st in rows)
    return f"<table><tr><th>Node</th><th>Address</th></tr>{tr}</table>"


def as_preformatted(rows):
    return "<pre>\n" + "\n".join(f"{n}  {h}  {sw}  {seen}  {st}" for n, h, sw, seen, st in rows) + "\n</pre>"


@pytest.mark.parametrize("layout", [as_list_items, as_table, as_preformatted])
def test_parse_keeps_only_working_cc_cluster(layout):
    assert parse_page(layout(ROWS)) == EXPECT


def test_bundled_list():
    clusters.load()
    s = clusters.servers()
    assert len(s) >= clusters.MIN_SERVERS and len({x.node for x in s}) == len(s)
    z = clusters.by_node(clusters.DEFAULT_NODE)
    assert (z.host, z.port) == ("dxc.n4zkf.com", 7373)
    assert clusters.find("DXC.N4ZKF.COM", 7373) == z
    assert clusters.by_node("W8AEF") is None  # had an error on the page
    assert clusters.by_node("VE7CC-1").port == 23


def test_default_settings_point_at_the_default_node():
    from services.settings import Settings

    st = Settings()
    assert clusters.find(st.cluster_host, st.cluster_port).node == clusters.DEFAULT_NODE


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


def big_page():
    rows = ROWS + [(f"W{i}ABC", f"dxc{i}.example.net:7373", "CC Cluster", "2026-12-01", "") for i in range(12)]
    return as_list_items(rows)


def big_json(fetched="2026-12-10"):
    """What the repo's clusters.json looks like (built from the page)."""
    from dataclasses import asdict
    found = clusters.parse_page(big_page())
    return json.dumps({"source": clusters.PAGE_URL, "fetched": fetched,
                       "clusters": [asdict(x) for x in found]}).encode()


def test_downloads_from_the_repo_not_the_page():
    assert clusters.URL.startswith("https://raw.githubusercontent.com/gmacie/n4lr-dx-client/")
    assert clusters.URL.endswith("/src/services/data/clusters_all.json")  # clusters.json: CC only, for 0.9.27


def test_weekly_refresh_writes_cache(tmp_path):
    cache = tmp_path / "clusters.json"
    msg = clusters.refresh_if_old(cache, opener=lambda r, timeout: Resp(big_json()))
    assert cache.exists() and "17 cluster servers: 15 CC Cluster, 1 DXSpider, 1 AR-Cluster (list from 2026-12-10)" in msg
    assert clusters.by_node("W3ABC").host == "dxc3.example.net"

    def boom(*a, **k):
        raise AssertionError("fresh cache: should not download")

    clusters.refresh_if_old(cache, opener=boom)  # less than a week old


def test_broken_download_keeps_old_list(tmp_path):
    cache = tmp_path / "clusters.json"
    clusters.refresh_if_old(cache, opener=lambda r, timeout: Resp(big_json()))
    old = time.time() - 8 * 86400
    os.utime(cache, (old, old))
    msg = clusters.refresh_if_old(cache, opener=lambda r, timeout: Resp(b"<html>Site maintenance</html>"))
    assert "skipped" in msg and clusters.by_node("W3ABC") is not None
    assert json.loads(cache.read_text())["clusters"]  # cache untouched

    def down(*a, **k):
        raise OSError("no network")

    assert "cluster servers" in clusters.refresh_if_old(cache, opener=down)


def test_no_cache_and_no_network_uses_bundled(tmp_path):
    def down(*a, **k):
        raise OSError("no network")

    msg = clusters.refresh_if_old(tmp_path / "none.json", opener=down)
    assert clusters.by_node("N4ZKF-1") is not None and "(list from " in msg


def test_a_page_that_cannot_be_read_is_described_in_the_log(tmp_path, caplog):
    import io
    import logging

    from services import clusters as C
    page = "<html><head><title>Just a moment...</title></head><body>Checking your browser</body></html>"

    def opener(req, timeout=0):
        return io.BytesIO(page.encode())

    caplog.set_level(logging.WARNING)
    C.refresh_if_old(tmp_path / "clusters.json", opener=opener, force=True)
    assert "gave only 0 servers" in caplog.text
    assert "Just a moment" in caplog.text and "Checking your browser" in caplog.text


def test_update_tool_builds_the_repo_list_from_a_saved_page(tmp_path):
    import subprocess
    import sys
    from pathlib import Path
    page = tmp_path / "DXCLUSTER.htm"
    page.write_text(big_page(), encoding="utf-8")
    out = tmp_path / "clusters_all.json"
    tool = Path(__file__).resolve().parents[1] / "tools" / "update_clusters.py"
    r = subprocess.run([sys.executable, str(tool), str(page), "--out", str(out), "--date", "2026-12-10"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    d = json.loads(out.read_text())
    assert d["fetched"] == "2026-12-10" and len(d["clusters"]) == 17 and "15 CC Cluster" in r.stdout
    cc = json.loads((tmp_path / "clusters.json").read_text())  # the list 0.9.27 and earlier download
    assert len(cc["clusters"]) == 15 and {c["software"] for c in cc["clusters"]} == {"cc"}


def test_update_tool_refuses_the_browser_check_page(tmp_path):
    import subprocess
    import sys
    from pathlib import Path
    page = tmp_path / "DXCLUSTER.htm"
    page.write_text("<title>One moment, please...</title>", encoding="utf-8")
    out = tmp_path / "clusters.json"
    tool = Path(__file__).resolve().parents[1] / "tools" / "update_clusters.py"
    r = subprocess.run([sys.executable, str(tool), str(page), "--out", str(out)], capture_output=True, text=True)
    assert r.returncode != 0 and not out.exists() and "One moment" in (r.stdout + r.stderr)


def test_software_is_kept_and_detected():
    from services.clusters import detect_software
    found = parse_page(as_table(ROWS))
    assert {x.node: x.software for x in found}["7N4TWL-7"] == "dxspider"
    assert "(AR-Cluster)" in next(x for x in found if x.node == "6L0NJ").label
    assert detect_software("Welcome to WS7I-1, running AR-Cluster 6.6.269.") == "arcluster"
    assert detect_software("DX Spider") == "dxspider" and detect_software("CC-Cluster") == "cc"
    assert detect_software("Please enter your call") == ""


def test_old_lists_are_all_cc_and_servers_filter_by_type(tmp_path):
    old = tmp_path / "clusters.json"
    rows = [{"node": f"W{i}ABC", "host": f"dxc{i}.example.net", "port": 7373} for i in range(12)]
    old.write_text(json.dumps({"fetched": "2026-12-01", "clusters": rows}))
    assert "all CC Cluster" in clusters.load(old)
    assert len(clusters.servers("cc")) == 12 and clusters.servers("dxspider") == ()
    clusters.write_list(old, parse_page(as_table(ROWS)) + [ClusterServer(f"K{i}X", f"n{i}.example", 23)
                                                          for i in range(10)], "2026-12-02")
    clusters.load(old)
    assert [x.node for x in clusters.servers("arcluster")] == ["6L0NJ"]


def test_nodes_json():
    from services.clusters import parse_nodes_json
    text = json.dumps({"generated": "2026-12-27T17:21:30+00:00", "count": 5, "nodes": [
        {"Node": "WS7I-1", "Address": "ws7i.ewarg.org", "Port": 7300, "Active": "Yes", "Software": "AR-Cluster"},
        {"Node": "GB7DJK", "Address": "gb7djk.dxcluster.net", "Port": 7300, "Active": "Yes", "Software": "DX Spider"},
        {"Node": "K9LC", "Address": "K9LC.DDNS.NET", "Port": 7300, "Active": "Yes", "Software": "CC Cluster"},
        {"Node": "AI3I-15", "Address": "dx.ai3i.net", "Port": 7373, "Active": "Yes", "Software": "pyCluster"},
        {"Node": "W1XX", "Address": "w1xx.example", "Port": 23, "Active": "No", "Software": "CC Cluster"},
    ]})
    found, generated = parse_nodes_json(text)
    assert generated == "2026-12-27"
    assert found == [ClusterServer("GB7DJK", "gb7djk.dxcluster.net", 7300, "dxspider"),
                     ClusterServer("K9LC", "k9lc.ddns.net", 7300, "cc"),
                     ClusterServer("WS7I-1", "ws7i.ewarg.org", 7300, "arcluster")]


def test_bundled_list_has_every_type():
    clusters.load(None)
    kinds = {x.software for x in clusters.servers()}
    assert kinds == {"cc", "dxspider", "arcluster", "gocluster"} and len(clusters.servers()) > 100
    assert clusters.by_node("N2WQ-2").host == "cluster.n2wq.com"


def test_gocluster_welcome():
    text = "Your IP address is recorded...\r\n<CLUSTER> GoCluster DX Cluster\r\nlogin: "
    assert clusters.detect_software(text) == "gocluster"


def test_running_beats_a_name_mentioned_first():
    ea2cw = ("Please consider changing your\r\nconnection to  EA2CW-2 DXSpider\r\n at cluster.gautxori.com:7373\r\n"
             "==============\r\nRunning CC Cluster software version 3.397\r\nPlease enter your call:")
    assert clusters.detect_software(ea2cw) == "cc"
    assert clusters.detect_software("Welcome to WS7I-1 running AR-Cluster 6.6.269") == "arcluster"
    assert clusters.detect_software("Hello, this is DXSpider") == "dxspider"  # no "running": the first name
