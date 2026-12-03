# Lakaim current state

Updated 2026-11-30 (`main` = `english` = production, commit `806277c`). A
Fly.io Hacksgiving 2026 project: an agent on a Sprite with the Anthropic
connector, built from Nov 23 to Nov 29, with a deadline of midnight PST on Nov 29.

The decisions and their reasons are in the [ADRs](adr/README.md). This file says
**what exists, what has been proven and what is missing**.

## Live

| Piece | Where | State |
|---|---|---|
| Public site | https://lakaim.fly.dev (Fly app `lakaim`, `gru`, sleeps without traffic) | live, forwarding mode |
| Agent and data | Sprite `lakaim-joao` (label `lakaim`), `lakaim` service on port 8080 | live, engine mode, coach through the gateway |
| Claude | Anthropic connector of the Sprites org, policy `sprite_labels: [lakaim]` | `claude-opus-5-5`, adaptive thinking, medium effort |
| Code | public repository [`hornosj/lakaim`](https://github.com/hornosj/lakaim), branch `main` (`english` is the same commit) | published to the Sprite and the Machine on 2026-11-30 |
| Players | the owner, personal guest codes, and an account of its own per browser for visitors without a code ([ADR 0017](adr/0017-an-account-per-browser-for-visitors.md)); the shared demo account is the fallback | the owner and two other people have played |
| Recorder | `lakaim-recorder.exe` 0.3.4, served at `/download/lakaim-recorder.exe` | full mouse rate (the Windows 125 Hz background throttle is bypassed), deletes recordings from the site |

Secrets: they only exist in the user variables on the owner's PC (`CLAUDE_API_KEY`,
`SPRITE_API_KEY`, `LAKAIM_ACCESS_CODE`) and in the Machine's
`LAKAIM_UPSTREAM_TOKEN` secret. The Sprite only receives the sha256 of the owner's code.

## What works and how it was proven

