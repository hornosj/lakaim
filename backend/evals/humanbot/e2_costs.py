"""E2: which deficit costs what on which map.

Every simulated player plays every map with each deficit planted alone; the cost
is the drop in task performance (kills per minute, or time on target for maps
without kills) relative to the SAME player without the deficit, same seed (same
target sequence). The median over players is the map's sensitivity to that
deficit: a map trains a technique when its score depends on it.
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict

import numpy as np

from common import perf, results

# where each map sits in the benchmarks (Viscose S2 subcategory, or Voltaic/other)
CLAIM = {
    "Smoothsphere Viscose": "Control · Arm",
    "SmoothBot Perfected": "Control · Arm",
    "VT Controlsphere Viscose": "Control · Wrist",
    "Leapstrafes Control wobin": "Control · Wrist",
    "Air Angelic 4 Voltaic Easy": "Control · Fingertip",
    "cloverRawControl Viscose 50cm": "Control · Fingertip",
    "RawControlSphere": "Control · Blending",
    "Air CELESTIAL No UFO": "Control · Blending",
    "Ground Plaza Sparky V3": "Reactive · Control",
    "Plink Palace": "Reactive · Speed",
    "Air Pure": "Reactive · Reading",
    "Air Voltaic Invincible 4": "Reactive · Reading",
    "voxTargetSwitch 2": "Flick · Speed",
    "1w5ts reload": "Flick · Stability",
    "StaticSwitchingVox": "Flick · Stability",
    "1w2ts reload smallflicks": "Flick · Micro",
    "waldoTS": "Flick · Micro",
    "kinTS Voltaic": "Flick · Post-Flick",
    "B180T Voltaic": "Flick · Post-Flick",
    "Pasu Voltaic Reload": "Click · Reading",
    "CatClick": "Click · Reading",
    "VT Bounceshot Intermediate": "Click · Reading (S1)",
    "1w3ts Pasu Perfected Micro Goated": "Click · Precision",
    "VoxTS Click": "Click · Stability",
    "psalmTS Viscose Click": "Click · Stability",
    "VT Floating Heads Viscose": "Click · Stability",
    "VT PeekShot Valorant": "Valorant (Voltaic Val)",
    "Counterstrafing Floating Heads": "Valorant",
    "VT AngleShot Micro Valorant": "Valorant (Voltaic Val)",
    "Flux Valorant Reflex Flick": "Valorant",
}

if __name__ == "__main__":
    rows = results(sys.argv[1])
    base = {(r["map"], r["player"], r["seed"]): perf(r) for r in rows if r["deficit"] == "none"}
    cost = defaultdict(list)
    for r in rows:
        if r["deficit"] == "none":
            continue
        b = base.get((r["map"], r["player"], r["seed"]))
        if b and b > 0:
            cost[(r["map"], r["deficit"])].append(perf(r) / b - 1)
    maps = list(dict.fromkeys(r["map"] for r in rows))
    defs = list(dict.fromkeys(r["deficit"] for r in rows if r["deficit"] != "none"))
    M = np.array([[np.median(cost[(m, d)]) * 100 if cost[(m, d)] else np.nan for d in defs] for m in maps])
    # noise floor: how much the same player varies between seeds is not available
    # here; use the spread across players of each cell as its uncertainty
    S = np.array([[np.std(cost[(m, d)]) * 100 / np.sqrt(max(1, len(cost[(m, d)]))) if cost[(m, d)] else np.nan for d in defs] for m in maps])

    short = {d: d[:9] for d in defs}
    print(f"{'map':34} {'claim':22} " + " ".join(f"{short[d]:>9}" for d in defs))
    for i, m in enumerate(maps):
        print(f"{m[:34]:34} {CLAIM.get(m, '')[:22]:22} " + " ".join(f"{M[i, j]:9.0f}" for j in range(len(defs))))

    print("\nTop 3 costs per map (median % change of performance; ± standard error across players):")
    summary = {}
    for i, m in enumerate(maps):
        order = np.argsort(M[i])
        top = [(defs[j], M[i, j], S[i, j]) for j in order[:3]]
        neg = -np.clip(M[i], None, 0)
        iso = float(neg.max() / neg.sum()) if neg.sum() > 0 else float("nan")
        summary[m] = {"claim": CLAIM.get(m, ""), "top": [(d, round(c, 1), round(s, 1)) for d, c, s in top], "isolation": iso,
                      "costs": {d: (None if np.isnan(M[i, j]) else round(float(M[i, j]), 1)) for j, d in enumerate(defs)}}
        print(f"  {m[:34]:34} [{CLAIM.get(m, '')}]  isolation {iso:.2f}")
        print("      " + ";  ".join(f"{d} {c:+.0f}% ±{s:.0f}" for d, c, s in top))

    print("\nPer deficit: the maps that punish it most:")
    for j, d in enumerate(defs):
        order = np.argsort(M[:, j])[:4]
        print(f"  {d:16} " + ";  ".join(f"{maps[i][:26]} {M[i, j]:+.0f}%" for i in order))
    json.dump(summary, open(sys.argv[1] + "/e2_summary.json", "w"), indent=1)
