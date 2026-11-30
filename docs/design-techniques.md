# Techniques: from a recording to the drill that trains it

Status: steps 1–5 in the code (2026-11-29), on the `techniques` branch; the generator agent ran live once (below). Not published. The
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

## Step 3: each map's technique profile (`kvk_maps/techniques_build.py`)

- **Code** reads each compacted `.sce` into `features` (targets, angular radius
  and speed, hits to kill, regeneration, lifetime, respawn, strafe and reactive
  dodges, jumps, abilities, head hitbox, accuracy scoring, spawn cone, yaw and
  pitch spread) and derives `mechanics` from a closed vocabulary (`MECHANICS`:
  `static`, `strafe`, `timed_targets`, `regen`, `accuracy_score`,
  `spawn_near_crosshair`, `vertical_spread`, …). A still bot's dodge profile and
  default jump are ignored (they inflated "vertical motion" to 569 maps).
- **Claude** (Sonnet 5.5, structured output, low effort, cached system prompt)
  rates each of the 13 techniques 0–3 from those facts, plus a one-sentence
  `demand`. 735 maps in 37 batches, US$ 1.91 through the API. **Next time run it
  through the Claude Code subscription** (`claude -p`), as the owner asked.
- `techniques.maps_for(gaps, maps)` retrieves maps by coverage of the gaps
  (Σ gap × weight/3 ÷ Σ gap), with maximal marginal relevance on the mechanics
  so the picks differ, and leaves out maps where the player has to move.

For the 20:47 match (gaps: shot timing 1.0, braking 0.92, vertical 0.88, strafe
following 0.84, reaction 0.76), the top picks were "lun long 1of1" (static,
timed, accuracy-scored heads), "Window Flick -BladeStorm-", "Counterstrafing
Floating Heads Hard", "VT PeekShot Valorant" and "Cooler TAF x Dynamic": five
different mechanics, not five strafing heads.

**Check against the owner:** a blind labeling page (an artifact with a `db`)
holds 30 maps stratified by subcategory, the ones in most of the owner's
playlists. The owner picks up to 3 techniques per map; the model's top weights
are compared against those picks (precision of the top 3).

## The 125 Hz mouse (fixed in recorder 0.3.3)

Windows 11 (22H2+, KB5028185) coalesces raw mouse input delivered to
**background** listeners into 8 ms windows (win32k `RawMouseThrottleDuration`,
default 8). The recorder sinks input while the game is in front, so it got
125 Hz with summed counts. The undocumented `0x8000` flag on
`RegisterRawInputDevices` exempts the registration (fallback to the plain sink
if rejected); clicks were never throttled. Check: record 20 s with Notepad in
front and look at `hold.mouse_hz` (≈ 1000 expected). Fallback if a build ignores
the flag: `HKCU\Control Panel\Mouse\RawMouseThrottleEnabled = 0` and sign out.

## Step 4: phases in the engine

- `ScenarioSpec.phases` (`web/src/trainer/catalog.ts`): each phase has its own
  interaction, targets, radius, motion, spawn, staircase and three mechanics
  borrowed from the `.sce` maps: `lifetimeMs` (a timed target), `spawnNear` (a
  ring around the crosshair) and `accuracyWeighted` (misses cut the score).
- `phasedScenario` (`scenarios.ts`) runs one `specScenario` per phase, back to
  back; phase k numbers its targets from k × 100000, and `interaction` is a
  getter, so the engine switches between clicking and holding.
- The bot follows the interaction per frame; `npm run bot -- --spec <spec.json>
  <session.json>` plays one spec and prints kills per phase.
- `analyze_phases` (`spec_analysis.py`) cuts the session per phase (time rebased,
  angles absolute) and reads each phase with its own spec; the result has
  `phases[]` (score, summary, expired targets, staircase) and the Results screen
  shows a Phases table. Stars of a composed map come from its adaptive phase.