| Area | What it does | Proof |
|---|---|---|
| Browser trainer | raw Pointer Lock, 9 families × 3 levels, diagnostic Flick and Tracking, 5 themes, hitsounds | the owner's real session (81 kills, 1000 Hz, aligned clock: 81 of 81 clicks inside the target); bot (`npm run bot`) played the 27 scenarios |
| Analysis against the target | reaction, anticipation, direction, overshoot, corrections, tracking and switching | 116 tests with synthetic sessions of known properties |
| Coach | a read of each session, chat and durable memory, 10 tools | end to end on the Sprite (~10 s and ~$0.05 per read); picked the generator's focus from the numbers |
| Coach playbook | how to talk: one focus, cues about the effect rather than the muscle, a vocabulary bridge, hand tips per weakness ([design](design-playbook.md), [ADR 0009](adr/0009-distilled-language-in-prompt-knowledge-via-tools.md)) | real read before and after on the owner's session, run on the PC; published on the Sprite on Nov 24 |
| Coach knowledge | 37 curated cards (scenarios, weaknesses, methods) with source and date, a `search_knowledge` tool (in-memory BM25) and roles in the prompt: the data diagnoses, the card gives the method ([design](design-knowledge.md)) | 14 fixed questions with the right card ranked 1st; real read before and after (swapped Grade for Faísca on seeing the player at Celestial); published on the Sprite on Nov 24 (a smoke-test chat through the gateway used search_knowledge) |
| Coach evals | 10 cases with a planted weakness (`backend/evals/`), automatic checks (map, card, number without a source) and a judge with a rubric; compares with and without cards | round 2: right map 100% with cards vs. 89% without, map score 4.33 vs. 3.94, zero invented numbers, zero empty answers ([design](design-evals.md)) |
| Adaptive | Faísca with a 2-to-1 staircase; the result is the equilibrium | harness: TS and Python staircases identical trial by trial |
| Recorder and generator | `lakaim-recorder.exe` driven by the site, duels and a generated scenario with adaptive radius. Since Nov 29: debug frames (0.3.1), Valorant HUD zones, flooded frames, joined outline pieces, sightings and the engagement rule, calibrated on 178 labeled frames of a real deathmatch: duel boxes 100% on an enemy (15/15), 1,115 → 77 duels; recorder 0.3.2 samples every column for far enemies; processing <1 s in the background with a progress bar ([design-detection](design-detection.md), [ADR 0014](adr/0014-duels-are-enemies-you-reacted-to.md)). Since Nov 25 (0.3.0): reopens screen capture after `ACCESS_LOST`, follows the game's monitor, runs the color census and warns live; the site explains why there were 0 duels and serves the `.exe` at `/download/` ([design](design-generator.md)) | real recorder on this machine and a synthetic recording through the whole public path; real match from Nov 25 diagnosed (the screen stopped at 4.7 s of 303 s, Valorant in exclusive fullscreen); 0.3.0 proven on the desktop with simulated drops. Not published yet |
| Players | personal code, separate folders, owner panel, cap of 30 reads per day for guests | two players on the public site: full isolation, 401 after revoking |
| Gamification | assessment, Score and star, path, XP, streak, quests, achievements, league by improvement, stars on generated maps, KovaaK's anchor | tests for `game.py` and the routes; screens checked in the browser with harness data |
| Room and controls | 3D room the size of the target area, fullscreen when the scenario opens, 2 keys per action | room checked in the preview and in the arena; key capture checked |
| KovaaK's pack | KovaaK's tab: 138 themes, 73 crosshairs and 480 sounds from "KVK Settings 2025" at `/kvk`, plus the button that applies the author's settings ([design](design-kovaaks.md)) | 480 sounds decode and 73 crosshairs load in the browser; a session renders the theme and the crosshair as an image; published on Nov 24 (Sprite and Machine; /kvk returns 200 on lakaim.fly.dev) |
| KovaaK's names | the catalog uses the names and categories of the Voltaic S5 benchmark (VT Pasu Novice S5, Static Clicking…); internal ids unchanged ([ADR 0010](adr/0010-kovaaks-names-and-models.md)). Since Nov 25, `backend/lakaim/names.py` translates, at read time, the old ids and names (Faísca, Grade, Órbita…) in sessions, memory notes, chat history and cards before they reach the coach; the disk is not rewritten | names taken from the KovaaK's API; `test_names.py` (parity with `catalog.ts`); in the local data, 5 old names on disk and 0 in the tool output |
| Models | Sonnet 5.5 for the analysis and the map-generator agent (the coach delegates generation) ([design](design-models.md)) | generation benchmark: tie with Opus at 40% of the cost; analysis evals: Sonnet with the new prompt ties with Opus |
| Coach cost | moving cache breakpoint in the loop, chat history in a stable window, lean tool outputs, per-request cost in the log and the evals ([design](design-cost.md), [ADR 0012](adr/0012-moving-cache-and-lean-outputs-in-coach.md)) | evals before × after on Sonnet 5.5, with a warm cache: read $0.026 → 0.018 (−28%), chat with history −29%, map $0.014 → 0.009 (−34%); right map 100%, zero numbers without a source, map score 4.22 → 4.47. Not published yet |
| Playlist maps | 749 maps from the owner's 101 subscribed playlists, classified in Lakaim's schema and searchable by the coach (`kind="mapa"`, `weakness`) ([design](design-kovaaks-maps.md)) | a real chat recommended a playlist map by its exact name |
| Technique analysis | each duel says HOW the hand moved (start direction, landing past/short and its height, corrections, shot timing and speed relative to the head, strafe following) and the match gives a gap per technique on a fixed vocabulary of 13 ([design-techniques](design-techniques.md), [ADR 0016](adr/0016-train-the-missing-technique-not-the-game.md)) | three real matches of 2026-11-29: the same four gaps lead in all three; synthetic recordings with planted habits |
| Maps by technique | the 735 KovaaK's maps carry mechanics read from their `.sce` (code) and a technique profile 0–3 plus an ordered top 3 (Sonnet through the Claude Code subscription); "grip" means fluidity | owner's blind labels on 30 maps: on the 25 held out, top-3 agreement 53% (v1 41%, random 23%) |
| Composed drills | the generator agent reads the technique gaps and the reference maps and composes 1 to 3 phases (≤ 60 s) from 11 blocks; code computes the numbers and validates (transfer last, no repeats, novelty); the Recorder page's button goes through it | live run on a real match; the owner played a composed drill and preferred it; bot plays every phase; 226 tests |
| Phases in the engine | `ScenarioSpec.phases`, timed targets, spawn ring around the crosshair, accuracy-weighted score; analysis and coach per phase | bot sessions; Results shows a Phases table |
| Languages | the whole interface and the coach in English or Brazilian Portuguese (`x-lakaim-lang`) | checked on the site |
| Playable maps | Maps tab with the 749 maps (search and filters), each playable on the engine by approximation, with the rules in view and the link to open it in KovaaK's; Play button on maps the coach mentions; coach variations (`create_map_variant`) ([ADR 0011](adr/0011-kovaaks-maps-playable-by-approximation.md)) | bot: 749 converted with no out-of-range value, 33 played and analyzed; 154 tests; tab checked in the browser (desktop and phone). Not published yet |

