# 0003 — Measure the mechanism of movement against the real target, in the browser

Date: 2026-11-24 · Status: accepted

## Context

aimscope recorded the raw mouse (Raw Input) during KovaaK's and cross-referenced
it with the stats CSV. It knew **how** the hand moved, but not **where** it
should go: it didn't know where the targets were. For the hackathon demo,
nobody was going to install a recorder. It had to work in the browser.

## Decision

1. **The aim trainer runs in the browser**: React, TypeScript and canvas.
   - Pointer Lock with `unadjustedMovement`, which gives the raw count without the system's acceleration.
   - Movement is read via `pointerrawupdate`.
   - Camera and targets sit on a 3D wall (`web/src/trainer/world.ts`).
   - The session carries the raw mouse, the clicks, the targets and their trajectories (schema 1, `types.ts`).
2. **The analysis is against the real target** (`backend/lakaim/analyze.py`,
   `trials.py`, `spec_analysis.py`). The kinematics come from aimscope:
   resampling, Savitzky-Golay, bouts and tremor. Per target:
   - **Reaction**: from the target spawning until movement **toward it**
     starts. Just any movement doesn't count, because the hand was still moving
     when the target spawned (found in the first real session).
   - **Anticipation**: movement toward the target before 100 ms is a guess. It
     is counted separately and doesn't enter the reaction.
   - **Corrections**: submovements that move the crosshair at least 0.2° (net)
     and have a prominence of at least 30% of the peak. Below that it's tremor.
   - **Tracking**: target reversals with velocity on both sides (±40 ms) and
     the realignment lag.
3. **Spawn relative to the crosshair** (`trainer_version` 2). In v1's fixed
   rectangle, a target at the edge predictably came from the other side, and
   "anticipating" became a strategy.
4. **Every measure has a test with a synthetic session** of known properties.
   The synthetic sessions imitate the real hand: 0.028°/count, ±4 counts of
   tremor, and the hand still moving when the target spawns.

## Rationale

- Knowing the target's position every millisecond is what turns "the hand
  moved" into "the hand got the direction wrong by 12°" or "went 0.8° past the
  center". That's what the coach needs in order to prescribe.
- In the browser, the barrier to entry is zero. Precision comes from raw
  Pointer Lock, which in Chrome and Edge delivers the mouse count.

## Consequences

- Firefox has no `pointerrawupdate` and applies the system's acceleration. The
  session records which event was used and whether `unadjustedMovement` was
  accepted, and the quality shows on screen.
- Changed a measure? `python -m lakaim.reanalyze` redoes the stored history.
- Errors the first real session exposed and that became tests: reaction,
  corrections that were actually tremor, and missed reversals.
