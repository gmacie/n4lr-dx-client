"""How fast is the filter engine? Run: python bench.py

Simulates a CQWW-CW-style RBN firehose against a realistic trigger set and
reports spots per second. CQWW peaks of "several thousand a minute" are
roughly 50-100 spots/second.
"""

import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from engine import FilterEngine, Spot, Trigger, enrich_basic, needs

random.seed(1)

CALLS = [f"{p}{n}{s}" for p in ("JA", "DL", "G", "VK", "LU", "ZS", "UA", "W", "K", "EA", "I", "OH", "PY", "VE")
         for n in range(10) for s in ("AA", "ABC", "XYZ", "Q")]
CONTS = ["AS", "EU", "EU", "NA", "SA", "AF", "OC"]
FREQS = [1825, 3525, 7025, 14025, 14074.5, 21025, 28025, 18080, 24900, 50313]
TAGS = list(needs.ALL)


def make_spot(i):
    s = Spot(
        dx_call=random.choice(CALLS),
        freq_khz=random.choice(FREQS) + random.random() * 5,
        spotter=random.choice(["W3LPL-#", "K1TTT-#", "VE6WZ-#", "DK9IP-#"]),
        comment=random.choice(["CW 22 dB 28 WPM CQ", "CW 8 dB 32 WPM CQ", "", "up 2"]),
        source=random.choice(["rbn", "rbn", "rbn", "cluster"]),
    )
    enrich_basic(s)
    s.dx_dxcc = random.randint(1, 340)
    s.dx_cont = random.choice(CONTS)
    s.dx_cq = random.randint(1, 40)
    s.spotter_cont = "NA"
    s.needs = frozenset(random.sample(TAGS, k=random.choice([0, 0, 0, 1, 2])))
    return s


def make_triggers(n):
    out = []
    for i in range(n):
        cond = {
            "band": {"any": random.sample(["160m", "80m", "40m", "20m", "15m", "10m", "17m", "12m", "6m"], 3)},
            "dx_cont": {"any": random.sample(CONTS, 2)},
            "mode_group": {"none": ["DIGI"]},
        }
        if i % 3 == 0:
            cond["dx_call"] = {"any": ["JA*", "VK?A*", "LU*"]}
        if i % 4 == 0:
            cond["needs"] = {"any": random.sample(TAGS, 2)}
        if i % 5 == 0:
            cond["comment"] = {"none": ["pirate", r"\bQRT\b"]}
        out.append(Trigger(id=f"t{i}", name=f"t{i}", conditions=cond, cooldown_min=10))
    return out


if __name__ == "__main__":
    N = 100_000
    t0 = time.perf_counter()
    spots = [make_spot(i) for i in range(N)]
    t_build = time.perf_counter() - t0
    print(f"built + enriched {N:,} spots in {t_build:.2f}s  ({N / t_build:,.0f}/s)")

    for n_trig in (10, 50, 200):
        eng = FilterEngine(make_triggers(n_trig))
        t0 = time.perf_counter()
        hits = alerts = 0
        for s in spots:
            r = eng.process(s)
            hits += len(r.hits)
            alerts += len(r.alerts)
        dt = time.perf_counter() - t0
        print(f"{n_trig:>4} triggers: {N / dt:>10,.0f} spots/s   "
              f"({dt / N * 1e6:.1f} us/spot, {hits:,} hits, {alerts:,} alerts)")
