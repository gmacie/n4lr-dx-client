"""Refresh the cluster server list that the app downloads each week.

dxcluster.info shows automated downloads a "One moment, please..." browser
check, so the list is refreshed by hand from a browser:

  1. Open https://dxcluster.info/telnet/DXCLUSTER.htm in your browser and
     wait for the list to appear.
  2. Save it (Ctrl+S, "Webpage, HTML only") somewhere, e.g. Downloads.
  3. From the project folder:
       uv run python tools/update_clusters.py %USERPROFILE%\\Downloads\\DXCLUSTER.htm
  4. Commit and push src/services/data/clusters.json. Every copy of the app
     picks it up within a week (no new release needed).

Keeps the CC Cluster, DXSpider and AR-Cluster nodes whose last check had no
error, each with its software.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from services import clusters  # noqa: E402

OUT = ROOT / "src" / "services" / "data" / "clusters.json"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("page", help="the dxcluster.info page saved from your browser (.htm)")
    ap.add_argument("--out", default=str(OUT), help="where to write the list (default: the app's copy)")
    ap.add_argument("--date", default=date.today().isoformat(), help="date the page was saved (default today)")
    a = ap.parse_args()

    text = Path(a.page).read_text(encoding="utf-8", errors="replace")
    found = clusters.parse_page(text)
    if len(found) < clusters.MIN_SERVERS:
        print(f"Only {len(found)} servers found, so nothing was changed. "
              f"The page began: {clusters._page_start(text)!r}", file=sys.stderr)
        print("Wait until the list shows in the browser before saving it.", file=sys.stderr)
        return 1
    clusters.write_list(Path(a.out), found, a.date)
    print(f"Wrote {len(found)} servers{clusters._by_type(found)} (list from {a.date}) to {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
