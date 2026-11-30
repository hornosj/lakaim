# 0019 — The generator draws its scenes; difficulty starts from the deathmatch and adapts

Date: 2026-11-30 · Status: accepted; published 2026-11-30

## Context

ADR 0018 gave the generator humanoid agents and nine layouts. Playing the results, the
owner found two things:

- **"The agent picks, it does not design. That is mediocre."** Every layout was a fixed
  template: four windows evenly spaced at the same four heights, crates in one row,
  platforms in five columns. The agent only chose `layout + behavior + bots`, so every
  "windows" phase looked the same.
- **The difficulty was fixed.** The owner, who wins most of his deathmatches, made 8 kills
  at 33% accuracy in an ADAD phase. Nothing adapted inside a scene, the level came only
  from the technique gaps (provisional bounds; it rated him "intermediate"), and nothing
  checked a drill was playable. A beginner would have hit a wall.

## Decision

1. **A scene is a plan the agent draws** (`backend/lakaim/scenes.py`):
   - `structures` in metres: walls facing the player with openings anywhere (doors,
     windows, gaps, stacked), side walls, crates, pillars, platforms;
   - `groups` (1-4, 1-6 bots in all): model, behavior and where they come from: an edge of
     a structure (left/right), behind one, an opening of a wall, on a platform, an area.
   The code compiles it to the `.sce` engine, puts stands behind high windows so an
   agent's head sits in them, and refuses with the reason what cannot work: an unknown
   anchor, a structure on the player, a group whose head is never visible from the
   player (ray tests against every box), a spawn out of view, a head under 0.12°.
2. **Tools to draw with**: `propose_layouts` (procedural drafts in a style, each with an
   ASCII top view) and `preview_scene` (problems, or the top view, each group's distance,
   angles, head size, speed and visibility, and the expected success of simulated
   beginner/average/good players at the start, easiest and hardest end of the
   difficulty). `compose_scenario` requires at least one drawn phase, and the closing
   phase of a multi-phase drill must be agents that move (sphere blocks no longer close).
3. **The nine layouts became generators**: a seed draws a different plan every time
   (window counts, sizes, heights, a door; one or two gaps; crate clusters of different
   heights; irregular pillars; stepped platforms). Scene blocks get a fresh seed per drill.
4. **Difficulty**:
   - each scene phase carries a staircase on `scale` (1 = the real agent; 2.4 = 2.4× as
     wide a head and body, slower, longer-lived, with a slower strafe rhythm; 0.8 =
     overload). Each bot is a trial (killed, no miss on it, in time); 2 wins → harder,
     1 loss → easier, toward ~70% (the same staircase as the spheres, replayed by the
     analysis);
   - it **starts from the deathmatch**: level = half the technique (1 − mean gap) and half
     the outcomes (duels won, reaction, first shot on the body; bounds anchored on the
     owner, provisional), start = 1 + (1 − level);
   - and from the **last drills**: the median scale the player ended at moves the start
     (`skill.recent_results`, `start_shift`), and the agent sees those results;
   - a **playability gate** refuses a scene whose easiest end still leaves a simulated
     beginner under 20% (a heuristic: reaction + Fitts time against the exposure, a 2D
     Gaussian aim error against the head's angular size).
5. **A tab left open across a deploy reloads itself** when the served bundle changes, never
   mid-drill or while a recording is being processed (`web/src/freshness.ts`).

## Consequences

- Live (Sonnet 5.5, two real matches, US$ 0.09): the agent drew a wall with an agent
  jiggle-peeking from its right edge at ~11 m, and a facade with three windows at
  different heights at ~16 m, previewing them before composing.
- The simulated players and the deathmatch bounds are heuristics; they rank and protect,
  they do not measure. Recalibrate with real players' adaptive results.
- More turns per drill (gaps, drafts, previews, compose): the generator's cap is 18.
