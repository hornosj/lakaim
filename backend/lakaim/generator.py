"""Scenario generator: the match's duels (recording.py) + the Lakaim scores →
a new ScenarioSpec, in the same format as the catalog
(web/src/trainer/catalog.ts), which the browser engine runs directly.

The rules are deterministic and explained in the scenario itself
(`source.rules`): the agent picks the FOCUS and the name, but the numbers come
from the measured duels.

- Where targets spawn: the duel angles relative to the crosshair (to the HEAD,
  so the crosshair-placement height error comes along), mirrored horizontally
  so the side is not predictable.
- Size: the median head radius at the distances the player fought at.
- Motion: strafe with the speed and side switches measured on the enemies,
  capped at 85% of the VT Pasu Adaptive equilibrium (if there is one).
- Focus: the focused duels count double in the sampling.
"""

from __future__ import annotations

import hashlib
import json
import time

import numpy as np

FOCUSES = {
    "todos": "all duels",
    "lentos": "the duels where the crosshair took the longest to reach the head",
    "primeiro_tiro": "the duels where the first shot landed off the body",
    "overshoot": "the duels where the crosshair went past the head",
}
SHORT = {"todos": "all", "lentos": "the slow ones", "primeiro_tiro": "first shot", "overshoot": "past the head"}
MIN_DUELS = 4
RADIUS_RANGE = (0.35, 2.2)
SPEED_STATIC = 4.0  # below this (°/s), the enemies were practically standing still
SPEED_CAP = 0.85  # fraction of the VT Pasu Adaptive equilibrium


class NotEnoughDuels(ValueError):
    pass


def _focus_mask(duels: list[dict], focus: str) -> list[bool]:
    if focus == "lentos":
        reach = [d["reach_ms"] for d in duels if d.get("reach_ms") is not None]
        if not reach:
            return [False] * len(duels)
        cut = float(np.median(reach))
        return [d.get("reach_ms") is not None and d["reach_ms"] > cut for d in duels]
    if focus == "primeiro_tiro":
        return [d.get("first_shot_on_body") is False for d in duels]
    if focus == "overshoot":
        over = [d["overshoot_deg"] for d in duels if d.get("overshoot_deg") is not None]
        cut = max(0.5, float(np.median(over))) if over else 0.5
        return [(d.get("overshoot_deg") or 0) >= cut for d in duels]
    return [False] * len(duels)