## Scenes and variety (2026-11-30, published: `78ff79b`, Sprite and Machine; recorder 0.3.5 served)

[ADR 0018](adr/0018-scenes-with-humanoid-agents-and-research-backed-variety.md) and
[design-scenes](design-scenes.md): humanoid agents with walls, windows, crates,
pillars, platforms and corridors (wide swings, jiggles, ADAD, crouch spam, jumps,
ball frenzy) compiled to the .sce engine; the player's level and speed/precision
bottleneck; variety rules in the composer; research docs distilled into a
`drill_ideas` tool; the player's Valorant crosshair (profile code, or recorder
0.3.5 `GET /crosshair`). 245 tests; the bot plays every scene.

## The generator draws (2026-11-30, published)

[ADR 0019](adr/0019-the-generator-draws-its-scenes-and-difficulty-adapts.md): the agent draws
its scenes (structures with openings, crates, pillars, platforms; groups anchored at edges,
windows, behind cover, on platforms) with `propose_layouts` and `preview_scene`; layouts are
generators; each scene adapts bot by bot from a start set by the deathmatch level and the
last drills; a beginner gate; open tabs reload after a deploy.

## The body read and the plain-words coach (2026-12-01, local branch `technique-research`, not published)

[ADR 0020](adr/0020-the-coach-reads-the-body-and-talks-like-a-player.md), from the research in
[research/technique-biomechanics.md](research/technique-biomechanics.md):
- every session and match carries a body read (`backend/lakaim/body.py`): which part of the
  arm made the moves and where the aim broke, by each move's size on the pad at the player's sens;
  reaction; tension hints (to confirm with the player); clicks; tracking;
- the coach talks in counts, centimetres and seconds (no degrees), in one card: what I saw, your
  hand, what to do, how you'll know; `get_body_read`, `body_facts`, seven research cards;
- maps carry their move sizes (`coach/map_sizes.json`): searches say which body part a map trains at
  this player's sens;
- results and match panels lead with "How your hand played" and "Since last time"; the degree
  measures are folded away.
282 tests. Live checks on the API: a session read and a chat in the new voice.

Then [ADR 0021](adr/0021-maps-chosen-by-what-they-punish-measured.md): `maps_for_my_hand` turns the body read into
the technique behind each error and ranks the maps that train it, with moves on the part of the arm that fails at the
player's sens; sessions and matches carry `train_maps`, shown as "Maps that train this" with Play buttons. A simulated
profile of what each defect costs on each of the 735 maps (`coach/map_punish.json`) agreed less with the owner's blind
labels than the LLM technique profile (37% vs 53% hit@3), so it only breaks ties.

Research tools on the same branch: the human motor model (`web/scripts/humanbot/`), the
experiments (`backend/evals/humanbot/`), and the 52 research-only maps (`backend/kvk_maps/research/`).

## What's missing (by priority)

0. **Composer follow-ups** (ADR 0016): an eval of diversity across players with
   different gaps (the owner fears every drill comes out alike and without
   tracking), confirm in production that new guests are limited per visitor IP
   (the Machine forwards `Fly-Client-IP`), turn on the grip/tremor measures now
   that the recorder gets the full mouse rate, and translate the recording
   diagnosis messages and the catalog blurbs to Portuguese.
1. **Measure recorder 0.3.2 on a new labeled match**: record a deathmatch with
   debug frames on, label a sample and run `python -m evals.detection.score`. Its
   denser sampling should recover far enemies (20 of the 23 missed on Nov 29 had
   no box at all) and may need a new `BUSY_FRAME_CELLS`
   ([design-detection](design-detection.md)).
2. **Human test** of three things:
   - the full assessment with the mouse locked;
   - automatic fullscreen;
   - Ctrl as fire.
   Automated browsers refuse pointer lock and fullscreen ([ADR 0008](adr/0008-fullscreen-room-and-two-keys-per-action.md)).
