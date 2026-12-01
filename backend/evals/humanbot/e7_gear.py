"""E7: equipment. Mousepad surface (glass / speed / balanced / control) × mouse
weight (45–110 g) × grip tension (0.15 / 0.35 / 0.7), reference player at
40 cm/360.

1. Performance of each combination (median over seeds, % of the map's best).
2. Interactions: the best tension on each pad, the best weight on each pad.
3. Does the equipment leave a trace in the counts (stick-slip, tremor band,
   click displacement)? If it does, the ingestor must ask for the gear or it
   will mistake a pad for a grip.
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from common import perf, results, sessions
from features import tier_a


def one(item):
    _, s = item
    m = s["meta"]
    return {"map": m["map"], "player": m["player"], "A": tier_a(s)}


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    res = results(folder)
    maps = list(dict.fromkeys(r["map"] for r in res))
    pads = ["glass", "speed", "balanced", "control"]
    weights = sorted({r["mouseG"] for r in res})
    tens = sorted({float(r["player"].split("_t")[1]) for r in res})
    P = defaultdict(list)
    for r in res:
        k = float(r["player"].split("_t")[1])
        P[(r["map"], r["pad"], r["mouseG"], k)].append(perf(r))
    rel = {}
    for mp in maps:
        best = max(np.mean(v) for (m, *_), v in P.items() if m == mp)
        for key, v in P.items():
            if key[0] == mp:
                rel[key] = np.mean(v) / best * 100
    print("Mean over maps, % of each map's best (rows: pad × tension; columns: mouse weight)")
    print(f"{'pad':9} {'tension':7} " + " ".join(f"{w:>6}g" for w in weights))
    for pad in pads:
        for k in tens:
            row = [np.mean([rel[(mp, pad, w, k)] for mp in maps]) for w in weights]
            print(f"{pad:9} {k:7.2f} " + " ".join(f"{v:7.0f}" for v in row))
    print("\nBest tension per pad (mean over maps and weights):")
    for pad in pads:
        by_t = {k: np.mean([rel[(mp, pad, w, k)] for mp in maps for w in weights]) for k in tens}
        print(f"  {pad:9} " + "  ".join(f"t{k}: {v:.0f}" for k, v in by_t.items()) + f"   → best {max(by_t, key=by_t.get)}")
    print("\nPer map, best combination and worst:")
    for mp in maps:
        ks = [k for k in rel if k[0] == mp]
        b = max(ks, key=rel.get)
        w = min(ks, key=rel.get)
        print(f"  {mp[:32]:32} best {b[1]}/{b[2]}g/t{b[3]}  worst {w[1]}/{w[2]}g/t{w[3]} ({rel[w]:.0f}%)")

    cache = folder / "features.json"
    if cache.exists():
        rows = json.loads(cache.read_text())
    else:
        with ProcessPoolExecutor(8) as ex:
            rows = list(ex.map(one, sessions(folder), chunksize=8))
        cache.write_text(json.dumps(rows))
    print("\nTraces of the equipment in the counts (median of the feature, all maps; rows: pad, at tension 0.35, 60 g):")
    keys = ["slow_zero_frac", "tremor_share", "tremor_peak_hz", "click_disp_mm_med", "first_corr_reverse", "speed_cv"]
    print(f"{'':9} " + " ".join(f"{k[:14]:>15}" for k in keys))
    for pad in pads:
        sel = [r for r in rows if r["player"] == f"{pad}_60g_t0.35"]
        print(f"{pad:9} " + " ".join(f"{np.nanmedian([r['A'][k] for r in sel]):15.3f}" for k in keys))
    print("\nSame, rows = tension on the balanced pad at 60 g (to compare a pad's trace with a grip's):")
    for k in tens:
        sel = [r for r in rows if r["player"] == f"balanced_60g_t{k}"]
        print(f"t{k:<8} " + " ".join(f"{np.nanmedian([r['A'][q] for r in sel]):15.3f}" for q in keys))
    print("\nSame, rows = mouse weight (balanced pad, tension 0.35):")
    for w in weights:
        sel = [r for r in rows if r["player"] == f"balanced_{w}g_t0.35"]
        print(f"{w:>4} g    " + " ".join(f"{np.nanmedian([r['A'][q] for r in sel]):15.3f}" for q in keys))
