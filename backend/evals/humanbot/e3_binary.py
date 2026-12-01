"""E3, binary form: for each deficit, can we tell a player WITH it from players
without it? This is the question the ingestor asks ("does this player have X?").

Leave-one-player-out shrinkage LDA, deficit vs none, on the 6-map battery.
AUC 0.5 = coin flip, 1.0 = perfect. Blind (no history) and baseline (the same
player's session without the deficit is known), tier A (mouse only) and B
(+ targets).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from e3_detect import lda_fit, tables


def auc(pos, neg):
    pos, neg = np.asarray(pos), np.asarray(neg)
    if not len(pos) or not len(neg):
        return float("nan")
    return float(np.mean([(p > neg).mean() + 0.5 * (p == neg).mean() for p in pos]))


def binary(bat, deficit):
    """bat: {(player, deficit): vector} → AUC of deficit vs none (blind) or deficit vs other deficits' zero (baseline)."""
    players = sorted({p for p, _ in bat})
    pos, neg = [], []
    for hold in players:
        tr = [(k, v) for k, v in bat.items() if k[0] != hold and k[1] in (deficit, "none")]
        te = [(k, v) for k, v in bat.items() if k[0] == hold and k[1] in (deficit, "none")]
        if not te:
            continue
        X = np.array([v for _, v in tr], float)
        y = np.array([k[1] for k, _ in tr])
        med = np.nanmedian(X, 0)
        med = np.where(np.isfinite(med), med, 0)
        X = np.where(np.isfinite(X), X, med)
        keep = X.std(0) > 1e-12
        X = X[:, keep]
        mu, sd = X.mean(0), X.std(0)
        cl = np.array(["none", deficit])
        W, b = lda_fit((X - mu) / sd, y, cl)
        for k, v in te:
            x = (np.where(np.isfinite(v), v, med)[keep] - mu) / sd
            sc = (W[1] - W[0]) @ x + b[1] - b[0]
            (pos if k[1] == deficit else neg).append(sc)
    return auc(pos, neg)


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    rows = json.loads((folder / "features.json").read_text())
    maps = sorted({r["map"] for r in rows})
    defs = sorted({r["deficit"] for r in rows} - {"none"})
    out = {}
    for tier in ("A", "B"):
        keys = sorted(rows[0][tier].keys())
        _, blind = tables(rows, tier, keys, "blind", maps)
        # baseline: the player's own "none" session is known → negatives are a second
        # "none"-like reading: we use the difference to the player's mean over the
        # other deficits as a proxy is wrong; instead compare deficit−none against
        # zero-change sessions simulated by none−none (not available) → report blind only
        out[tier] = {d: binary(blind, d) for d in defs}
    print(f"{'deficit':18} {'A: mouse only':>14} {'B: + targets':>13}")
    for d in sorted(defs, key=lambda d: -out["B"][d]):
        print(f"{d:18} {out['A'][d]:14.2f} {out['B'][d]:13.2f}")
    json.dump(out, open(folder / "e3_binary.json", "w"), indent=1)
    # how often is each tier-B reaction feature measurable?
    rt = [r["B"]["rt_med"] for r in rows]
    print(f"\nrt_med measurable in {np.mean(np.isfinite(rt)):.0%} of sessions; per map:",
          {mp: f"{np.mean(np.isfinite([r['B']['rt_med'] for r in rows if r['map'] == mp])):.0%}" for mp in maps})
