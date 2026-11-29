# 0007 — Provisional ruler from the benches, a single Score and gamification derived from sessions

Date: 2026-11-24 · Status: accepted (provisional ruler until there are players)

## Context

One user's feedback was that there was no starting point and no sense of
progress. The owner's request: an **assessment** that sets the next steps and a
gamification that shows how much your aim has improved, with Duolingo as the
reference.

The underlying problem is that **there is no player population** to calibrate
what "good" means. [aimscope's ADR 0004](https://github.com/hornosj/aimscope/blob/main/docs/adr/0004-regua-absoluta-para-skills-score-driven.md)
had already shown the mistake of mixing a relative ruler with an absolute one.

## Decision (the user's choices marked with ★)

1. **★ A single Score**: the harmonic mean of the energies of the 9 skills, shown
   as a **number and a star** (radar).
   - Energy goes from 100 to 1200, on the scale of the Voltaic ranks (Iron to Celestial).
   - The mean is harmonic, like Voltaic's overall rank: one weak skill pulls
     the total down.
2. **★ The provisional ruler is based on the benches**, since there are no players
   (`backend/lakaim/ruler.py`, `ruler_v1.json`).
   - The harness's 4 simulated players are anchored to Voltaic ranks:
     beginner 250, intermediate 450, good 650, elite 900.
   - The main measure of each family × level becomes a measure → energy curve.
   - **Real anchor** (`bench.py`): whoever links Steam brings in their official
     energy on KovaaK's Voltaic S5 benchmarks. Each scenario's energy follows
     the spreadsheet (threshold = the rank's energy, with linear interpolation).
   - The offset per family is at most ±300.
3. **The assessment comes first**: 9 scenarios of 40 s, one per skill. Before it
   there is no Score.
4. **★ The path is suggested, never imposed.**
   - The coach suggests starting with the weakest skill and says that this order tends to pay off more.
   - The player chooses freely.
   - 3 lessons unlock the test (the fixed intermediate level), and the test crowns the unit.
5. **★ The friends league is by the week's Score improvement** (%), not by the Score.
6. **Everything is derived from saved sessions** (`backend/lakaim/game.py`):
   - XP, a streak with one rest day per week, daily goal and daily stamina;
   - quests, achievements and stars on generated maps.
   - The only state of its own is `progress.json`, with the goal and the bench anchor.

## Rationale

- An absolute, provisional ruler, **stated as provisional** on screen and in the
  coach's prompt, is better than a ruler relative to the player themself, which
  lies about the level. And better than no ruler, which takes away the sense of
  progress.
- A league by improvement lets someone who just started compete on equal terms
  with someone who already aims well.
- Deriving everything from sessions avoids counters that drift: changing the
  ruler recomputes the whole history.

## Consequences

- To follow moving targets, the simulated players needed prediction and hand
  tremor. As a result:
  - some tracking curves still have a step between intermediate and good;
  - in adaptive Faísca, beginner and intermediate started to overlap (see
    [design-adaptive](../design-adaptive.md)).
- **Recalibrate the ruler once there are real players.** The curve for each
  family × level is a list of `[measure, energy]` points in `ruler_v1.json`;
  the simulated players can be swapped for real players' percentiles without
  touching the rest.
- The assessment with the mouse locked hasn't been played by a person yet.
