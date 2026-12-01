"""E1: what each map demands of the arm, the wrist and the fingers (ground truth
of the motor model), and how much that depends on the player's sensitivity."""
from __future__ import annotations

import sys
from collections import defaultdict

import numpy as np

from common import med, sessions

folder = sys.argv[1]
rows = defaultdict(list)
for name, s in sessions(folder):
    m = s["meta"]
    tr = s["truth"]
    subs = np.array(tr["subs"]) if tr["subs"] else np.zeros((0, 7))
    tot = sum(tr["pathCm"].values()) or 1e-9
    mouse = np.array(s["mouse"]) if s["mouse"] else np.zeros((0, 3))
    vert = np.abs(mouse[:, 2]).sum() / max(1, np.abs(mouse[:, 1:]).sum())
    prim = subs[subs[:, 2] == 0] if len(subs) else subs
    corr = subs[subs[:, 2] == 1] if len(subs) else subs
    kills = max(1, sum(t["killed"] for t in s["targets"]))
    rows[(m["map"], m["player"])].append(dict(
        arm=tr["share"]["arm"], wrist=tr["share"]["wrist"], finger=tr["share"]["finger"],
        pursuit=tr["pursuitCm"] / tot,
        primDeg=med(prim[:, 6]) if len(prim) else np.nan,
        corrPerKill=len(corr) / kills if sum(t["killed"] for t in s["targets"]) >= 3 else np.nan,
        corrCm=med(corr[:, 3:6].sum(1)) if len(corr) else np.nan,
        vert=vert,
        pathPerMin=tot / (s["duration_ms"] / 60000),
    ))

maps = list(dict.fromkeys(k[0] for k in rows))
styles = list(dict.fromkeys(k[1] for k in rows))
print(f"{'map':34} {'style':9} {'arm':>4} {'wri':>4} {'fin':>4} {'purs':>5} {'prim°':>6} {'corr/k':>6} {'vert':>5} {'cm/min':>7}")
spread = []
for mp in maps:
    shares = []
    for st in styles:
        v = rows.get((mp, st))
        if not v:
            continue
        a = {k: float(np.nanmean([x[k] for x in v])) for k in v[0]}
        shares.append((a["arm"], a["wrist"], a["finger"]))
        print(f"{mp[:34]:34} {st:9} {a['arm']*100:4.0f} {a['wrist']*100:4.0f} {a['finger']*100:4.0f} {a['pursuit']*100:5.0f} {a['primDeg']:6.1f} {a['corrPerKill']:6.1f} {a['vert']*100:5.0f} {a['pathPerMin']:7.0f}")
    sh = np.array(shares)
    spread.append((mp, sh.max(0) - sh.min(0)))
print("\nHow much the segment shares move with sensitivity (max-min across styles, points):")
for mp, d in spread:
    print(f"  {mp[:34]:34} arm {d[0]*100:3.0f}  wrist {d[1]*100:3.0f}  finger {d[2]*100:3.0f}")