## Step 5: the composer (`backend/lakaim/composer.py`)

- **Blocks:** 11 parametric phase recipes written in code (`micro_static`,
  `cluster_precise`, `timed_flicks`, `vertical_heads`, `head_line`,
  `strafe_heads`, `duel_flicks`, `strafe_track`, `reactive_track`,
  `smooth_small`, `wide_switch`). Each lists the techniques it trains, its
  mechanics and whether it is a **transfer** block (Valorant-like). Their numbers
  come from the match (`composer.context`: head radius, enemy speed and rhythm,
  reaction without anticipations, flick distance, the duel angles).
- **The agent decides** (`compose_scenario` tool): three blocks, the technique
  each attacks, why (a number from `get_technique_gaps`), the seconds (10–30,
  ≤ 60 total) and the KovaaK's map that inspired it (`find_maps`).
- **Code validates** and explains a refusal so the agent can fix the plan:
  exactly 3 phases, known blocks, no repeats, a block that trains the named
  technique, a reason, the last phase a transfer block, and not one of the
  player's last 5 composed drills (novelty).
- `create_scenario` (the single-phase scenario) stays as the fallback when no
  gap reaches 0.3.

## Classification v2: the owner's labels (2026-11-29)

The owner labeled 30 maps blind (`backend/evals/techniques_labels.json`). Version 1 missed two things:
- **grip**: the owner picked it in 17 of 30 maps, and the model put it in its top 3 for only 6. For the owner, grip means
  **fluidity**: a loose hand on small targets, in fast switching and in tracking, not tracking alone.
- **braking and strafe following** were overrated: on small-target clicking the owner says micro.

Version 2 redefines grip, adds that calibration and five of the owner's labels as examples to the prompt, and asks for an
ordered top 3 with no ties. It runs through the subscription (`claude -p`, ~3k tokens of context per call; US$ 3.37
list-price equivalent, not billed).

| Held-out maps (25, not shown as examples) | v1 (API) | v2 |
|---|---|---|
| owner's picks in the model's top 3 (no ties) | 41% | **53%** |
| owner's first pick weighted ≥ 2 | 52% | **68%** |

Random top 3: 23%. Run `python -m evals.techniques_agreement`.

## Phases: 1 to 3, decided from the data

The composer accepts 1 to 3 phases (one dominant gap or a weak recording: one focused phase of 30–60 s; two gaps:
isolate, then transfer, 15–45 s each; three distinct gaps: 10–30 s each). With more than one phase the last is a
transfer block. The agent says why it chose that many.

## Live run (2026-11-29, the 20:47 match)

The generator agent (Sonnet 5.5, API, 3 turns, US$ 0.03) called `get_technique_gaps`, `find_maps` and
`compose_scenario`. It chose three phases of 20 s because five gaps were high and close together:
- "Stop on it" (`micro_static`, shot timing): 72% of first shots before reaching the head, at 72°/s;
- "Head height" (`vertical_heads`): a height error of 1.48° at the end of the flick;
- "Your duels" (`strafe_heads`, strafe following): 2.2° behind a moving head.

It cited "VT 1w1ts Advanced" and "Counterstrafing Floating Heads Hard" as inspirations and warned that the mouse was at
125 Hz. It misspelled a map name, so `compose_scenario` now snaps `inspired_by` to the closest real map name or drops it.
The bot played the drill: 55, 40 and 48 kills across the three phases, each analyzed on its own.

## Next steps

3. ~~Reclassify the maps from the `.sce` into a technique profile~~ (done);
   compare with the owner's 30 labels.
4. ~~Phases in the engine~~ (done).
5. ~~The composer~~ (done). Missing: a live run of the generator agent, evals for
   diversity (different drills for different players and matches), fit to the
   gaps and playability (harness bots per phase on the Sprite), and the human
   test of a composed drill.
6. Confirm 1000 Hz with recorder 0.3.3 in a real match, then turn on the grip
   and tremor measures.
