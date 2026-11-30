# 0016 — Train the missing technique, not a copy of the game

Date: 2026-11-29 · Status: accepted (steps 1–5 in the code; live run and evals missing)

## Context

The owner generated two maps from real matches and got the same map twice: one
head strafing left and right, click it. That is what `generator.py` can make:

- The match analysis measured **outcomes** (reaction, time to the head,
  overshoot, first shot). It did not measure **how the hand moved**. The
  smoothness, submovement and tremor measures inherited from aimscope ran only
  on trainer sessions.
- The LLM picked one of 4 focuses, and a focus only reweighted the sampling.
  The template was always the same: 1 target, click, the measured strafe,
  adaptive size. Valorant enemies mostly strafe (ADAD), so every match
  converges to the same map.
- Replicating the game is not how aim is trained. A drill **isolates or
  exaggerates** the missing technique: a tiny target that dies in 250 ms forces
  a light grip, and a slow, large target trains arm control. The game is the
  input, and the last step (transfer), not the template.

## Decision

1. **A fixed vocabulary of techniques** (`backend/lakaim/techniques.py`) links
   recordings to maps. Each technique carries:
   - the measures that reveal it, with provisional bounds;
   - the cue (on the effect) and the usual mistake;
   - the constraints a map must impose to train it (`trains_with`);
   - the `skills` of the map classification it maps onto.

   Thirteen techniques: reaction, flick start, braking, committing to the flick,
   micro-adjustment, shot timing, vertical control, crosshair placement,
   following a strafing head, light grip, plus three measured only in the
   trainer (smooth tracking, switching, arm control).
2. **Technique measures inside each duel** (`recording._technique`), against
   the head as it moves:
   - the ballistic peak;
   - the start direction;
   - where the first movement landed (past or short, and its height);
   - corrections until the crosshair settles;
   - error, height and crosshair speed relative to the head at the first shot,
     and whether the shot left before reaching the head;
   - the gap while following a moving enemy.

   Plus the hand at rest over the whole match (`hold_stats`: polling rate,
   jitter, tremor).
3. **A gap per technique** (`techniques.diagnose`, in the report as
   `technique`): 0 at `good`, 1 at `poor`, worst first, with the confidence
   lowered by few duels or by a mouse slower than 500 Hz.
4. **Planned (not built yet):**
   - reclassify the 735 maps from their `.sce` parameters into a technique
     profile (0–3 per technique), with the LLM once, offline and cached;
   - phases in `ScenarioSpec` (each with its own targets, motion and mechanics
     borrowed from the `.sce` engine: target lifetime, regeneration, spawn
     outside the view);
   - a composer in which **code retrieves** the maps whose profile covers the
     gaps, **the LLM decides** a 3-phase plan (isolate → overload → transfer,
     ≤ 60 s) from closed choices with a reason per phase, **code computes the
     numbers** from the duels, and the harness bots and a novelty check
     validate the result.

## Rationale

- Measurement stays deterministic and testable (ADR 0002: every number comes
  from a tool). The LLM's job moves from "pick 1 of 4 focuses" to composing a
  plan, which is where variety and judgment are worth paying for.
- The vocabulary is shared by the recording, the map classification and the
  coach, so "you fire before arriving" leads to maps that punish firing early,
  without a free-text match.

## Consequences

- The bounds are provisional and come from coaching heuristics plus 3 matches.
  They rank the player's own gaps against each other, which is what the
  composer needs. They are recalibrated like the ruler (ADR 0007).
- **The recorder's mouse came in at 125 Hz** in all three matches of 11/29
  (0.3.0 to 0.3.2), not 1000 Hz. The angle is right (counts are summed), but
  speed, corrections and tremor are blurred. Their confidence is lowered, and
  tremor is withheld below 500 Hz. Cause: Windows 11 coalesces raw input
  delivered to background listeners into 8 ms windows. Recorder 0.3.3
  registers with the undocumented `0x8000` flag that exempts it
  (see design-techniques).
- `settle_ms` is rarely measurable in a match (the crosshair seldom stays 80 ms
  within 0.5° of the head before the enemy dies or hides). It is kept as a
  measure but not used in any technique.
- The head comes from the box top (9% of the height), so the height error has
  some noise. The signed medians are close to 0 in all three matches, so there
  is no bias, but the spread is real data plus noise.
