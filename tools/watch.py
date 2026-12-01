"""Watch live spots go through the engine, in the terminal.

    uv run python tools/watch.py --call N4LR-22 --cty C:\\n4lr_dxclient\\data\\static\\cty.dat

Options:
    --host / --port     cluster (default dxc.n4zkf.com 7373)
    --triggers FILE     trigger file (default triggers.example.json)
    --logbook FILE      logbook for needs tags (default: the one tools/lotw_sync.py made)
    --all               print every spot, not just ones that match a trigger
    --raw               also print non-spot lines from the cluster
Type a cluster command (e.g. sh/dx 10) and press Enter to send it.
Ctrl+C to quit.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from engine import CtyDat, FilterEngine, Logbook, NeedsProvider, enrich, load_triggers  # noqa: E402
from services.cluster import ClusterClient, ClusterConfig  # noqa: E402
from services.settings import data_dir  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--call", required=True)
    ap.add_argument("--host", default="dxc.n4zkf.com")
    ap.add_argument("--port", type=int, default=7373)
    ap.add_argument("--cty", default=str(ROOT / "tests" / "data" / "cty_sample.dat"))
    ap.add_argument("--triggers", default=str(ROOT / "triggers.example.json"))
    ap.add_argument("--logbook")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--raw", action="store_true")
    ap.add_argument("--no-ve7cc", action="store_true", help="don't send set/ve7cc")
    a = ap.parse_args()
    logging.basicConfig(level=logging.ERROR)
    if not a.logbook and (data_dir() / "logbook.json").exists():
        a.logbook = str(data_dir() / "logbook.json")  # made by tools/lotw_sync.py

    if "cty_sample" in a.cty:
        print("NOTE: using the old test CTY.DAT. Pass --cty with a current one for correct DXCC.\n")
    cty = CtyDat(a.cty)
    if cty.unmapped:
        print(f"WARNING: CTY.DAT entities with no DXCC number: {cty.unmapped}\n")
    needs = NeedsProvider(Logbook.load(a.logbook)) if a.logbook else None
    engine = FilterEngine(load_triggers(a.triggers))
    stats = {"spots": 0, "hits": 0, "t0": time.monotonic(), "last": time.monotonic()}

    def on_spot(spot):
        enrich(spot, cty, needs)
        r = engine.process(spot)
        stats["spots"] += 1
        stats["hits"] += bool(r.hits)
        if r.hits or a.all:
            mark = "!!" if r.alerts else ("* " if r.hits else "  ")
            name = cty.lookup(spot.dx_call)
            country = name.entity.name if name else "?"
            trig = ",".join(t.id for t in r.hits)
            tags = ",".join(sorted(spot.needs))
            print(f"{mark} {spot.time:%H%M}Z {spot.freq_khz:>9.1f} {spot.dx_call:<12} {spot.band or '?':>5} "
                  f"{spot.mode or '?':<5} {country[:20]:<20} {spot.dx_grid or '':<4} de {spot.spotter:<10} "
                  f"{trig} {('[' + tags + ']') if tags else ''}")
        now = time.monotonic()
        if now - stats["last"] >= 60:
            mins = (now - stats["t0"]) / 60
            print(f"--- {stats['spots']} spots in {mins:.0f} min ({stats['spots'] / mins:.0f}/min), "
                  f"{stats['hits']} matched a trigger ---")
            stats["last"] = now

    def on_text(line):
        if a.raw:
            print(f"   | {line}")

    def on_status(msg):
        print(f"== {msg}")

    cfg = ClusterConfig(host=a.host, port=a.port, callsign=a.call, init_commands=[] if a.no_ve7cc else ["set/ve7cc"])
    client = ClusterClient(cfg, on_spot, on_text, on_status)

    async def keyboard():
        loop = asyncio.get_running_loop()
        while True:
            line = await loop.run_in_executor(None, sys.stdin.readline)
            if not line:
                return
            if line.strip():
                client.send(line.strip())

    async def run():
        kb = asyncio.create_task(keyboard())
        try:
            await client.run()
        finally:
            kb.cancel()

    print("legend: !! alert   * matched (in cooldown)   [needs tags]\n")
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        print("\n73")


if __name__ == "__main__":
    main()
