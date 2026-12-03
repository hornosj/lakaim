# 0021 — Maps are chosen for the technique behind the player's errors, on the part of the arm that fails

Date: 2026-12-01 · Status: accepted; on the local branch `technique-research`, not published

## Context

The owner asked whether, now that Lakaim reads the hand (ADR 0020), it can point to maps that
train a TECHNIQUE instead of maps that look like a generic Valorant fight. Nothing tied a
finding of the body read to a map: the coach had to turn "your big moves go past the target"
into a weakness id by itself and search for it.

The plan was to replace the map technique profiles, which an LLM had read from each map's
rules (ADR 0016), with a measured profile. A simulated human would play each map with and
without one motor defect, and the drop in performance would be what that defect costs there
(E2 in the [research](../research/technique-biomechanics.md)).

## What the measurement showed

- The measured profile was built for all 735 maps (`coach/map_punish.json`):
  - 3 players at 30, 40 and 55 cm/360, 2 seeds each;
  - 17 defects: past, short, too little or too much prediction, hesitating, sliding, slow
    loop, tension stop, tense or loose grip, micro/finger/arm/flick noise, vertical, slow
    reaction, jerky pursuit;
  - 79,380 runs, about 1.5 h on 8 processes;
  - 710 maps profiled, 46 of them not playable by the simulated player.
- **Against the owner's 30 blind labels it agrees LESS than the LLM profile.** On the 25 maps
  the LLM did not see as examples, hit@3 is 37% for the measured profile against 53% for the
  LLM's (random: 23%). Dividing each cost by what the defect costs on a typical map gave 37%.
  Blending the two profiles lowered agreement steadily as the measured share grew: 52%
  at 0%, 51% at 20%, 47% at 50%. In a simulated hand, too little prediction costs a lot on
  every map with moving targets, so the measured profile puts "following a strafe" on top of
  almost every map. That is not how a player thinks about what a map trains.
- What the simulation does measure well is geometry: the size of each map's moves, so which
  part of the arm it takes at a given sensitivity (`map_sizes.json`, ADR 0020).

`backend/evals/humanbot/punish_agreement.py` reproduces the comparison.

## Decision

1. **Findings → defects → techniques** (`backend/lakaim/handmaps.py`). Each finding of the
   body read points to the defects it stands for:
   - a part of the arm that goes past, going past, stopping short, many fixes, the weak part;
   - slow reaction, clicking early or late;
   - behind or ahead in tracking, late turns, losing the head on strafes;
   - a shaky stop and tense-grip or loose-click hints;
   - a match's technique gaps (gap ≥ 0.5, confidence not low).

   Each defect then points to the technique that fixes it, for example going past to
   braking, trailing to following a strafe and smooth tracking, hesitating to shot timing.
2. **The ranking.**
   - **Body part first.** Maps whose typical move, at the player's sensitivity, falls on the
     failing part of the arm come first.
   - **Technique next.** Maps are ordered by how much they train the player's techniques:
     their technique profile, weighted, with a bonus for the map's own top 3. The simulated
     "what it costs here" profile counts for 20%; at that share it barely changed agreement
     with the owner (51% against 52%).
   - **Filters.** A map must rate ≥ 2/3 on the technique. Maps the engine cannot run well
     enough (`playable: false`) and maps where the player walks are skipped. At most two maps
     per subcategory.
3. **Where it shows.**
   - The tool `maps_for_my_hand`, for the coach and the generator. The rules tell the coach to
     prefer these picks and to say what each map trains, which error it fixes and why it fits
     the hand.
   - `train_maps` in every new session and match.
   - The "Maps that train this" list with Play buttons on the body card.

## Consequences

- Recommendations now follow the hand: "big moves go past the target" brings wide-flick maps
  that train braking on arm-sized moves at the player's sens; "trails behind" brings smooth
  tracking maps; "hesitates" brings shot-timing maps; "the fingers fail" brings
  micro-adjustment maps at finger scale.
- The quality of "what a map trains" is still the LLM profile's, which matches the owner on 53%.
  Better labels from the owner, more maps labeled blind, are the cheapest way to improve it.
  The simulated profile stays as a weak, physical tie-break.
- Rebuilding the simulated profile takes about 1.5 h. The config is in
  `backend/evals/humanbot/configs/punish.json`.
