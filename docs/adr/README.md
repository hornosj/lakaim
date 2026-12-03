# Architecture decisions (ADRs)

Each ADR records one decision: the context, what was decided, why, and what it
costs. An ADR is not edited to change one's mind. Instead, a new one is written
to supersede it, and the old one is marked "superseded by NNNN". The format
comes from [aimscope](https://github.com/hornosj/aimscope/tree/main/docs/adr),
which Lakaim evolved from.

| # | Decision | Status |
|---|---|---|
| [0001](0001-agent-on-sprite-machine-only-forwards.md) | The agent lives on a Sprite; the public Machine only serves the site and forwards | accepted |
| [0002](0002-coach-own-tool-loop.md) | The coach is its own tool loop, and every number comes from a tool | accepted |
| [0003](0003-measure-mechanism-against-real-target.md) | Measure the mechanism of movement against the real target, in the browser | accepted |
| [0004](0004-matches-recorded-on-pc-driven-by-site.md) | Valorant matches recorded on the PC, driven by the site | accepted; still needs calibration with a real match |
| [0005](0005-scenarios-as-parametric-spec.md) | Every scenario is a parametric spec run by the same engine | accepted |
| [0006](0006-one-coach-per-player-one-sprite.md) | One coach per player: personal code and separate folders on a single Sprite | accepted |
| [0007](0007-provisional-ruler-and-derived-gamification.md) | Provisional ruler from the benches, a single Score and gamification derived from sessions | accepted; provisional ruler |
| [0008](0008-fullscreen-room-and-two-keys-per-action.md) | Room around the targets, fullscreen on the opening click and two keys per action | accepted; needs a human test |
| [0009](0009-distilled-language-in-prompt-knowledge-via-tools.md) | The coach's language is distilled into the prompt; map knowledge comes through a tool | accepted; with evals |
| [0010](0010-kovaaks-names-and-models.md) | KovaaK's names in the catalog, Sonnet 5.5 in the coach (analysis and generation) and playlist maps as knowledge | accepted |
| [0011](0011-kovaaks-maps-playable-by-approximation.md) | KovaaK's maps run on the site by approximation, and the coach creates variations as recipes | accepted |
| [0012](0012-moving-cache-and-lean-outputs-in-coach.md) | Moving cache in the coach loop, chat history in a stable window and lean tool outputs | accepted; not published |
| [0013](0013-demo-account-without-credentials.md) | A visitor without a code enters a shared, empty demo account | accepted |
| [0014](0014-duels-are-enemies-you-reacted-to.md) | A duel is an enemy you reacted to; detection is calibrated on labeled frames | accepted; not published |
| [0015](0015-kovaaks-maps-from-their-sce.md) | KovaaK's maps run from their own file (.sce, Steam Workshop), not from a classification | accepted; not published |
| [0016](0016-train-the-missing-technique-not-the-game.md) | Train the missing technique, not a copy of the game: technique measures per duel, gaps and (planned) a composer | accepted; steps 1–5 in the code |
| [0017](0017-an-account-per-browser-for-visitors.md) | An account of its own per browser for visitors without a code (the demo account becomes the fallback) | accepted; not published |
| [0018](0018-scenes-with-humanoid-agents-and-research-backed-variety.md) | Scenes with humanoid agents (walls, windows, crates, wide swings, jiggles), the player's level and bottleneck, variety enforced in code and research as knowledge; the player's own Valorant crosshair | accepted; published |
| [0019](0019-the-generator-draws-its-scenes-and-difficulty-adapts.md) | The generator draws its scenes (structures + groups, drafts and previews); layouts are generators; difficulty starts from the deathmatch, adapts bot by bot and is gated for beginners | accepted; published |
| [0020](0020-the-coach-reads-the-body-and-talks-like-a-player.md) | The coach reads the body (body part by move size at the player's sens, reaction, tension hints, clicks), talks in plain words with no degrees, picks maps by body part, and shows "since last time" | accepted; local branch, not published |
| [0021](0021-maps-chosen-by-what-they-punish-measured.md) | Maps are chosen for the technique behind the player's errors, on the part of the arm that fails at their sens (`maps_for_my_hand`); a simulated "what it costs" profile was measured for all 735 maps and agreed less with the owner (37% vs 53%), so it only breaks ties | accepted; published from `technique-research` (PR #1) |
| [0022](0022-the-routine-reads-every-match-together.md) | The routine reads every match together: a dossier pools the technique gaps and the hand across the latest matches ("in 4 of 5 matches"), and a planner builds a few days of maps, one generated drill, a check map and the next recorded deathmatch; matches are tagged by mode and sent in batch | accepted; branch `technique-research` (PR #1) |
| [0023](0023-the-player-over-time-and-a-coach-that-acts.md) | The player over time (errors per match by date, then vs now, KovaaK's runs read from KovaaK's own stats files), the routine's life (started, finished, evaluated against the matches it came from), Valorant-fit and clicking rules for maps, and a side coach on every page that acts (edits and rebuilds routines, evaluates them, ingests and names recordings) | accepted; branch `technique-research` (PR #1) |

The project's current state and timeline are in [../current-state.md](../current-state.md).
