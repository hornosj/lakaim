# 0018 — Scenes with humanoid agents, and variety backed by research

Date: 2026-11-30 · Status: accepted; published 2026-11-30 (`78ff79b`, Sprite and Machine)

## Context

After ADR 0016 the owner played several generated drills and saw two habits in
the generator: "one small still target" and "one big target strafing left and
right". The cause was structural, not the prompt:

- the composer only had spheres on a flat wall (17 blocks), so most technique
  gaps mapped to the same three or four shapes (`micro_static`, `duel_brake`,
  `strafe_heads`), and nothing stopped two of them from sharing a drill;
- novelty only refused the *exact* same drill as one of the last five, so
  rotating one block was enough to repeat the look;
- the agent had no knowledge of how aim training varies drills (it only had the
  KovaaK's maps from the owner's playlists as references);
- nothing in the engine looked like a Valorant enemy, and there was no cover,
  so wide swings, jiggle peeks, crouch spam or heads over a box could not exist.

The owner asked for: the player's skill measured in the deathmatch first, the
player's own crosshair, Valorant-like humanoid bots as a tool the generator can
use, scenery (walls, windows, crates) and much more creativity, informed by
research on aim training.

## Decision

1. **Scenes on the .sce engine.** `backend/lakaim/scenes.py` compiles a scene
   described in a closed vocabulary (`layout` × `model` × `behavior` + options)
   into the compact `.sce` format that `web/src/trainer/sce.ts` already simulates
   for the KovaaK's maps (ADR 0015): convex brushes, bot profiles with strafe
   (dodge) patterns, slots with respawn, the player's weapon and scoring. No new
   3D engine; the KovaaK's maps keep working unchanged.
   - Layouts: open, doorway, cover_edge, windows, boxes, pillars, heights, arena,
     corridor. Models: agent (humanoid), head, ball. Behaviors: still, adad,
     wide_swing, run_through, jiggle, crouch_spam, strafe_jump, bounce, approach.
   - The engine gained a `Humanoid` shape (head sphere, body cylinder whose lower
     45% are the legs, drawn as a silhouette with the enemy highlight), crouching,
     the first strafe direction (out of cover), and leg/body damage multipliers
     (`bodyMult` 0 = headshots only). Values from `docs/research/valorant-reference.md`:
     head centre at 165 cm (the player's eye height), 26 cm head, rifle run
     5.4 m/s, counter-strafe ~55 ms, Vandal 160/40/34.
   - The code computes the numbers from the match (duel distance from the head's
     angular size, enemy strafe speed and rhythm, reaction) and the level, and
     refuses impossible scenes with the reason (e.g. a wide swing needs cover).
2. **The player's level and bottleneck first** (`backend/lakaim/skill.py`):
   level = 1 − mean technique gap; bottleneck = speed (reaction, micro, commit,
   flick start) vs precision (braking, shot timing, vertical), with the advice
   the literature gives for each (time pressure vs misses that cost). The level
   scales the scenes (beginners get bigger, slower agents).
3. **Variety enforced in code, chosen by the agent.**
   - The composer accepts a block **or a free scene** per phase; 10 scene blocks
     (wide swings, wall jiggle, ADAD duel, crouch spam, window pops, stairs, ball
     frenzy, behind the pillars, mini deathmatch, distance ladder) give named
     recipes.
   - No two phases with the same (target model, motion, interaction, count,
     size, timed) in one drill.
   - A block that was in each of the player's last two drills rests.
   - `get_technique_gaps` returns the skill profile and `recent_drills`.
4. **Research as knowledge.** Three research documents in `docs/research/`
   (methodology and diagnosis, 46 scenario archetypes, Valorant reference) were
   distilled into `coach/drill_ideas.json` (principles + 26 archetypes, each
   buildable here) and a `drill_ideas` tool for the generator, plus a rewritten
   generator prompt (two-axis diagnosis, ramp → overload → transfer, vary the
   surface and keep the target).
5. **The player's crosshair.** `web/src/trainer/valcrosshair.ts` parses
   Valorant's profile code and the profile JSON, and draws it in device pixels
   (the game's sizes do not scale with resolution). The recorder 0.3.5 serves the
   active profile at `GET /crosshair`, read from `RiotUserSettings.ini`
   (`SavedCrosshairProfileData`), a file read only, like the display mode.

## Consequences

- A drill can now be "far stop → window pops → wide swings", or "ball frenzy →
  crouch spam", for the same gaps; the shapes that dominated cannot fill a drill.
- The agent's freedom is bounded: invented scenes are validated and every number
  still comes from the match.
- The distance from the match is provisional: the outline box's head reads about
  half of the hitbox (`HEAD_BOX_RATIO` 0.6) and the default is capped at 25 m.
- Not done: a live diversity eval of the generator across players (needs paid API
  calls), crouch/peek "bait" penalties, telegraphed spawns, the player moving.
