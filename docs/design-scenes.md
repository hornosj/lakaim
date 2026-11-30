# Scenes: humanoid agents, walls and scenery

Status: published 2026-11-30. Since [ADR 0019](adr/0019-the-generator-draws-its-scenes-and-difficulty-adapts.md)
a scene is a **plan the agent draws** (`structures` + `groups`, below); the `{layout, ...}`
form still works and is drawn by a generator, differently every time. Decision:
[ADR 0018](adr/0018-scenes-with-humanoid-agents-and-research-backed-variety.md).
Research behind it: [aim-training-theory](research/aim-training-theory.md),
[scenario-archetypes](research/scenario-archetypes.md),
[valorant-reference](research/valorant-reference.md).

## The flow

```
recording ─► technique gaps (techniques.py) + level and bottleneck (skill.py)
          ─► generator agent: get_technique_gaps → drill_ideas → (find_maps) → compose_scenario
               each phase: a block (sphere recipe or scene recipe) or its own scene
          ─► composer.py validates (gaps, transfer, no two alike, rotation) and builds
               scene phases with scenes.compile_scene → a compact .sce map inside the phase
          ─► browser: phasedScenario runs a scene phase on sce.ts (humanoids, brushes)
```

## A drawn plan (ADR 0019)

```json
{"structures": [
   {"id": "F", "type": "wall", "x": 0, "z": 14, "w": 12, "h": 5,
    "openings": [{"x": -3.5, "y": 1.2, "w": 1.2, "h": 0.9}, {"x": 4.0, "y": 0, "w": 1.4, "h": 2.4}]},
   {"id": "C", "type": "crate", "x": -2, "z": 9, "w": 1.4, "h": 1.0},
   {"id": "P", "type": "platform", "x": 7, "z": 11, "w": 3, "h": 2.2}],
 "groups": [
   {"model": "head", "behavior": "still", "count": 1, "from": {"opening": "F", "index": 0}},
   {"model": "agent", "behavior": "jiggle", "count": 1, "from": {"edge": "C", "side": "right"}},
   {"model": "agent", "behavior": "crouch_spam", "count": 1, "from": {"on": "P"}}],
 "headshot_only": true}
```

Metres; the player at x 0, z 0, looking along +z. Anchors: `edge` (+ side), `behind`,
`opening` (+ index), `on` (a platform), `area` ([x0, x1, z0, z1]). `scenes.layout` checks it
(ray tests: every group's head must be visible from the player at some position),
`scenes.preview` shows it (ASCII top view, per-group distance/angles/head/speed/visibility,
expected success of simulated players), `scenes.propose` draws drafts per style.

Difficulty: the phase's `adaptive` is a staircase on `scale` (the engine scales each new
bot's width, head, speed, strafe rhythm and lifetime), starting at
`1 + (1 − level) + start_shift` — the level from the deathmatch (`skill.profile`), the shift
from the scale the player ended at on recent scene phases (`skill.recent_results`).

## The legacy form

```json
{"layout": "doorway", "behavior": "wide_swing", "model": "agent", "bots": 2,
 "headshot_only": true, "scoring": "kills", "lifetime_ms": null,
 "distance_m": null, "speed_scale": null, "size_scale": null, "interaction": "click"}
```

| Axis | Values |
|---|---|
| layout | open, doorway, cover_edge, windows, boxes, pillars, heights, arena, corridor |
| model | agent (humanoid), head (floating), ball (Pokeball) |
| behavior | still, adad, wide_swing, run_through, jiggle, crouch_spam, strafe_jump, bounce, approach |
| options | bots 1–6 (track 1–2), click/track, kills/accuracy, headshot_only, lifetime 400–4000 ms, distance 4–45 m, speed/size scale |

`scenes.check` refuses what cannot work (a wide swing needs cover; a ball does
not crouch; tracking a still bot trains nothing) and `scenes.trains` derives the
techniques a scene trains, which the composer checks against the phase's
technique.

### What the code computes

- **Distance**: `0.6 × 13 cm / tan(head radius)` from the match, 6–25 m. The
  outline box's head is about half of the hitbox (`HEAD_BOX_RATIO`).
- **Speed**: the enemies' angular strafe speed at that distance, clamped to the
  rifle run (5.4 m/s); wide swings and jiggles at run speed; × the level's scale.
- **Strafe rhythm**: from the enemies' side switches.
- **Size**: × (1 + 0.6 × (1 − level)): beginners get bigger agents.
- **Geometry** per layout: walls in front of the bots' lane (the lane is an arc:
  the engine strafes bots around the player), windows with platforms behind,
  crates at chest height, platforms side by side and higher at the back (with
  invisible rails), a corridor from 0.4 to 2.6 × the distance.
- **Weapon**: click = a rifle, 40 body / ×4 head / ×0.85 legs, 150 HP (one tap
  to the head, four to the body); track = a beam with regeneration.

### The agent in the engine (`sce.ts`)

- `shape: "Humanoid"`: hit test = head sphere + body cylinder, legs = its lower
  45%; drawn as legs, torso, arms with a rifle, neck and head facing the player,
  with the enemy highlight color of the player's Valorant (red, yellow, purple).
- `crouchHeight` + `crouchFreq`: the head drops ~50 cm.
- `firstDir`: the first strafe goes out of cover.
- weapon `legMult`, `bodyMult` (0 = only headshots; a body hit is a miss).
- Lakaim scenes draw floors first (painter's order).

## Variety rules (composer)

- No two phases with the same (model, motion, interaction, count, size, timed).
- A block in each of the player's last two drills rests.
- `recent_drills` and `skill` go to the agent with the gaps.
- `drill_ideas` (`coach/drill_ideas.json`): 26 archetypes and the principles from
  the research; each buildable as a block or a scene; picked by coverage of the
  drill targets, fit to the bottleneck and different surfaces.

## How to check

- `pytest tests/test_scenes.py`: every valid combination compiles; impossible
  scenes are refused; the level scales; wide swings start toward the gap; the
  composer's variety rules.
- `npm run bot -- --spec <spec.json> <session.json>` plays each phase (scenes
  included).
- `python -m evals.variety_live data --only 20261129` (paid API): the generator
  on the real matches, one after the other, prints the blocks/scenes it chose.

## The player's crosshair

`web/src/trainer/valcrosshair.ts`: the profile code (`0;P;c;5;h;0;0l;4;...`) and
the profile JSON → inner/outer lines, dot and outline, drawn in device pixels
(the game's sizes do not scale with resolution). Appearance → "Your Valorant
crosshair": paste the code, or "Read from Valorant" (recorder 0.3.5,
`GET /crosshair`: `RiotLocalMachine.ini` → the account's `RiotUserSettings.ini`
→ `SavedCrosshairProfileData`, the active profile; a file read only).

## Not done

- Live diversity eval across players (paid API).
- Bait peeks with a penalty for shooting the bait, telegraphed spawns,
  bots shooting back, the player moving (no WASD in Lakaim).
- Calibrate `HEAD_BOX_RATIO` with labeled frames.
