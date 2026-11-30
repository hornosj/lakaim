# Techniques: from a recording to the drill that trains it

Status: steps 1–2 in the code (2026-11-29), on the `techniques` branch. The
decision is [ADR 0016](adr/0016-train-the-missing-technique-not-the-game.md).

## The flow (target)

```
recording ─► duels + technique measures (recording.py, deterministic)
          ─► gap per technique (techniques.diagnose)
          ─► maps whose technique profile covers the gaps (retrieval, code)      [step 3]
          ─► 3-phase plan, ≤ 60 s, closed choices + a reason per phase (LLM)     [step 5]
          ─► numbers from the duels and the ruler, phases in ScenarioSpec (code) [step 4]
          ─► harness bots (60–80% success per phase) + novelty check (code)      [step 5]
```

## Measures per duel (`recording._technique`)

| Field | What it is | Technique |
|---|---|---|
| `peak_speed_deg_s` | peak speed toward the head (ballistic phase) | (context) |
| `direction_error_deg` | angle between the first 40 ms and the head | flick start |
| `landing_along_deg` | where the first movement stopped: + past, − short | braking, committing |
| `landing_pitch_deg` | height error at the end of the first movement | vertical |
| `corrections` | submovements after the first one, until settled | committing |
| `settle_ms` | until the crosshair stays 80 ms on the head (rarely measurable) | — |
| `shot_error_deg`, `shot_pitch_deg` | crosshair to head at the first shot | vertical |
| `shot_rel_speed_deg_s` | crosshair speed relative to the head at the shot | shot timing |
| `shot_before_reach` | the shot left before the crosshair ever reached the head | shot timing |
| `follow_error_deg` | median gap after reaching a moving enemy (up to 600 ms) | following a strafe |

`hold` (the whole match): `mouse_hz`, `still_s`, `jitter_deg` (RMS of the
crosshair minus its drift in still windows), `tremor_ratio` (only ≥ 500 Hz).

## The three real matches of 2026-11-29

| Technique | 19:27 (0.3.0) | 20:10 (0.3.1) | 20:47 (0.3.2) |
|---|---|---|---|
| vertical | **1.00** (1.97° / 1.24°) | **1.00** (1.27° / 0.90°) | 0.88 (1.48° / 0.66°) |
| shot timing | **0.99** (77% early, 59°/s) | 0.75 (84% early, 40°/s) | **1.00** (72% early, 72°/s) |
| strafe follow | 0.74 (2.0°) | 0.59 (1.72°) | 0.84 (2.2°) |
| braking | 0.71 (33% past, 2.2°) | 0.55 (25% past, 1.9°) | 0.92 (48% past, 1.8°) |
| placement | 0.61 | 0.72 | 0.49 |
| reaction | 0.30 (220 ms) | 0.12 (202 ms) | 0.76 (266 ms) |
| micro | 0.33 | 0.56 | 0.14 |

The same four lead in all three: the height of the flick, firing on the way
instead of on arrival, losing the head on the strafe, and sliding past it. This
is what a generated map should attack. A strafing head at the duel angles
attacks none of them in isolation.

Caveat: the mouse came in at 125 Hz (see ADR 0016). The kinematic measures
carry a lowered confidence, and the grip (jitter) varies too much between
matches (0.006°, 0.105°, 0.029°) to be used yet.

## How a technique turns into a drill (`trains_with`)

Each technique lists the constraints that train it, in map terms. Examples:

- **shot timing**: accuracy-weighted scoring, one-shot targets with a miss
  penalty, small static targets that need a still crosshair;
- **vertical**: targets at varied heights, head-only hitboxes, vertical spread
  in the spawn area;
- **braking**: static targets, small targets that punish going past, tight
  clusters;
- **grip**: tiny static targets held for a while, slow smooth tracking of a
  small target.

Step 3 will give each of the 735 maps a profile on these same techniques, from
the `.sce` parameters (timers, hitbox, spawn cones, regeneration, weapon).

## Next steps

3. Reclassify the maps from the `.sce` into a technique profile (LLM once,
   cached, like `kvk_maps/build.py`), and check it against ~30 maps the owner
   labels.
4. Phases in `ScenarioSpec`, the `.sce` mechanics on the Lakaim engine, and
   analysis per phase.
5. The composer (retrieval, LLM plan with a schema, numbers by code, harness,
   novelty), with evals for diversity, fit to the gaps and playability.
6. Fix the 125 Hz mouse in the recorder, then turn on the grip and tremor
   measures.
