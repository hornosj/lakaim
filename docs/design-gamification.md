# Gamification: assessment, track and habit

Reference: Duolingo. First an assessment that says where the player is, then a
track they choose freely, and the daily habit (streak, goal, quests, league).
What differs from Duolingo is that progress is MEASURED: each skill's energy
comes from the sessions, not from completed lessons.

## Energy, Score and star

- 9 skills = the 9 catalog families (the Voltaic S5.5 subcategories).
- Energy from 100 to 1200, on the Voltaic rank scale (Iron 100 … Celestial 1200).
- Family energy = average of the last 3 measurements (`backend/lakaim/game.py`).
- **Lakaim Score** = harmonic mean of the 9 energies (like Voltaic's overall
  rank): one weak skill drags the total down. On screen: the number and the
  star (radar of the 9), with the assessment dashed underneath (before × now).

## The ruler (`backend/lakaim/ruler.py`, `ruler_v1.json`)

**Provisional.** There is no player population yet. The harness's 4 simulated
players (`web/scripts/harness.ts`) played the 9 families × 3 tiers × 2 seeds
(216 sessions), and each was anchored to a Voltaic rank: beginner 250,
average 450, good 650, elite 900. The main measure (kills/min for clicking and
switching, time on target for tracking) becomes the measure → energy curve per
family × tier.

    cd web && npx esbuild scripts/harness.ts --bundle --platform=node --format=esm --outfile=../sprite/.build/harness.mjs
    node ../sprite/.build/harness.mjs --ruler ../sprite/.build/ruler
    cd ../backend && .venv/Scripts/python -m lakaim.ruler build ../sprite/.build/ruler

So the simulated players could follow moving targets, they gained prediction
(the fraction of the target's velocity they anticipate) and hand tremor
(velocity noise proportional to `noiseDeg`). Some tracking curves still have
steps between average and good: that's the limit of 4 points per curve.

**Real anchor** (`backend/lakaim/bench.py`): a player who links their Steam
account brings their official energy from the Voltaic S5 benchmarks (KovaaK's,
ids 432/431/427). Each bench scenario's energy follows the spreadsheet: each
threshold is worth the rank's energy, with linear interpolation between them.
The family takes the best scenario in the subcategory, and the best across
the 3 benches. The per-family offset is `bench − Lakaim` at link time, capped
at ±300, and added to subsequent measurements.

## Flow

1. **Assessment**: 9 scenarios of 40 s (intermediate), one per skill, in
   sequence. You can stop and continue later. At the end comes the reveal:
   the Score climbing, the rank, the star and the coach's suggestion.
2. **Track**: the 9 units, in the suggested order (weakest to strongest). The
   coach says this order tends to pay off more and that the choice is the
   player's.
   - A **lesson** is the tier recommended by energy: < 400 novice, < 700 intermediate, otherwise advanced.
   - 3 lessons unlock the **test**: the fixed intermediate, which updates the energy.
   - The test earns a crown (★) if it keeps or raises the energy.
3. **Habit**:
   - XP: 10 per minute, +5 per personal best, +5 per lesson, +15 per test, +10 per assessment scenario. After 45 min in the day, half.
   - Daily goal of 10, 20 or 30 min.
   - Streak: one day off per week doesn't break it.
   - Stamina: drops when the day's last measurement is well below the day's best, or after 45 min.
   - 3 quests per day, drawn from the date.
4. **Friends league**: every player on the Sprite, ranked by the week's Score
   IMPROVEMENT (%), not by Score. Someone who just started competes on equal
   footing.
5. **Generated maps**: stars by equilibrium radius relative to the real head
   (≤2× ★, ≤1.5× ★★, ≤1× ★★★). "Transferred" is the achievement where the
   next recorded match shows the duel improved (arrival ≥5% faster or
   overshoot ≥10% smaller).

Everything is derived from the saved sessions (no counters that drift). The
only state of its own is `progress.json` in the player's folder, with the
daily goal and the bench anchor. The coach reads all of it through the
`get_progress` tool.

## Routes

| Route | What it does |
|---|---|
| `GET /api/progress` | Score, energies, assessment, XP, streak, stamina, quests, achievements, collection, week |
| `GET /api/trail` | the units and the suggested order |
| `GET /api/league` | the week's league; only name, %, Score and XP come out |
| `POST /api/progress/goal` | sets the daily goal |
| `POST /api/bench` | links the KovaaK's account |
| `POST /api/bench/unlink` | unlinks the KovaaK's account |
| `POST /api/sessions` | accepts `context.kind` (`placement`, `lesson`, `prova` or `livre`) and returns `rewards` |

`/#revelacao` reopens the reveal screen.
