"""E3: can a technique deficit be read from the recording alone?

A population of simulated players (sensitivity 3–160 cm/360, grip style and
every technique parameter vary) plays the same maps with one planted deficit
each (or none), sized at ~2 population SDs. For each map, a classifier trained
on the OTHER players predicts the deficit of a held-out player from the session
features (leave-one-player-out, shrinkage LDA). Chance = 1 / number of classes.

Variants:
- tier A (mouse counts + clicks + DPI/sensitivity) vs tier B (+ target positions);
- blind (features as they are) vs baseline (minus the same player's session
  without the deficit: what a coach with the player's history sees);
- ablated: without the features that read a planted parameter most directly
  (the reviewer's "mirror" features), to see how much rests on them;
- shuffle: labels permuted, the null (must land at chance);
- one map vs the battery (features of all maps side by side).
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from common import sessions
from features import tier_a, tier_b

MIRRORS = {"click_disp_mm_med", "tremor_peak_hz", "slow_zero_frac", "shot_speed_med", "shot_dwell_med",
           "primary_gain_med", "rt_med", "speed_cv", "vert_leak_med", "land_along_med", "land_past_rate"}


def one(item):
    _, s = item
    m = s["meta"]
    return {"map": m["map"], "player": m["player"], "deficit": m["deficit"], "A": tier_a(s), "B": tier_b(s)}


def lda_fit(X, y, classes, shrink=0.5):
    mu = np.array([X[y == c].mean(0) for c in classes])
    idx = {c: i for i, c in enumerate(classes)}
    R = X - mu[[idx[v] for v in y]]
    S = np.cov(R.T) if X.shape[1] > 1 else np.atleast_2d(R.var())
    S = (1 - shrink) * S + shrink * np.diag(np.diag(S)) + 1e-6 * np.eye(len(S))
    W = mu @ np.linalg.pinv(S)
    return W, -0.5 * np.einsum("ij,ij->i", W, mu)


def evaluate(table, classes, shuffle=False, seed=0):
    """table: {(player, deficit): vector}; leave-one-player-out."""
    rng = np.random.default_rng(seed)
    players = sorted({p for p, _ in table})
    correct = defaultdict(list)
    conf = defaultdict(int)
    for hold in players:
        tr = [(k, v) for k, v in table.items() if k[0] != hold]
        te = [(k, v) for k, v in table.items() if k[0] == hold]
        X = np.array([v for _, v in tr], float)
        y = np.array([k[1] for k, _ in tr])
        if shuffle:
            y = rng.permutation(y)
        med = np.nanmedian(X, 0)
        med = np.where(np.isfinite(med), med, 0)
        X = np.where(np.isfinite(X), X, med)
        keep = X.std(0) > 1e-12
        X = X[:, keep]
        mu0, sd = X.mean(0), X.std(0)
        W, b = lda_fit((X - mu0) / sd, y, classes)
        for k, v in te:
            x = np.where(np.isfinite(v), v, med)[keep]
            p = classes[int(np.argmax(W @ ((x - mu0) / sd) + b))]
            correct[k[1]].append(p == k[1])
            conf[(k[1], p)] += 1
    return {c: float(np.mean(correct[c])) for c in classes if correct[c]}, conf


def tables(rows, tier, keys, mode, maps):
    per_map = {}
    battery = defaultdict(list)
    for mp in maps:
        tab, base = {}, {}
        for r in rows:
            if r["map"] != mp:
                continue
            v = np.array([r[tier][k] for k in keys], float)
            tab[(r["player"], r["deficit"])] = v
            if r["deficit"] == "none":
                base[r["player"]] = v
        if mode == "baseline":
            tab = {k: v - base[k[0]] for k, v in tab.items() if k[1] != "none" and k[0] in base}
        per_map[mp] = tab
        for k, v in tab.items():
            battery[k].append(v)
    bat = {k: np.concatenate(v) for k, v in battery.items() if len(v) == len(maps)}
    return per_map, bat


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    cache = folder / "features.json"
    if cache.exists():
        rows = json.loads(cache.read_text())
    else:
        with ProcessPoolExecutor(8) as ex:
            rows = list(ex.map(one, sessions(folder), chunksize=8))
        cache.write_text(json.dumps(rows))
    print(f"{len(rows)} sessions")
    allc = np.array(sorted({r["deficit"] for r in rows}))
    maps = sorted({r["map"] for r in rows})
    keysA = sorted(rows[0]["A"].keys())
    keysB = sorted(rows[0]["B"].keys())
    runs = [
        ("A", keysA, "blind", False), ("A", keysA, "baseline", False),
        ("B", keysB, "blind", False), ("B", keysB, "baseline", False),
        ("A", [k for k in keysA if k not in MIRRORS], "blind", False),
        ("B", [k for k in keysB if k not in MIRRORS], "baseline", False),
        ("A", keysA, "blind", True),
    ]
    out = {}
    for tier, keys, mode, shuf in runs:
        name = f"{tier}{'-ablated' if len(keys) < len(keysA if tier == 'A' else keysB) else ''}-{mode}{'-SHUFFLED' if shuf else ''}"
        cl = np.array([c for c in allc if mode == "blind" or c != "none"])
        per_map, bat = tables(rows, tier, keys, mode, maps)
        accs = {mp: float(np.mean(list(evaluate(t, cl, shuf)[0].values()))) for mp, t in per_map.items()}
        rec, conf = evaluate(bat, cl, shuf)
        bal = float(np.mean(list(rec.values())))
        out[name] = {"chance": 1 / len(cl), "per_map": accs, "battery": bal, "recall": rec,
                     "confusions": {c: sorted(((n, p) for (t, p), n in conf.items() if t == c and p != c), reverse=True)[:2] for c in cl}}
        print(f"\n=== {name}  (chance {1/len(cl):.0%})   battery {bal:.0%}   per map: " + ", ".join(f"{mp[:18]} {a:.0%}" for mp, a in accs.items()))
        if not shuf and name in ("A-blind", "B-blind", "A-baseline", "B-baseline"):
            for c in cl:
                top = out[name]["confusions"][c]
                print(f"     {c:18} {rec.get(c, 0):4.0%}   ← confused with: {', '.join(f'{p} ({n})' for n, p in top)}")
    json.dump(out, open(folder / "e3_summary.json", "w"), indent=1)
