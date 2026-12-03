"""E1b (no motor model): how big are the movements each map asks for, and which
body segment can make them at each sensitivity?

Read from the maps themselves (target paths on the engine), not from the
simulated hand:
- flicks: the angular distance from one target to the next (click and
  switching maps);
- sweeps: how far a target travels between two direction changes (tracking).
Converted to centimetres on the pad at each cm/360 and compared with the
segment ranges in the literature (biomech report): fingers move the mouse
≲1–1.5 cm sideways (1–3 cm forward/back), the wrist 2–5 cm (max ~8), the
forearm/arm 10–40 cm.
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict

import numpy as np

from common import sessions

FINGER_CM = 1.2
WRIST_CM = 5.0
CMS = [3, 8, 15, 25, 40, 60, 100, 160]

folder = sys.argv[1]
flick = defaultdict(list)
sweep = defaultdict(list)
speed = defaultdict(list)
kind = {}
for name, s in sessions(folder):
    m = s["meta"]
    if m["player"] != "cm40":  # the map is the same for every sensitivity
        continue
    mp = m["map"]
    tp = np.array(s["tpath"], float)
    kind[mp] = s["spec"]["interaction"] if s.get("spec") else "?"
    if not len(tp):
        continue
    # flicks: first position of each new target vs where the previous one was last seen
    order = []
    for row in tp:
        if not order or order[-1][0] != row[1]:
            order.append((row[1], row))
    last = {}
    for row in tp:
        last[row[1]] = row
    ids = list(dict.fromkeys(tp[:, 1]))
    for a, b in zip(ids, ids[1:]):
        pa = last[a]
        pb = tp[tp[:, 1] == b][0]
        flick[mp].append(float(np.hypot(pb[2] - pa[2], pb[3] - pa[3])))
    # sweeps and speed of each target: smoothed path, reversals of the yaw that
    # are at least 0.5° apart
    for tid in ids:
        q = tp[tp[:, 1] == tid]
        if len(q) < 30:
            continue
        k = 7  # ~50 ms of frames
        y = np.convolve(q[:, 2], np.ones(k) / k, mode="valid")
        ext = [y[0]]
        direction = 0
        for v in y[1:]:
            d = v - ext[-1]
            if direction == 0:
                if abs(d) >= 0.5:
                    direction = np.sign(d)
                    ext.append(v)
            elif np.sign(d) == direction:
                ext[-1] = v if abs(v - ext[-2] if len(ext) > 1 else d) >= 0 else ext[-1]
            elif abs(d) >= 0.5:
                direction = -direction
                ext.append(v)
        sweep[mp].extend(float(abs(b - a)) for a, b in zip(ext, ext[1:]))
        sp = np.hypot(np.diff(q[:, 2]), np.diff(q[:, 3])) / np.maximum(1, np.diff(q[:, 0])) * 1000
        speed[mp].extend(sp[sp > 1].tolist())


def seg(cm):
    return "finger" if cm <= FINGER_CM else "wrist" if cm <= WRIST_CM else "arm"


print(f"{'map':34} {'need':6} {'median°':>8} {'p90°':>6}   segment that can make the median at: " + " ".join(f"{c:>4}" for c in CMS))
out = {}
for mp in sorted(set(flick) | set(sweep)):
    tracking = kind.get(mp) == "track"
    vals = sweep[mp] if tracking and sweep[mp] else flick[mp]
    if not vals:
        continue
    med = float(np.median(vals))
    p90 = float(np.percentile(vals, 90))
    segs = [seg(med * c / 360) for c in CMS]
    # the sensitivity band where the median movement fits each segment
    band = {g: [c for c, s_ in zip(CMS, segs) if s_ == g] for g in ("finger", "wrist", "arm")}
    out[mp] = {"need": "sweep" if tracking else "flick", "median_deg": med, "p90_deg": p90,
               "target_speed_deg_s": float(np.median(speed[mp])) if speed[mp] else None,
               "segments": dict(zip(map(str, CMS), segs)),
               "wrist_band_cm360": [min(band["wrist"]), max(band["wrist"])] if band["wrist"] else None,
               "arm_from_cm360": min(band["arm"]) if band["arm"] else None}
    print(f"{mp[:34]:34} {('sweep' if tracking else 'flick'):6} {med:8.1f} {p90:6.1f}   " + " ".join(f"{s_[0].upper():>4}" for s_ in segs))
# sensitivity where the median movement crosses into the arm (5 cm) and leaves the fingers (1.2 cm)
print("\ncm/360 at which the median movement needs the wrist (> 1.2 cm) and the arm (> 5 cm):")
for mp, o in out.items():
    print(f"  {mp[:34]:34} wrist from {FINGER_CM * 360 / o['median_deg']:6.0f} cm/360, arm from {WRIST_CM * 360 / o['median_deg']:6.0f} cm/360")
json.dump(out, open(folder + "/e1b_summary.json", "w"), indent=1)

# share of the map's movements that fall in each segment's range at a given sensitivity
from e2_costs import CLAIM  # noqa: E402  (map → benchmark subcategory)

print("\nAt 40 cm/360 (Viscose's recommended band is 30–50): share of the map's movements in each segment's range")
print(f"{'map':34} {'benchmark claim':24} {'finger':>7} {'wrist':>7} {'arm':>7}  mix")
for cm in (25, 40, 60):
    for mp, o in out.items():
        vals = np.array(sweep[mp] if o["need"] == "sweep" else flick[mp]) * cm / 360
        fr = [float(np.mean(vals <= FINGER_CM)), float(np.mean((vals > FINGER_CM) & (vals <= WRIST_CM))), float(np.mean(vals > WRIST_CM))]
        p = np.array(fr) + 1e-12
        o.setdefault("fractions", {})[str(cm)] = fr
        o.setdefault("mix_entropy", {})[str(cm)] = float(-(p * np.log(p)).sum() / np.log(3))
        if cm == 40:
            print(f"{mp[:34]:34} {CLAIM.get(mp, '')[:24]:24} {fr[0]:7.0%} {fr[1]:7.0%} {fr[2]:7.0%}  {o['mix_entropy']['40']:.2f}")
json.dump(out, open(folder + "/e1b_summary.json", "w"), indent=1)
