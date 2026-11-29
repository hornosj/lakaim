# Coach knowledge: cards and `search_knowledge`

Status: **in the code** since 2026-11-24, proven with a real before-and-after
reading. Deployed to the Sprite `lakaim-joao` on 2026-11-24.

This is step 2 of the "RAG" stage ([ADR 0009](adr/0009-distilled-language-in-prompt-knowledge-via-tools.md)).
Step 1, the language playbook, is in [design-playbook](design-playbook.md).

## Division of roles

| Who | Says what | Where it comes from |
|---|---|---|
| Player's numbers | **what** is wrong | the measurement tools (ADR 0002) |
| Cards | **how** to train: scenario, hand cue, measure to check, how to run the training | `search_knowledge` |
| Agent | combines both and shows both | the prompt (`prompts.py`, "Data and knowledge") |

When the two disagree, the number wins on diagnosis and the card wins on
method, adjusted to the player. The scenario tier comes from the track or the
history, not from the card.

## The cards (`backend/lakaim/coach/cards.json`)

There are 37 cards, of three kinds:

- **13 `cenario` (scenario) cards:**
  - the 9 catalog families, with their KovaaK's equivalents;
  - the diagnostic Flick and Tracking;
  - adaptive Faísca;
  - the scenarios generated from matches.
- **15 `fraqueza` (weakness) cards:**
  - the signal in the measures;
  - the likely cause;
  - the hand cue, focused on the effect;
  - `recommend`: the scenarios, each with its reason;
  - `check`: the measure that should move.
- **9 `metodo` (method) cards:** moving up or down a tier, challenge point, a
  test is not training, plateau, rest and pain, the day's session, variety,
  sensitivity and transfer to the game.

Each card has `id`, `kind`, `title`, `families`, `measures`, `tags`, `body`,
`sources` (keys into the `sources` registry at the top of the file),
`confidence` (`alta`, `media` or `baixa`: high, medium, low) and `updated`.
Scenario cards also have `progress` and `kovaaks`; weakness cards, `recommend`
and `check`.

**Content rules:**
- The card describes the scenario's behavior, not the exact parameters
  (radius, speed). That way it doesn't go stale when the catalog changes.
- `tags` carries the community's terms (overflick, micro-adjustment, crosshair
  placement), so the search matches the way the player talks.
- The thresholds cited (200–250 ms reaction is normal, direction below 10°,
  realignment lost above 350 ms) are the same as in the prompt. The cards
  don't create new thresholds.
- The text is rewritten from the sources, never copied.

### How to add a card
1. Add the card to `cards.json`. If the source is new, register it in
   `sources`.
2. Run `backend/.venv/Scripts/python -m pytest -q tests/test_knowledge.py`.
   The tests check that:
   - ids are unique;
   - every source exists in the registry;
   - the families and the scenarios in `recommend` exist;
   - every measure cited exists in some analysis.
3. If the card answers a typical question, add the (question, expected card)
   pair to `test_search_puts_the_right_card_first`.

## The search (`backend/lakaim/coach/knowledge.py`)

The corpus is small, so the search is **in-memory BM25** and uses no vectors:

- **Normalization:** accents folded ("Relâmpago" = "relampago"), `_` becomes a
  space, and there is a short stopword list.
- **Stem:** the first 6 characters of each word; "correção" and "correções"
  both become "correc".
- **Field weights:** title, tags and measures weigh 3; families and KovaaK's
  equivalents, 2; the body, 1.
- **A measure by its exact name** (e.g. `reversal_lag_ms`) gets a boost.
- **Filters:** `kind`, `family` and `measure`. With no question, only a
  filter, weaknesses come first.
- **Return:** up to 6 cards, with sources resolved to title and link. With no
  match, it returns an empty list and a note.

The fixed test has 14 questions, phrased the way the player talks ("overflick
on long targets", "I'm stuck", "is my sens wrong?", "PGT equivalent"). All of
them put the right card first. Hybrid search only comes in if the evals show
this isn't enough.

## Proof: real reading before and after (2026-11-24)

**How it was done**
- Same model, the owner's real session `20261124-153201-1e8b58` and a copy of
  the data.
- "Before" is `HEAD` `e5a265f` (with playbook, without the tool); "after" has
  the cards.

**Session reading**
- The new version called `search_knowledge` and `get_progress`.
- The anticipation card points to Grade, but the player is already at Celestial
  on it. The coach said so and swapped it for Faísca novice, the first of the
  track and still pending in the assessment: that's the rule "the card wins on
  method, adjusted to the player".
- The old version prescribed Grade without looking at energy.
- The new one also repeated the card's warning: "it's normal for reaction time
  to go up a bit at first".

**Chat** ("which map do I play to improve my tracking? feels like I'm shaking")
- Both versions recommended Fio novice.
- The new one followed the smoothness card: first the body cue ("loosen your
  grip, relax your shoulder"), then the focus on the effect ("continuous
  movement").
- The measures to check also came from the card: average error goes down,
  time on target goes up.

## Next steps

1. **Evals:**
   - The harness's simulated players become profiles with a known weakness.
   - Each case states the expected card and scenario.
   - A judge with a rubric scores the right map, clarity, the playbook's tone
     and the absence of made-up numbers.
2. **Broaden the curation:** more coach sources and KovaaK's equivalents per
   tier. Each new source comes in with a date and a confidence.
3. **Hybrid search**, only if the evals call for it.
