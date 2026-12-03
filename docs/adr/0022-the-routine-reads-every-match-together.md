# 0022 — The routine reads every match together

Date: 2026-12-01 · Status: accepted; on the branch `technique-research` (PR #1)

## Context

The owner asked for the "ingest" the technique research was for: read whole matches and many
deathmatches, and when there is enough data, build the player a ROUTINE, not just one map, mixing
existing maps and maps the agent generates for the player's technique.

Until now every reading was one match: the generator built a drill from one recording, and
"maps for my hand" read one session or match. One 5-minute deathmatch is a small sample of the
hand. In the owner's match of 2026-12-01 the arm made 8 moves, so "8 of 8 needed a fix" was a hint.
The research (E3, `docs/research/technique-biomechanics.md`) measured that reading a player
against their own history doubles how often the right weakness is found (23% → 44% top-1).

The owner also floated reading a Valorant replay at 8× speed. It is not done, because a replay has
no mouse input: the camera would have to be rebuilt from the video. At 8× a 60 fps capture also
gives 7.5 frames per game second, which is too few for flicks of 100–200 ms. Recording the
match live already gives the raw mouse at full rate (ADR 0004).

## Decision

1. **What was played** is kept with every recording:
   - deathmatch, team deathmatch, competitive, unrated, swiftplay or other;
   - it is picked when recording starts (saved in the recorder's notes as `mode=…`) or on the row;
   - it is stored in `meta.json`, and `POST /api/recordings/{id}/mode` changes it.
2. **Batch ingest.** The Recorder tab:
   - marks the recordings already in the account;
   - sends all the new ones at once (upload and processing, no scenario);
   - never uploads the same match twice. Building a scenario reuses the processed recording.
3. **The dossier** (`backend/lakaim/dossier.py`, tool `get_player_dossier`, `GET /api/dossier`)
   covers the latest 10 matches, each local match counted once.
   - **Technique gaps** are pooled with a weight per confidence. Each says in how many matches it
     showed up (`seen_in` of `of`, gap ≥ 0.5) and its trend, newer half against older half.
   - **The hand** is pooled move by move, in the same shape as one body read, so `handmaps` and
     the coach read it as they read one match. A part needs 12 pooled moves to be called the
     weakest.
   - **A tension hint** counts only when it came back in more than one match.
   - **Ready** means 3 matches and 150 duels. Before that the dossier says what is missing.
4. **The routine** (`backend/lakaim/routine.py`, the routine agent `agent.build_routine`,
   `POST /api/routine`, the Routine tab) has 1–4 days of 8–45 minutes each.
   - **Blocks:** a warm-up, technique blocks, one drill the generator makes for the routine's
     main technique and failing part, and a game block (the next deathmatch, with one cue, recorded).
   - **Technique blocks** come from `maps_for_my_hand(all_matches=true)`, i.e. the dossier.
   - **One check map**, the same every time, shows whether the routine works.
   - **The checks:** `routine.check` rejects a map outside the catalog, one the site cannot run, a
     map where the player walks, a drill that was never generated, and minutes out of range. The
     agent fixes the problem and tries again.
   - **The explanation** is in plain words, with no degrees; the `plain` guard of ADR 0020 applies.

## Consequences

- **The owner's 9 matches read together (660 duels)** say things one match did not:
  - shot timing, height and braking show up in 7–8 of 9 matches;
  - the arm is the weakest part across 48 moves, with 8% clean;
  - the flick habit is stopping short (54%) more than going past (39%). The latest match alone
    said "going past".
- **The routine closes a loop:** train → record a deathmatch → a new dossier → a new routine. The
  trend per technique is the honest "is it working".
- **A routine costs one planner run plus one generator run.**
- **Not done yet:**
  - automatic start/stop and mode from the game (the Riot client's local state);
  - checking a routine's results against its check map automatically;
  - progress per routine on the Train tab.

## Addendum (2026-12-02): two routines from the recordings the player picks

The owner asked for two routines side by side and for picking the recordings by hand.

- **Picking:** the Routine tab lists the processed recordings with a checkbox (the latest 10
  ticked by default; All / Latest 10 / None). The dossier on screen follows the ticks
  (`GET /api/dossier?ids=a,b`). A picked set is the player's call: one processed match is enough,
  and `thin` (fewer than 3 matches or 150 duels) makes the planner say the routine is a first guess.
- **"Make routine" builds two** (`POST /api/routine {request, recordings}`), in parallel, with the
  same `pair` id:
  - `kovaaks`: only real KovaaK's maps. `routine.check` rejects drill blocks, and the planner does
    not get `generate_scenario`. It can be done entirely inside KovaaK's.
  - `mixed`: KovaaK's maps plus 1–2 drills generated from the picked recordings. At least one drill
    block is required, and at most 2 different drills.
- **Scope:** `routine.SCOPE` (a context variable set by `agent.build_routine` in its own thread)
  makes `get_player_dossier`, `maps_for_my_hand(all_matches)`, `list_recordings`,
  `generate_scenario` and `save_routine` read only the picked recordings and the variant being
  built, so the two runs never mix.
- `GET /api/routine` returns `routines: {kovaaks, mixed}` (the latest pair); routines from before
  this addendum read as `mixed`.
- **Cost:** two planner runs plus one or two generator runs per click.
