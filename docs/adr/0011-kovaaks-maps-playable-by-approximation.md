# 0011 — KovaaK's maps run on the site by approximation, and the coach creates variations as recipes

Date: 2026-11-25 · Status: accepted; the approximation is now only the fallback for maps without a .sce ([ADR 0015](0015-kovaaks-maps-from-their-sce.md))

## Context

The 749 maps from the owner's playlists ([ADR 0010](0010-kovaaks-names-and-models.md))
only existed as coach cards, outside the default search. The owner felt they
were "hidden" and asked for two things: to be able to **play them** and to use
them as a **base for creating other** maps.

Each map's `.sce` file is not public. What exists is each one's
classification: category and subcategory, size, movement and number of
targets, difficulty and the weaknesses it addresses.

## Decision

1. **A Maps tab on the site** (`web/src/screens/MapsPanel.tsx`), with the 749
   maps, search and filters by category, weakness, level and playlist. The
   default order is "in most playlists".
   - The maps come from `GET /api/kovaaks/maps`, gzipped (~500 KB becomes ~60 KB).
2. **Each map becomes a `ScenarioSpec`** in the browser (`web/src/trainer/kvkMaps.ts`).
   - The base is the most similar Lakaim family, at the level matching the difficulty. Expert is Advanced plus 15% speed and 15% smaller targets.
   - The conversion swaps in what the classification says: interaction from the category, radius from the size, movement borrowed from the family that has that movement, and number of targets (the name wins when it includes the count, as in "1w3ts").
   - Each swap becomes a written rule in `origin.rules`, which shows in the tab and in the result.
   - The tier is `kovaaks`. The family is the base's, so the session counts toward per-group quests, but **it doesn't go into energy or the Score** (the ruler only reads the catalog levels).
3. **"Open in KovaaK's"** uses the Steam link from the game's patch notes:
   `steam://run/824270/?action=jump-to-scenario;name=<name>`.
4. **Play button in the conversation:** when the coach's read or chat mentions a
   map (or a variation) by its exact name, "▶ Play <name>" appears. The prompt
   tells the coach that the maps run on the site, without calling them identical.
5. **Coach variations** (`create_map_variant`): the coach stores a **recipe**
   in `kvk_variants.jsonl`, in the player's folder. The recipe has the base map,
   the target and speed scales, the number of targets, the duration and the why.
   - The site builds the spec with the same conversion as the original map.
   - The ranges are validated in the backend.
   - The same recipe isn't repeated.
   - Tracking keeps a single target.

## Rationale

- **Conversion in TypeScript, next to the catalog:** the family parameters live
  in `catalog.ts`. Copying them to Python would create two sources that drift
  apart.
- **A recipe, not a finished spec, for variations:** the variation inherits any
  improvement to the conversion, and the coach adjusts what it understands
  (bigger, slower, fewer targets) without needing to know the engine's numbers.
- **Out of the Score:** it's an approximation built from an LLM classification.
  Putting it into the ruler would contaminate the skill measure.

## Consequences

- A map's score on Lakaim **is not comparable** with KovaaK's. The tab and the result say so.
- The engine has no player movement and no depth:
  - Movement Aiming becomes the family's clicking;
  - 3D becomes zigzag on the wall.
- Quality depends on the classification: 36 maps have low confidence, and the tab shows each one's confidence.
- Proof:
  - `npm run bot -- --kvk` converts the 749 with zero out-of-range values;
  - the bot played 3 maps from each subcategory, and the 33 sessions passed the Python analysis;
  - there are 6 new tests in `backend/tests/test_kvk_maps.py`.
