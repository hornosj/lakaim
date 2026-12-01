"""Aim techniques: the fixed vocabulary that links a recording to the maps.

A match says WHAT happened (reaction, first shot); a technique says HOW the hand
did it. Training targets the technique, not the look of the game: a map that
isolates or exaggerates the missing technique (a tiny target that dies in
250 ms forces a light grip) trains it better than a copy of Valorant. So every
technique here carries four things:

- `signature`: the measures that reveal it in a recording, with provisional
  bounds (`good` → gap 0, `poor` → gap 1, linear in between);
- `cue`: how to execute it, phrased on the effect (playbook rule), and the
  usual mistake;
- `trains_with`: the constraints a map must impose to train it, in the same
  terms the map classification uses (kvk_maps), so the composer can look maps
  up by technique;
- `measured_in`: where it can be measured today ("match", "trainer").

The bounds are PROVISIONAL (coaching heuristics plus the 3 real matches of
2026-11-29), like the ruler of ADR 0007: they rank the player's own gaps
against each other, which is what the composer needs, and get recalibrated with
real players. See docs/design-techniques.md and ADR 0016.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

KINEMATIC_MIN_HZ = 500  # below this, speeds and submovements are blurred (8 ms steps at 125 Hz)


@dataclass(frozen=True)
class Measure:
    key: str  # what to read (see _values)
    label: str
    unit: str
    good: float
    poor: float
    kinematic: bool = False  # depends on the mouse time resolution


@dataclass(frozen=True)
class Technique:
    id: str
    name: str
    what: str
    signature: tuple[Measure, ...]
    cue: str
    mistake: str
    trains_with: tuple[str, ...]
    measured_in: tuple[str, ...]
    skills: tuple[str, ...] = field(default=())  # the kvk_maps `skills` vocabulary it maps onto


TECHNIQUES: tuple[Technique, ...] = (
    Technique(
        "reaction", "Reaction",
        "Time from the enemy showing up to the hand starting toward them.",
        (Measure("reaction_ms", "median reaction", "ms", 190, 290),),
        "React to the first pixel of the outline, not to the whole body; keep the hand loose and ready.",
        "Waiting to 'see who it is' before moving.",
        ("targets appear without warning", "short target lifetime (≤ 600 ms)", "spawn far from the previous target"),
        ("match", "trainer"), ("reaction",),
    ),
    Technique(
        "flick_start", "Flick start (direction)",
        "The first 40 ms of the flick point at the head, not at the body or the old spot.",
        (Measure("direction_error_deg", "median start-direction error", "°", 10, 30, kinematic=True),),
        "Look at the head and let the hand go in a straight line; the eye leads, the hand follows.",
        "A curved first movement that drifts to the chest and bends up later.",
        ("small targets at varied angles, incl. vertical", "one target at a time, far from the last"),
        ("match", "trainer"), ("flick", "vertical"),
    ),
    Technique(
        "braking", "Braking (stopping on the head)",
        "The first movement dies ON the head instead of sliding past it.",
        (
            Measure("past_rate", "first movements landing past the head", "%", 0.20, 0.50),
            Measure("overshoot_deg", "median overshoot", "°", 0.5, 2.0),
        ),
        "Put the effort at the START of the flick and let it slow down by itself before the head (tension release); don't brake by tensing at the end.",
        "Accelerating well and never braking: the speed carries to the end of the movement.",
        ("static targets (braking isolated)", "small targets that punish going past", "targets in a tight cluster"),
        ("match", "trainer"), ("flick", "precision"),
    ),
    Technique(
        "commit", "Committing to the flick",
        "The first movement covers the distance; it does not stop short and fish for the head.",
        (
            Measure("short_rate", "first movements stopping short", "%", 0.30, 0.65),
            Measure("corrections", "median corrections after the first movement", "", 0.5, 2.0, kinematic=True),
        ),
        "One decisive movement, even if it lands a hair short, then ONE clean correction.",
        "Several timid steps toward the target (snaking).",
        ("far targets (large flicks)", "target switching that demands reaching in one go", "short target lifetime"),
        ("match", "trainer"), ("flick", "speed", "target switching"),
    ),
    Technique(
        "micro", "Micro-adjustment",
        "The last fraction of a degree: from 'near the head' to 'on the head' fast and clean.",
        (Measure("reach_ms", "median time until the crosshair reaches the head", "ms", 250, 450),),
        "Small corrections come from the fingertips and wrist, with almost no pressure on the mouse.",
        "Correcting with the arm, or squeezing the mouse for precision (it shakes more).",
        ("tiny targets (≤ 0.5°)", "targets spawning close to the crosshair", "high accuracy weighting"),
        ("match", "trainer"), ("micro-adjustment", "precision"),
    ),
    Technique(
        "shot_timing", "Shot timing (confirm, then fire)",
        "The first shot leaves when the crosshair is on the head and almost still relative to it.",
        (
            Measure("shot_before_reach_rate", "first shots fired before reaching the head", "%", 0.30, 0.70),
            Measure("shot_rel_speed_deg_s", "median crosshair speed relative to the head at the shot", "°/s", 20, 60,
                    kinematic=True),
        ),
        "Click as soon as you are on the head: on a still head let it settle for an instant, but don't wait for perfect (hesitating costs more than it saves).",
        "Clicking while the crosshair is still sliding (the shot goes where the crosshair WAS going).",
        ("accuracy-weighted scoring (misses cost)", "one-shot targets with limited ammo or a miss penalty",
         "targets that need a still crosshair (small, static)"),
        ("match", "trainer"), ("precision", "timing"),
    ),
    Technique(
        "vertical", "Vertical control",
        "The height of the crosshair at the end of the flick and at the shot matches the head.",
        (
            Measure("abs_landing_pitch_deg", "median height error at the end of the first movement", "°", 0.3, 1.0),
            Measure("abs_shot_pitch_deg", "median height error at the shot", "°", 0.25, 0.8),
        ),
        "Flick on the head line: the movement is mostly horizontal, the height is already set.",
        "Diagonal flicks that land at neck or chest height and then climb.",
        ("targets at varied heights", "head-only hitboxes", "vertical spread in the spawn area"),
        ("match", "trainer"), ("vertical", "headshot"),
    ),
    Technique(
        "placement", "Crosshair placement",
        "Before the enemy shows up, the crosshair is already at head height and near the angle.",
        (
            Measure("abs_head_offset_pitch", "median head-height error at the enemy's appearance", "°", 0.4, 1.5),
            Measure("flick_deg", "median distance from the crosshair to the head at the appearance", "°", 3.0, 8.0),
        ),
        "Travel with the crosshair at head height and on the edge where the enemy will appear.",
        "Crosshair at the floor or in the middle of the screen, far from the angles.",
        ("targets that appear at fixed, predictable angles", "short flicks to heads at one height"),
        ("match",), ("crosshair placement", "headshot"),
    ),
    Technique(
        "strafe_follow", "Following a strafing head",
        "After reaching the head, the crosshair rides it through the enemy's side switches.",
        (Measure("follow_error_deg", "median crosshair-to-head gap after reaching a moving enemy", "°", 0.6, 2.5),),
        "Match the enemy's speed and react to the stop: move WITH them, and don't bet on a switch that hasn't happened.",
        "Reaching the head and then losing it on the first side switch.",
        ("strafing targets (ADAD) with varied rhythm", "reactive tracking", "small head on a moving body"),
        ("match", "trainer"), ("strafe reading", "reactivity"),
    ),
    Technique(
        # The owner's definition (2026-11-29): a light grip means FLUIDITY, not only tracking. A tense hand
        # shakes on small targets, jerks in tracking and makes every target switch slow and stiff.
        "grip", "Light grip (fluidity)",
        "A loose, fluid hand: the crosshair glides on and between targets with no tension, in tracking, "
        "in fast target switching and on small targets alike.",
        (Measure("jitter_deg", "crosshair wander while holding still (RMS)", "°", 0.02, 0.08, kinematic=True),),
        "Hold the mouse like something light: fingertips resting, no squeeze; let the hand glide from one target "
        "to the next. Precision and speed come from a loose hand, not force.",
        "Squeezing the mouse to be precise: it shakes on small targets, jerks in tracking and makes switches stiff.",
        ("tiny targets that punish a tense hand", "fast target switching that needs loose transitions",
         "smooth tracking of a small target", "long holds with a timer"),
        ("match", "trainer"), ("stability", "smoothness", "target switching"),
    ),
    # measured in the trainer only (the match does not expose them), but in the vocabulary so maps can be found
    Technique(
        "smooth_tracking", "Smooth tracking",
        "Following a target with one continuous movement, no stop-and-go.",
        (), "Move with the target at its speed, as if walking beside it, not catching up; loosen the grip.",
        "Jerky, step-by-step following.",
        ("smooth-path targets", "small target, slow curves", "damage over time (hold fire)"),
        ("trainer",), ("smoothness", "stability"),
    ),
    Technique(
        "switching", "Target switching",
        "Leaving a dead target for the next one decisively, choosing the closest.",
        (), "The kill ends the movement; the eye is already on the next target.",
        "Pausing after each kill, or choosing far targets first.",
        ("several targets at once", "targets that need a few hits (hold to kill)"),
        ("trainer",), ("target switching", "speed"),
    ),
    Technique(
        "arm_control", "Arm control (large movements)",
        "Large movements made with the arm, keeping speed and precision across the mousepad.",
        (), "Big movements come from the shoulder and elbow; the wrist only finishes.",
        "Wrist-only aiming that runs out of range or loses control on wide turns.",
        ("wide spawn area (≥ 60° apart)", "large target moving across the whole wall"),
        ("trainer",), ("arm control",),
    ),
)

BY_ID = {t.id: t for t in TECHNIQUES}


def _med(v) -> float | None:
    a = [x for x in v if x is not None and isinstance(x, (int, float)) and math.isfinite(x)]
    return float(np.median(a)) if a else None


def _rate(v) -> tuple[float | None, int]:
    a = [bool(x) for x in v if x is not None]
    return (float(np.mean(a)) if a else None), len(a)


def _values(duels: list[dict], hold: dict) -> dict[str, tuple[float | None, int]]:
    """The value of each signature measure and how many duels it rests on."""
    col = lambda k: [d.get(k) for d in duels]  # noqa: E731
    out: dict[str, tuple[float | None, int]] = {}

    def med(key, vals):
        vals = [x for x in vals if x is not None]
        out[key] = (_med(vals), len(vals))

    med("reaction_ms", [d.get("reaction_ms") for d in duels if not d.get("anticipated")])
    for k in ("direction_error_deg", "overshoot_deg", "corrections", "reach_ms", "shot_rel_speed_deg_s",
              "flick_deg", "follow_error_deg"):
        med(k, col(k))
    med("abs_landing_pitch_deg", [abs(x) for x in col("landing_pitch_deg") if x is not None])
    med("abs_shot_pitch_deg", [abs(x) for x in col("shot_pitch_deg") if x is not None])
    med("abs_head_offset_pitch", [abs(x) for x in col("head_offset_pitch") if x is not None])
    # landing past/short: beyond the head's own radius along the flick
    past, short = [], []
    for d in duels:
        la, r = d.get("landing_along_deg"), d.get("head_radius_deg") or 0.2
        if la is not None:
            past.append(la > r)
            short.append(la < -r)
    out["past_rate"] = _rate(past)
    out["short_rate"] = _rate(short)
    out["shot_before_reach_rate"] = _rate(col("shot_before_reach"))
    j = hold.get("jitter_deg")
    out["jitter_deg"] = (j, 1 if j is not None else 0)
    return out


def _gap(value: float, m: Measure) -> float:
    return float(np.clip((value - m.good) / (m.poor - m.good), 0.0, 1.0))


def diagnose(duels: list[dict], hold: dict | None = None) -> dict:
    """The player's gap in each match-measurable technique, worst first.

    gap 0 = at or better than `good`, 1 = at or worse than `poor`. `confidence`
    drops with few duels and when the mouse time resolution blurs a kinematic
    measure (the recorder came in at 125 Hz on 2026-11-29)."""
    hold = hold or {}
    vals = _values(duels, hold)
    hz = hold.get("mouse_hz")
    coarse = hz is not None and hz < KINEMATIC_MIN_HZ
    rows = []
    for t in TECHNIQUES:
        if "match" not in t.measured_in or not t.signature:
            continue
        ev, gaps, weak = [], [], False
        for m in t.signature:
            v, n = vals.get(m.key, (None, 0))
            if v is None:
                continue
            g = _gap(v, m)
            gaps.append(g)
            shown = round(v * 100) if m.unit == "%" else round(v, 2 if abs(v) < 10 else 0)
            ev.append({"measure": m.key, "label": m.label, "value": shown, "unit": m.unit, "n": n,
                       "good": m.good * 100 if m.unit == "%" else m.good,
                       "poor": m.poor * 100 if m.unit == "%" else m.poor, "gap": round(g, 2)})
            weak = weak or (m.kinematic and coarse)
        if not gaps:
            continue
        n_min = min(e["n"] for e in ev)
        conf = "high" if n_min >= 20 else "medium" if n_min >= 8 else "low"
        if weak or t.id == "grip":
            conf = {"high": "medium", "medium": "low", "low": "low"}[conf]
        rows.append({"technique": t.id, "name": t.name, "gap": round(float(np.mean(gaps)), 2),
                     "confidence": conf, "evidence": ev})
    rows.sort(key=lambda r: (-r["gap"], r["technique"]))
    notes = []
    if coarse:
        notes.append(f"mouse came in at {hz:.0f} Hz: speed, corrections and grip measures are blurred "
                     f"(need ≥ {KINEMATIC_MIN_HZ} Hz)")
    return {"techniques": rows, "notes": notes, "bounds": "provisional (ADR 0016)"}


def coverage(gaps: dict[str, float], profile: dict[str, int]) -> float:
    """How much of the player's gaps a map trains: Σ gap × weight/3 over Σ gap (0–1)."""
    total = sum(gaps.values())
    if total <= 0:
        return 0.0
    return sum(g * profile.get(t, 0) / 3.0 for t, g in gaps.items()) / total


