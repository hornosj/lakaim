# 0020 — The coach reads the body and talks like a player

Date: 2026-12-01 · Status: accepted; on the local branch `technique-research`, not published

## Context

The research of 2026-12-01 ([technique-biomechanics](../research/technique-biomechanics.md)) found three
things the coach did not use:

- **Which part of the arm makes a move is decided by its size on the mousepad**: the
  player's sensitivity turns the degrees a map asks for into centimetres. The fingers
  move the mouse up to ~1.2 cm sideways, the wrist up to ~5 cm, and the forearm/arm makes
  anything bigger. The same map trains different body parts at different sensitivities.
- **The mouse alone can read strategy errors.** Flicks that go past or stop short, too
  little or too much prediction, shooting while sliding, hesitating and a slow correction
  loop are readable. Grip tension is not: it can only be hinted at, and the hints must be
  confirmed with the player.
- **Comparing a player with their own past doubles what can be read.**

The owner asked for the coach to give human tips (body parts, tension, reaction), to be
clear and normal ("nobody measures a flick in degrees"), and for Lakaim to make training
*feel* like it works.

## Decision

1. **A body read** (`backend/lakaim/body.py`), computed for every trainer session
   (`analysis.body`) and every recorded match (`duels.json` → `body`). It is
   deterministic and covered by tests.
   - **Parts.** For each body part, set by the move's size in cm at the player's DPI and
     sensitivity, the read counts the moves, how often they went past or stopped short,
     and how often they needed a fix. The part where the aim breaks is named only when it
     is clearly worse than the others. In tracking, the parts come from how fast the hand
     moves on the pad.
   - **Flick habit** and **reaction**, with what is normal.
   - **Tension hints**, never a verdict:
     - a shaky stop right after a flick (lockout after a tension stop);
     - slow moves that come out in steps (pressing into the pad), counted only where
       quantization cannot explain them and the mouse polls at about 1000 Hz;
     - extra 8–12 Hz tremor while holding still;
     - the mouse jumping on the click, a sign of a grip that is too loose.
   - **Clicks**: sliding, hesitating, or firing before reaching the head.
   - **Tracking**: behind, ahead or on the target, and how long a turn takes.
2. **Plain words for the coach.** `body.facts()` turns the read into sentences that use
   counts, centimetres and seconds. `get_session` carries them as `body_facts`, and a new
   tool, `get_body_read`, gives them for a session or a match; the generator gets it too.
   The rules and the playbook forbid degrees, medians and measure ids in what the player
   reads. Every answer follows one card: what I saw, your hand, what to do (one body tip
   plus one cue on the effect), and how you'll know it worked. Tension is always asked
   about, never stated.
3. **Maps by body part.** `coach/map_sizes.json` holds the typical and the big moves of
   all 735 maps, measured on the engine by the human motor model. Knowledge searches and
   `find_maps` add `at_player_sens`, which says how many centimetres and which body part
   the map takes at this player's sensitivity.
4. **Seven research cards** (`metodo:`): body part, tension, reaction time, reading a
   target, clicking, flick strategy and equipment. Each has its sources.
5. **"Since last time".** The server compares a new session with the previous one of the
   same scenario and map, and keeps only changes bigger than the day-to-day swing (kills,
   accuracy, reaction, flicks past, clean moves on the weak part, tension hints). The
   results screen shows them first.
6. **The results screen and the match panel lead with "How your hand played".** The
   degree measures move into a collapsed "Technical numbers" section.

## Consequences

- Thresholds for the hints and for "clearly worse" are provisional, like the ruler (ADR
  0007), and must be recalibrated on real recordings. The tension hints rest on mechanics
  nobody has measured on a mouse. The research's open questions list cheap ways to
  validate them, such as a second mouse taped behind the first and instructed
  tension blocks.
- Without the DPI the body parts are hidden and the coach asks for it. The Setup screen now
  explains why the DPI matters.
- Recordings processed before this change have no body read; `get_body_read` says so, and
  `reprocess.py` brings them up to date.
- Live checks, 2026-12-01, on the API:
  - a session reading in Portuguese used the new format and no degrees (US$ 0.044);
  - a chat about tension and body parts called `get_body_read`, asked how the hand felt
    and gave the elbow/forearm tip (US$ 0.016).