4. **Recalibrate the ruler** once there are real players ([ADR 0007](adr/0007-provisional-ruler-and-derived-gamification.md)).
5. Hacksgiving submission material: short video and text.
6. **Coach clarity** (the evals' target): cite only the focus numbers in the
   praise. Measure with `python -m evals.run --repeat 2` ([design-evals](design-evals.md)).
7. After the hackathon:
   - kill feed (real kill instead of the proxy);
   - the harness as an agent tool;
   - one Sprite per player;
   - the shareable "before × after" card;
   - adaptive mode for the other 8 families.

## Known issues

- **A Sprite freezes its processes between requests** (found 2026-11-30). Work left
  in the background only moves while a request is active: an analysis that takes
  3.5 s looked hung (threads waiting, no CPU) or took minutes while the page polled.
  A background counter proved it: a 0.4 s step took 6.95 s and the log stopped until
  the next exec. The recording analysis now runs inside the request that asks for it,
  in a child process, with no time limit. The coach's read after a session still runs
  in a background thread and is woken by the page's polls: slower than it should be.
- **Harness with the current simulated players** (with prediction and tremor):
  in adaptive Faísca, beginner and intermediate overlap. For example, the
  beginner's seed 5 settles at 20.8°/s, above the worst intermediate (13.6°/s).
  The regression test uses the fixture recorded with the previous model and
  stays green for staircase parity. See [design-adaptive](design-adaptive.md).
- **Some tracking ruler curves** have a step between intermediate and good:
  there are only 4 points per curve.
- **The "likely kill" in matches** is a proxy: the enemy disappears right after
  a shot on it.
- **Old data mixed in**: the owner's folder held a guest's data before personal
  codes existed. It was moved to `lakaim-data/lixeira/` (trash) on the Sprite.

## How to publish

```powershell
.\sprite\deploy.ps1 -Sprite lakaim-joao -Connection <connector id> -OwnerName "<owner name>"
fly deploy --app lakaim --remote-only --ha=false
```

`deploy.ps1` builds the front end, packs what git knows about, wakes the Sprite,
uploads the package and recreates the service, keeping the venv and the data.

## Development timeline

Everything happened on 2026-11-24, in one long session with Claude Code.

| Step | Commit | What went in |
|---|---|---|
| 1. Plan | — | Hacksgiving requires an agent on a Sprite + a connector. Choice: a browser aim trainer as the demo, a Python agent with Claude, a Machine for the site. |
| 2. Trainer v0.1 | `375a5cc` | React/canvas with raw Pointer Lock; Python analysis against the real target, inheriting aimscope's kinematics; 12 tests. |
| 3. First real session | (in the same cycle) | Exposed three measurement errors: reaction (the hand still moving), anticipation (predictable spawn) and corrections (they were real, not noise). Became `trainer_version` 2 and 16 tests. |
| 4. Agent on the Sprite | `f63f2f0` | Anthropic connector, Sprite `lakaim-joao`, coach with tools and memory, public Machine in forwarding mode with an access code. |
| 5. Catalog and adaptive | `ec0adc9` | 9 original families mirroring Voltaic S5.5, appearance, hitsounds, a bot that plays everything (found the reversals bug), adaptive staircase in Faísca and the harness. |
| 6. Match generator | `ec0adc9` | Rust recorder with outline detection and a local API, duels, generator with adaptive radius and agent tools. The agent exposed a false 7.6° overshoot. |
| 7. Deploy | `66321d3` | Wake the Sprite before the upload. Whole public path tested. |
| 8. One coach per player | `b6afae8`, `6f37dd8` | A friend could see the owner's data: personal codes and separate folders; the admin routes leaked on the Machine (fixed and tested). |
| 9. Gamification | `43e4b92` | Assessment, Score and star, provisional ruler from the benches with a KovaaK's anchor, free path, habit and league by improvement. |
| 10. Room and controls | `bbeb2e4` | 3D room, fullscreen on the click that opens, 2 keys per action. |
| 11. Documentation | (this commit) | ADRs 0001–0008, this file and the corrected README. |

Misunderstandings that changed course, recorded so they aren't repeated:

- **"Adaptive scenarios" meant a generator built from matches.** The first
  version was a difficulty staircase. The staircase became a piece of the
  generator ([ADR 0005](adr/0005-scenarios-as-parametric-spec.md)).
- **"Clone the Voltaic maps" became an original catalog.** It mirrors the
  subcategories, without copying third-party scenarios.
