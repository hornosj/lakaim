# 0010 — KovaaK's names in the catalog, Sonnet 5.5 in the coach and playlist maps as knowledge

Date: 2026-11-24 · Status: accepted

## Context

The owner asked for three things:

1. **Names:** the catalog's own names ("Faísca", "Grade"…) meant nothing to
   people who train in KovaaK's. He wants the exact names of KovaaK's maps and
   categories.
2. **Models:** the analysis should run on **Sonnet 5.5**. Opus would be kept
   only for generating maps, but with a benchmark to decide which model stays
   for that part.
3. **Maps:** extract the maps from his online playlists, classify them in a new
   Lakaim schema and turn them into coach cards.

## Decision

1. **A catalog with the names and categories of the Voltaic S5 benchmark.**
   - The names came from the KovaaK's API itself (`benchmarks/player-progress-rank-benchmark`, ids 432/431/427).
   - Each Lakaim family takes the exact name of a scenario from its category at
     each level: VT Pasu, VT 1w4ts/1w3ts/1w2ts, VT Frogtagon, VT PGT,
     VT Aether, VT Raw Control, VT DotTS, VT FlyTS and VT Penta Bounce.
   - The categories are Dynamic, Static and Linear Clicking; Precise, Reactive
     and Control Tracking; Speed, Evasive and Stability Switching. The levels
     are Novice, Intermediate and Advanced.
   - **The internal ids (`faisca-novato`…) don't change:** sessions, ruler and
     path store data by them.
   - The screen says that the parameters belong to Lakaim's engine and that the
     score isn't comparable one-to-one with KovaaK's.
   - Two old references were wrong and were fixed: Evasive Switching is
     DriftTS/FlyTS (not AvasiveTS), and Reactive Tracking is Aether/Ground.
2. **Sonnet 5.5 for the analysis and also for map generation.**
   - Generation became a separate **generator agent** (`agent.generate_map`),
     with its own prompt and only the `get_duels` and `create_scenario` tools.
   - The analysis coach calls it through the `generate_scenario` tool. Each
     role's model is configurable: `LAKAIM_MODEL` for the analysis and
     `LAKAIM_GEN_MODEL` for generation.
   - **The benchmark** (`evals/gen_bench.py`, 6 synthetic matches × 3) tied the
     two models on generation:
     - right focus: 89% for both and, after fixing a case at the threshold,
       100% for both;
     - explanation: 3.6–3.8 out of 5 for both;
     - cost and time: Sonnet came out at $0.013 and 5.7 s per map, vs.
       $0.031 and 8.6 s for Opus.
   - With equal quality, **Sonnet stays**.
3. **Playlist maps as searchable knowledge.**
   - 749 maps from the 101 subscribed playlists, classified by Sonnet 5.5 with
     structured output into a closed-vocabulary schema
     ([design-kovaaks-maps](../design-kovaaks-maps.md)).
   - They become `kind="mapa"` (map) cards in `search_knowledge`. They stay out
     of the default search and come in via `kind="mapa"` or `weakness`.

## Consequences and costs

- **The analysis on Sonnet loses a bit of quality.** Over the 10 cases × 2,
  with the same judge:
  - right map: 94% vs. 100%;
  - map score: 4.22 vs. 4.39;
  - consulted the right card: 55% vs. 90%;
  - invented numbers: zero for both.
- **And it costs much less:** half the input tokens, half the price per token
  and 40% faster.
- **The weak spot is that Sonnet consults the cards less.** The prompt gained an
  explicit rule ("ALWAYS consult… with weakness=…"), measured in
  [design-models](../design-models.md).
- **A KovaaK's name on a Lakaim scenario may suggest score equivalence.** The
  screen and the prompt warn that there is none.
- **The map classification is inference,** from the name, the description and
  the tags, not from the `.sce` parameters. Each map carries its `confidence`.
