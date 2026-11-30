"""The player's level and bottleneck, measured in the deathmatch (before any drill).

The technique gaps (techniques.diagnose) say WHICH techniques are missing; this says
HOW the hand fails overall, on the two axes the coaching literature diagnoses first
(docs/research/aim-training-theory.md §2):

- **speed vs precision**: accurate but slow (reaction, time to reach the head, timid
  flicks) needs time pressure — short lifetimes, several targets, kills per time,
  medium-to-large targets (Pokeball Frenzy style) at 60-80% accuracy; fast but sloppy
  (sliding past, firing on the way, wrong height) needs accuracy-weighted scoring,
  small or head-only targets and the "confirm before you click" cue at 90%+;
- **level** (0 = beginner, 1 = elite): scales the drills — a beginner gets bigger,
  slower bots and longer lifetimes; an elite the real head and full run speed.

Provisional, like the technique bounds (ADR 0016): it ranks a player against the
same heuristics and gets recalibrated with real players.
"""

from __future__ import annotations

import numpy as np

SPEED = ("reaction", "micro", "commit", "flick_start")
PRECISION = ("braking", "shot_timing", "vertical")
TIERS = ((0.35, "beginner"), (0.55, "intermediate"), (0.75, "advanced"), (1.01, "elite"))

ADVICE = {
    "speed": ("Accurate but slow: put TIME PRESSURE on it — targets that vanish (lifetime_ms), several at once, "
              "medium-to-large targets that are safe to hit fast (a Pokeball-style ball frenzy, wide swings at "
              "run speed, window pops), scored by kills; aim for 60-80% accuracy."),
    "precision": ("Fast but sloppy: make misses COST — accuracy scoring, small or head-only targets, still or "
                  "slow ones that need a stopped crosshair; cue: confirm, then click; aim for 90%+ accuracy."),
    "both": ("Slow AND sloppy: first make it clean at a comfortable speed (bigger targets, accuracy scoring), "
             "then add time pressure in the transfer phase."),
    "balanced": ("No dominant axis: follow the technique gaps, and vary the surface (model, motion, layout) "
                 "around the worst one."),
}


def _median(duels: list[dict], key: str, cond=None) -> float | None:
    xs = [d[key] for d in duels if d.get(key) is not None and (cond is None or cond(d))]
    return float(np.median(xs)) if xs else None


def profile(duels: list[dict], techniques: list[dict] | None) -> dict:
    """{level, tier, bottleneck, speed_gap, precision_gap, numbers, advice}."""
    rows = {r["technique"]: r for r in (techniques or [])}
    usable = {k: r["gap"] for k, r in rows.items() if r.get("confidence") != "low"} or {k: r["gap"] for k, r in rows.items()}

    def axis(ids):
        g = [usable[i] for i in ids if i in usable]
        return round(float(np.mean(g)), 2) if g else None

    sp, pr = axis(SPEED), axis(PRECISION)
    if sp is None and pr is None:
        bottleneck = "balanced"
    elif sp is not None and pr is not None and sp >= 0.6 and pr >= 0.6:
        bottleneck = "both"
    elif sp is not None and (pr is None or sp - pr >= 0.15):
        bottleneck = "speed"
    elif pr is not None and (sp is None or pr - sp >= 0.15):
        bottleneck = "precision"
    else:
        bottleneck = "balanced"
    level = round(float(1.0 - np.mean(list(usable.values()))) if usable else 0.5, 2)
    tier = next(name for cut, name in TIERS if level < cut)
    ds = [d for d in duels if d.get("flick_deg") is not None]
    numbers = {
        "duels": len(ds),
        "reaction_ms": _median(ds, "reaction_ms", lambda d: not d.get("anticipated")),
        "reach_ms": _median(ds, "reach_ms"),
        "first_shot_ms": _median(ds, "first_shot_ms"),
        "first_shot_on_body_rate": (round(float(np.mean([bool(d["first_shot_on_body"]) for d in ds
                                                         if d.get("first_shot_on_body") is not None])), 2)
                                    if any(d.get("first_shot_on_body") is not None for d in ds) else None),
        "likely_kill_rate": (round(float(np.mean([bool(d.get("likely_kill")) for d in ds])), 2) if ds else None),
    }
    return {"level": level, "tier": tier, "bottleneck": bottleneck, "speed_gap": sp, "precision_gap": pr,
            "numbers": {k: (round(v) if isinstance(v, float) and v > 10 else v) for k, v in numbers.items() if v is not None},
            "advice": ADVICE[bottleneck],
            "note": "provisional: level = 1 - mean technique gap; speed = reaction, micro, commit, flick start; "
                    "precision = braking, shot timing, vertical"}
