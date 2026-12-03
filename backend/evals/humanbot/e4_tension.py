"""E4: grip tension from loose (0) to death grip (1).

1. Performance against tension on each map (normalized to each player's best):
   is there a sweet spot, and where?
2. Which mouse-only features move with tension, and can tension be estimated
   from them for a player the estimator never saw (leave-one-player-out ridge)?
3. Can "too tight" and "too loose" be told apart when both lose the same duel?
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

folder = Path(sys.argv[1])


def one(item):
    _, s = item
    m = s["meta"]
    return {"map": m["map"], "player": m["player"], "tension": m["sweep"], "seed": m["seed"], "A": tier_a(s)}


def spearman(a, b):
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 8:
        return np.nan
    ra = np.argsort(np.argsort(a[ok]))
    rb = np.argsort(np.argsort(b[ok]))
    return float(np.corrcoef(ra, rb)[0, 1])


if __name__ == "__main__":
    res = results(folder)
    by = defaultdict(list)
    for r in res:
        by[(r["map"], r["player"], r["sweep"])].append(perf(r))
    maps = list(dict.fromkeys(r["map"] for r in res))
    players = sorted({r["player"] for r in res})
    tens = sorted({r["sweep"] for r in res})
    print("Performance vs tension (median over players, % of each player's best):")
    print(f"{'map':34} " + " ".join(f"{t:5.1f}" for t in tens) + "   best")
    curves = {}
    for mp in maps:
        rel = []
        for p in players:
            c = np.array([np.mean(by[(mp, p, t)]) for t in tens])
            if c.max() > 0:
                rel.append(c / c.max() * 100)
        med = np.median(rel, 0)
        curves[mp] = med.tolist()
        print(f"{mp[:34]:34} " + " ".join(f"{v:5.0f}" for v in med) + f"   {tens[int(np.argmax(med))]:.1f}")

    cache = folder / "features.json"
    if cache.exists():
        rows = json.loads(cache.read_text())
    else:
        with ProcessPoolExecutor(6) as ex:
            rows = list(ex.map(one, sessions(folder), chunksize=8))
        cache.write_text(json.dumps(rows))
    keys = sorted(rows[0]["A"].keys())
    print("\nFeatures that follow tension (Spearman ρ, all maps, within-map ranks):")
    rhos = {}
    for k in keys:
        vals = []
        for mp in maps:
            sub = [r for r in rows if r["map"] == mp]
            vals.append(spearman(np.array([r["tension"] for r in sub], float), np.array([r["A"][k] for r in sub], float)))
        rhos[k] = float(np.nanmedian(vals))
    for k, v in sorted(rhos.items(), key=lambda x: -abs(x[1]) if np.isfinite(x[1]) else 0)[:10]:
        print(f"  {k:22} ρ {v:+.2f}")

    # leave-one-player-out ridge estimate of tension from features, per map
    print("\nEstimating tension for an unseen player (ridge, leave-one-player-out):")
    for mp in maps:
        sub = [r for r in rows if r["map"] == mp]
        X = np.array([[r["A"][k] for k in keys] for r in sub], float)
        y = np.array([r["tension"] for r in sub], float)
        pl = np.array([r["player"] for r in sub])
        pred = np.zeros_like(y)
        for p in players:
            tr, te = pl != p, pl == p
            med = np.nanmedian(X[tr], 0)
            med = np.where(np.isfinite(med), med, 0)
            Xt = np.where(np.isfinite(X), X, med)
            mu, sd = Xt[tr].mean(0), Xt[tr].std(0) + 1e-9
            Z = np.clip((Xt - mu) / sd, -4, 4)
            A = Z[tr]
            w = np.linalg.solve(A.T @ A + 10 * np.eye(A.shape[1]), A.T @ (y[tr] - y[tr].mean()))
            pred[te] = np.clip(Z[te] @ w + y[tr].mean(), 0, 1)
        r2 = 1 - np.sum((pred - y) ** 2) / np.sum((y - y.mean()) ** 2)
        mae = np.mean(np.abs(pred - y))
        # too loose (≤0.1) vs too tight (≥0.8): correctly separated?
        lo, hi = y <= 0.1, y >= 0.8
        sep = np.mean(np.concatenate([pred[lo] < 0.45, pred[hi] > 0.45])) if lo.any() and hi.any() else np.nan
        print(f"  {mp[:34]:34} R² {r2:+.2f}  mean abs error {mae:.2f}  loose-vs-tight told apart {sep:.0%}")
    json.dump({"curves": curves, "tensions": tens, "rho": rhos}, open(folder / "e4_summary.json", "w"), indent=1)
