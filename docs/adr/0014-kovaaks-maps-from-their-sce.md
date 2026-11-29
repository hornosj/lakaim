# 0014 — KovaaK's maps run from their own file (.sce), not from a classification

Date: 2026-11-29 · Status: accepted; not published

## Context

ADR 0011 made the 749 playlist maps playable by **approximation**: a Lakaim
family, swapped by what an LLM classification said (size, motion, count). The
owner played them and they were not the maps: "Cooler TAF" is a flick map with
2 targets and Lakaim showed 3, in another place, at another size.

ADR 0011 assumed the `.sce` files were not public. They are **Steam Workshop
items** (app 824270), and the game keeps their ids in
`cache/SteamScenarioCache_Public.bin`: 731 of the 749 maps have one.

## Decision

1. **Ids from the game's cache** (`kvk_maps/sce.py ids`): each record stores the
   Workshop id (u64) 18 bytes before the name. The Steam API confirmed them.
2. **Download with steamcmd**, logged into an account that owns KovaaK's (the
   items are not anonymous): `steamcmd +login <user> +runscript
   kvk_maps/fonte/steamcmd_download.txt`. The `.sce` files are not committed.
3. **Compact each `.sce`** (`kvk_maps/sce.py build`) into
   `lakaim/coach/kovaaks_sce/<id>.json.gz` (~10 KB each) plus `index.json` (a
   summary per map). What is kept is what the engine simulates:
   - the map: Reflex brushes (version 8) or the newer JSON format (Cube/Ramp
     brushes with corner pivot, 100 units per side, Unreal Z-up), with MapScale;
   - the spawns: player (team A or `TeamMask` 1) and bots; when every spawn
     serves both teams, the player takes the first one;
   - each bot: hitbox (Spheroid, Cylindrical, Cuboid, head), health and
     regeneration, speed, acceleration, friction, gravity, jump, dodge
     profiles, respawn delay, rotations and lives, movement abilities (dash,
     jump, blink, launch) and the self-destruct timer;
   - the player's weapon (damage, fire rate, automatic or not) and the scoring.
4. **A 3D engine in the browser** (`web/src/trainer/sce.ts`), behind the same
   `Scenario` interface: the scene is drawn from the brushes, shots are rays
   against the real hitboxes, occluded by the brushes. The session records each
   bot's direction on the wall `z = 20`, so the Python analysis is unchanged.
5. `GET /api/kovaaks/maps` carries `sce` (the summary) on each map that has
   one, and `GET /api/kovaaks/sce/<id>` serves the whole file. The site loads it
   before the session; without it, the ADR 0011 approximation still runs.

## Rules read from the files (and how they were checked)

- **Timed targets:** the self-destruct weapon fires after `DelayBeforeShot`,
  then every `max(TimeBetweenShots, ChargeTimer)`; a projectile explodes once
  armed (`DelayAfterSpawn`); the bot uses it only after `AbilityUseTimer`.
  "1wall6targets TE 250ms" dies at 0.25 s; "Reflex Flick ... 600ms" at 0.61 s
  (two 2-damage blasts against 3 health). Both match their names.
- **Regeneration** only starts when the hits stop (at least 0.1 s): a
  "Regenerating Pokeball" with 100 HP/s against a 20 HP/s beam would be
  unkillable otherwise.
- **A bot that spawns inside a brush** (skeet under the floor) ignores it until
  it leaves it.
- **The eye inside a brush** (a platform, a volume) does not block shots.

## Consequences

- The maps are the real ones in layout, count, size, motion and weapon. What
  remains different: **the player does not move** (Lakaim has no WASD; maps
  built around peeking lose their point, and the card says so), projectiles
  hit instantly, bots don't shoot back, and KovaaK's exact AI timings are an
  interpretation of the profile fields.
- The score follows the map's rules (per kill, per damage, accuracy) but is
  not comparable to KovaaK's leaderboard.
- Proof: `npm run bot -- --sce <maps> <kovaaks_sce> <out> 30` plays 30 maps
  (static clicking maps 60–120 kills in 30 s, tracking and switching register
  damage), and all 30 sessions go through the Python analysis.
  `tests/test_kvk_sce.py` covers parsing, timers, spawns, the JSON format and
  the routes.
- Updating: re-run `ids` (new maps), the steamcmd script and `build`.