def maps_for(gaps: dict[str, float], maps: list[dict], k: int = 8, diversity: float = 0.35) -> list[dict]:
    """The maps whose technique profile best covers the gaps, diverse in mechanics.

    Greedy maximal-marginal-relevance: each pick is the map with the best
    coverage minus `diversity` × its mechanics overlap (Jaccard) with the maps
    already picked, so the composer gets several DIFFERENT ways to train the
    same gaps, not five copies of one drill. Maps where the player has to move
    (Lakaim keeps the player still) are left out."""
    pool = []
    for m in maps:
        prof = m.get("techniques")
        if not prof or "player_moves" in (m.get("mechanics") or []):
            continue
        cov = coverage(gaps, prof)
        if cov > 0:
            pool.append((cov, m))
    pool.sort(key=lambda x: (-x[0], -len(x[1].get("playlists") or []), -(x[1].get("plays") or 0)))
    pool = pool[: max(k * 12, 60)]
    picked: list[tuple[float, dict]] = []
    while pool and len(picked) < k:
        def mmr(item):
            cov, m = item
            mech = set(m.get("mechanics") or [])
            sim = max((len(mech & set(p.get("mechanics") or [])) / max(1, len(mech | set(p.get("mechanics") or [])))
                       for _, p in picked), default=0.0)
            return cov - diversity * sim
        best = max(pool, key=mmr)
        pool.remove(best)
        picked.append(best)
    return [{"name": m["name"], "id": m["id"], "coverage": round(cov, 2),
             "trains": {t: m["techniques"][t] for t in gaps if m["techniques"].get(t, 0) >= 2},
             "mechanics": m.get("mechanics") or [], "demand": m.get("demand"), "subcategory": m.get("subcategory")}
            for cov, m in picked]


def card(tid: str) -> dict:
    """What the coach and the composer need about one technique."""
    t = BY_ID[tid]
    return {"id": t.id, "name": t.name, "what": t.what, "cue": t.cue, "mistake": t.mistake,
            "trains_with": list(t.trains_with), "skills": list(t.skills), "measured_in": list(t.measured_in)}
