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
    tech_level = float(1.0 - np.mean(list(usable.values()))) if usable else 0.5
    ds = [d for d in duels if d.get("flick_deg") is not None]
    # how the deathmatch went, not only how the hand moved: duels won (the enemy gone right
    # after your shot), reaction and the first shot on the body. Both rates are conservative
    # proxies (a duel is every enemy you reacted to, engaged or not): on 2026-11-29 the owner,
    # who wins most of his deathmatches, read 9-16% and ~20%. The bounds are anchored there
    # (provisional, ADR 0019): he lands in the upper middle, a beginner near 0
    outcome = []
    if len(ds) >= 8:
        lk = float(np.mean([bool(d.get("likely_kill")) for d in ds]))
        outcome.append(np.clip((lk - 0.03) / (0.22 - 0.03), 0, 1))
        rt = _median(ds, "reaction_ms", lambda d: not d.get("anticipated"))
        if rt is not None:
            outcome.append(np.clip((300.0 - rt) / (300.0 - 200.0), 0, 1))
        fb = [bool(d["first_shot_on_body"]) for d in ds if d.get("first_shot_on_body") is not None]
        if len(fb) >= 8:
            outcome.append(np.clip((float(np.mean(fb)) - 0.05) / (0.35 - 0.05), 0, 1))
    outcome_level = float(np.mean(outcome)) if outcome else None
    level = round(0.5 * tech_level + 0.5 * outcome_level if outcome_level is not None else tech_level, 2)
    tier = next(name for cut, name in TIERS if level < cut)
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
    return {"level": level, "tier": tier, "technique_level": round(tech_level, 2),
            "deathmatch_level": round(outcome_level, 2) if outcome_level is not None else None,
            "bottleneck": bottleneck, "speed_gap": sp, "precision_gap": pr,
            "numbers": {k: (round(v) if isinstance(v, float) and v > 10 else v) for k, v in numbers.items() if v is not None},
            "advice": ADVICE[bottleneck],
            "note": "provisional: level = half the technique (1 - mean gap) and half the deathmatch (duels won, "
                    "reaction, first shot on the body); it sets where each scene's difficulty starts; speed = "
                    "reaction, micro, commit, flick start; precision = braking, shot timing, vertical"}


def recent_results(store, limit: int = 6) -> dict:
    """How the player did on the scene phases of their last composed drills: the agent sees
    it, and the next scenes start where the player actually was (`start_shift`)."""
    rows, finals, rates = [], [], []
    for sid in store.session_ids()[:40]:
        a = store.analysis(sid)
        if not a or not a.get("phases"):
            continue
        for ph in a["phases"]:
            sc = ph.get("score") or {}
            ad = ph.get("adaptive") or {}
            row = {"session": sid, "phase": ph.get("name"), "block": ph.get("block"), "technique": ph.get("technique"),
                   "kills": sc.get("abates"), "accuracy": sc.get("acerto")}
            if ad.get("param") == "scale":
                row.update(success=ad.get("success_rate"), final_scale=ad.get("final"))
                if ad.get("final"):
                    finals.append(float(ad["final"]))
                if ad.get("success_rate") is not None:
                    rates.append(float(ad["success_rate"]))
            elif sc.get("acerto") is not None:
                rates.append(float(sc["acerto"]))
            rows.append(row)
        if len({r["session"] for r in rows}) >= limit:
            break
    return {"phases": rows[:12], "finals": finals, "rates": rates}


def start_shift(results: dict, level_start: float) -> float:
    """Where the next scenes start, relative to the level's start: toward the scale the player
    ended at on recent scene phases, or by how far their success was from ~70%."""
    if results.get("finals"):
        f = float(np.median(results["finals"][:6]))
        return round(float(np.clip(0.6 * (f - level_start), -0.6, 0.8)), 2)
    if results.get("rates"):
        r = float(np.mean(results["rates"][:6]))
        return round(float(np.clip(1.5 * (0.72 - r), -0.4, 0.6)), 2)
    return 0.0