def generate(duels: list[dict], focus: str = "todos", scores: dict | None = None,
             name: str | None = None, recording_ids: list[str] | None = None) -> dict:
    if focus not in FOCUSES:
        raise ValueError(f"unknown focus: {focus} (use {', '.join(FOCUSES)})")
    duels = [d for d in duels if d.get("flick_deg") is not None]
    if len(duels) < MIN_DUELS:
        raise NotEnoughDuels(f"too few duels ({len(duels)}); record a longer match (minimum {MIN_DUELS})")
    scores = scores or {}
    rules: list[str] = []

    mask = _focus_mask(duels, focus)
    weighted = [d for d, m in zip(duels, mask) for _ in range(2 if m else 1)]
    n_focus = sum(mask)
    if focus != "todos":
        rules.append(f"focus on {FOCUSES[focus]}: {n_focus} of {len(duels)} duels count double")

    # where they spawn: the head relative to the crosshair, mirrored so the side is not predictable
    offsets = []
    for d in weighted:
        offsets.append([round(d["offset_yaw"], 2), round(d["head_offset_pitch"], 2)])
        offsets.append([round(-d["offset_yaw"], 2), round(d["head_offset_pitch"], 2)])
    rules.append("the duel angles, mirrored horizontally (the target's side cannot be guessed)")

    radius = float(np.median([d["head_radius_deg"] for d in duels]))
    radius = float(np.clip(radius, *RADIUS_RANGE))
    rules.append(f"median head radius at your distances: {radius:.2f}°")

    speeds = [d["enemy_speed_deg_s"] for d in duels]
    speed = float(np.median(speeds))
    eq = scores.get("faisca_equilibrium")
    if speed < SPEED_STATIC:
        motion = {"kind": "static"}
        rules.append(f"enemies almost standing still (median {speed:.1f}°/s): static target")
        family_hint = ["1w4ts", "ww5t"]
    else:
        if eq:
            capped = min(speed, SPEED_CAP * float(eq))
            if capped < speed:
                rules.append(
                    f"{speed:.0f}°/s strafe capped at {capped:.0f}°/s (85% of your VT Pasu Adaptive equilibrium)"
                )
            speed = capped
        # time between switches: the duel window does not end on a switch, so
        # duration / (switches + ½) discounts the edge (1400 ms switching every 550 → 2 switches → 560 ms)
        seg = [d["duration_ms"] / (d["enemy_reversals"] + 0.5) for d in duels if d["enemy_reversals"] > 0]
        mean_ms = float(np.median(seg)) if seg else 1400.0
        motion = {
            "kind": "strafe",
            "speed": round(speed, 1),
            "minMs": int(max(200, mean_ms * 0.6)),
            "maxMs": int(min(2500, mean_ms * 1.4)),
            "bob": 0,
        }
        rules.append(f"strafe at {speed:.0f}°/s, switching sides every ~{mean_ms:.0f} ms, like the measured enemies")
        family_hint = ["Pasu", "Popcorn"]

    max_yaw = max(abs(o[0]) for o in offsets)
    max_pitch = max(abs(o[1]) for o in offsets)
    box = {"yaw": float(np.clip(max_yaw + 8, 20, 70)), "pitch": float(np.clip(max_pitch + 6, 10, 25))}
    # the arena is capped (a 103° FOV shows heads up to ~35° above or below the crosshair):
    # points beyond it are dropped instead of failing the whole scenario
    inside = [o for o in offsets if abs(o[0]) <= box["yaw"] and abs(o[1]) <= box["pitch"]]
    if len(inside) < len(offsets):
        rules.append(f"{len(offsets) - len(inside)} of {len(offsets)} spawn points were beyond the arena "
                     f"(±{box['yaw']:.0f}° × ±{box['pitch']:.0f}°) and were left out")
        offsets = inside

    accuracy = scores.get("first_shot_on_body_rate")
    if accuracy is not None and accuracy >= 0.8:
        radius = max(RADIUS_RANGE[0], radius * 0.9)
        rules.append("first shot on the body in 80% or more of the duels: head 10% smaller")

    # The real head is too small to start with (the harness showed it: at 0.35° with strafe,
    # even the "good" player hits 8%). The target starts at 3× the head and the staircase
    # shrinks it every two hits: the result is the head size they hit in THESE duels, and
    # the goal is to reach the real head (radiusDeg).
    adaptive = {
        "param": "radius",
        "start": round(float(np.clip(radius * 3.0, 0.8, 2.4)), 3),
        "min": round(max(0.2, radius * 0.8), 3),
        "max": 3.5,
        "harderIs": "down",
        "step": 1.15,
        "fineStep": 1.06,
        "fineAfter": 4,
        "upAfter": 2,
        "trialTimeoutMs": 2500,
    }
    rules.append(
        f"the target starts at {adaptive['start']:.2f}° and shrinks every two hits until you stabilize; "
        f"the goal is the real head ({radius:.2f}°)"
    )

    digest = hashlib.sha1(json.dumps([offsets, radius, motion, focus], sort_keys=True).encode()).hexdigest()[:8]
    sid = f"gerado-{digest}"
    pretty = name or f"Your duels · {SHORT[focus]}"
    return {
        "id": sid,
        "family": "gerado",
        "name": pretty,
        "category": "clicking",
        "subcategory": "Generated from your duels",
        "tier": "gerado",
        "adaptive": adaptive,
        "durationMs": 60000,
        "interaction": "click",
        "targets": 1,
        "radiusDeg": round(radius, 3),
        "hpMs": 0,
        "box": box,
        "minSpawnSepDeg": 0,
        "motion": motion,
        "spawn": {"kind": "offsets", "offsets": offsets, "jitterDeg": 1.5},
        "voltaic": family_hint,
        "blurb": f"Targets spawning where the enemies appeared in your matches ({len(duels)} duels). "
        + ("Focus: " + FOCUSES[focus] + "." if focus != "todos" else ""),
        "source": {
            "recordings": recording_ids or [],
            "duels": len(duels),
            "focus": focus,
            "focus_duels": n_focus,
            "rules": rules,
            "created_at": time.strftime("%Y-%m-%d %H:%M"),
        },
    }


def validate(spec: dict) -> list[str]:
    """Checks the harness requires before publishing a generated scenario."""
    problems = []
    r = spec.get("radiusDeg", 0)
    if not (RADIUS_RANGE[0] <= r <= RADIUS_RANGE[1]):
        problems.append(f"radius out of range: {r}")
    offs = spec.get("spawn", {}).get("offsets") or []
    if len(offs) < 2 * MIN_DUELS:
        problems.append("too few spawn points")
    box = spec.get("box", {})
    if any(abs(o[0]) > box.get("yaw", 0) or abs(o[1]) > box.get("pitch", 0) for o in offs):
        problems.append("spawn point outside the area")
    m = spec.get("motion", {})
    if m.get("kind") == "strafe" and not (1 <= m.get("speed", 0) <= 140):
        problems.append(f"speed out of range: {m.get('speed')}")
    return problems
