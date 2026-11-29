# Enemy detection in recorded matches: calibration against labeled frames

How the match recorder's output (`enemies.parquet`: boxes of the outline color)
becomes duels, and how that pipeline was calibrated on 2026-11-29 against hand
labels of a real Valorant deathmatch. Decision record:
[ADR 0014](adr/0014-duels-are-enemies-you-reacted-to.md). Generator side:
[design-generator](design-generator.md).

## The problem

The first real matches recorded in borderless mode (Nov 29, recorder 0.3.0 and
0.3.1, Valorant deathmatch, ~5–6 min each) produced **956–1,115 "duels"**,
with the first shot on the body in 3% of them. The player's own read: "it
certainly wasn't 348 duels". Processing also took more than 2 minutes with no
feedback on screen.

Two causes outside detection were found and fixed first:

- **Wrong sensitivity in the manifest.** The match was recorded with
  0.33 @ 850 DPI from the site's settings; the real one is 0.175 @ 1600 DPI.
  The cm/360 is almost the same, but the analysis converts raw counts with the
  sens only (0.07 × sens °/count), so the camera seemed to turn 1.9× more than it
  did. The Recorder tab now says the sens and DPI must match the game's.
  Reprocessing with the right sens did **not** fix the duel count: the problem
  was the detection.
- **Quadratic track linking and a per-box Python loop**: the same match went
  from >2 min to <1 s (vectorized projection, linking only against tracks seen
  in the last 150 ms, vectorized reach search). Processing runs in the
  background with a progress bar (`POST/GET /api/recordings/{id}/process`).

## Method: look at what the detector sees, label it, score it

1. **Debug frames** (recorder 0.3.1+, opt-in "Save debug frames" in the
   Recorder tab, `recorder/crates/capture/src/debug.rs`): every 2 s a 640×360 PNG
   in the session's `debug/` folder, with the pixels that pass the color gate in
   magenta, the detector's boxes in green and the scanned area in gray. They stay
   on the PC. Since 0.3.2 each file is named by the frame's QPC timestamp, the
   clock of `enemies.parquet`; 0.3.1 named them by ms since the capture loop
   started, which is 121 ms before the first frame. Aligning them naively mismatched
   images and boxes by ~27 frames and made recall look like 30% instead of 50%.
2. **Ground truth**: the 178 debug frames of match `valorant_2026-11-29_20-10-52`
   (0.175 @ 1600 DPI, borderless, 5.9 min) were labeled by eye: every living
   enemy player model on screen (box, alive or dead), whether the scoreboard was
   open, and the non-enemy magenta inside the scanned area.
   → `backend/evals/detection/labels/valorant_2026-11-29_20-10-52.jsonl`.
   41 frames (23%) have a living enemy; 42 enemies in total, most of them far
   away (30–60 px wide at 1080p).
3. **Scorer**: `python -m evals.detection.score <session> [--stages] [--fp]
   [--set=CONST=value]` (`backend/evals/detection/score.py`). For each labeled
   frame it checks the boxes kept by the box filters and the boxes that belong to
   duels against the labels (a box counts when its center falls in the labeled box
   grown by 15% + 6 px). `--stages` says where each missed enemy was lost;
   `--set` tries a variant of any constant in `lakaim.recording` without editing
   the code.

## What the debug frames showed

The outline color itself is right: living enemies are magenta silhouettes. The
false positives were, in order of volume:

| Source | Where | How it is handled now |
|---|---|---|
| Kill feed (enemy names in red) | top right, inside the scanned area | fixed Valorant HUD zone |
| Minimap (enemies are red dots) | top left | fixed HUD zone |
| The player's red/pink weapon skin, knife and glove | bottom right | fixed HUD zone + the learned mask |
| Kill banner skull, "SINGLE/DOUBLE KILL", health bar | bottom center | fixed HUD zones |
| Scoreboard (Tab): enemy rows in red | center | "flooded frame": > 300 color cells outside the HUD zones |
| Death cam, respawn banner, combat report | anywhere | engagement rule (below) |
| Red scenery: paintings, window frames, signs, archery targets, floor trim | anywhere, fixed in the world | engagement rule |
| One enemy split into 2–3 boxes (head/torso apart from the legs; the two sides of a thin outline) | — | pieces of one outline are joined per frame |
| One enemy broken into many tracks (behind cover, outline flicker) | — | sightings: tracks rejoined |

The HUD zones are fractions of the screen (any resolution), taken from these
frames: `VALORANT_HUD` in `backend/lakaim/recording.py`. They only apply when
the manifest's game is `valorant`. The mask learned per match (screen spots lit
while the camera turns) stays as a second layer for other HUD layouts.

## The pipeline now (`lakaim.recording.extract`)

1. **Box filters** (`_filter_boxes`): Valorant HUD zones → flooded frames →
   outline pieces joined (`_merge_pieces`: stacked, or side by side with the same
   height) → shape (taller than wide, narrower than 25% of the screen) → learned
   static-HUD mask.
2. **World** (`_to_world`): every box in degrees, at the camera angle of its
   exact frame.
3. **Tracks** (`_link`): frame to frame within 3° (world) and 150 ms.
4. **Sightings** (`_sightings`): a track that starts up to 600 ms after another
   ended, within 6° of where it ended, continues it.
5. **Persistence and HUD check** (`_keep_track`): ≥ 80 ms; not still on screen
   while the camera turned > 4°.
6. **Engagement** (`_engaged`): the crosshair came within
   max(1°, half the body height) of the body's center during the 1.5 s window.
   A duel is an enemy the player reacted to. Scenery, the death cam and enemies
   that only crossed the edge of the screen are not.

## Results (match 20-10-52, 178 labeled frames, 42 living enemies)

| Pipeline | Duel boxes on an enemy (precision) | Enemies inside a duel (recall) | Duels in 5.9 min |
|---|---:|---:|---:|
| Before today (no HUD zones, no merge, no sightings, any track ≥ 80 ms) | — | — | 1,115 |
| HUD zones + flooded frames + merge + learned mask | 55% (18/33) | 43% | 339 |
| + sightings (no engagement) | 49% (18/37) | 43% | 353 |
| + engagement, no sightings | 100% (11/11) | 26% | 77 |
| **+ sightings + engagement (current)** | **100% (15/15)** | **36%** | **77** |
| engagement at 1.5° instead of 1° | 94% (15/16) | 36% | 86 |

The other match (19-27-28, 4.9 min, reprocessed at the real sens) went from 956
to 78 duels. Summary of the current pipeline on both:

| Match | Duels | Shot bursts | Reaction (median) | 1st shot on the body |
|---|---:|---:|---:|---:|
| 20-10-52 | 77 | 212 | 202 ms | 21% |
| 19-27-28 | 78 | 173 | 237 ms | 26% |

Recall is measured against **every** living enemy on screen, including tiny far
ones the player never aimed at, which are not duels by definition. The
engagement rule cost 7 points of recall (43% → 36%) and removed every false
duel box in the labels.

## Where enemies are still lost

`--stages` on the labeled match: of the 23 living enemies with no kept box, **20
had no box at all from the recorder**, all of them far (30–57 px wide at 1080p),
and 3 were cut by a box filter (one next to the open scoreboard, one showing only
its torso, wider than tall).

Cause, found in the detector: it sampled one pixel every 3 in both x and y on a
fixed grid. A far enemy's outline is ~1 px thick, and a vertical 1 px line is
either always or never on the sampled columns (2 times in 3, never). Recorder
0.3.2 samples **every column** (`stride_x: 1`, rows still every 3) and needs 3
color samples per 9 px cell instead of 2, so a 6 px spark still doesn't become a
box. The vision test `a_far_enemy_with_a_thin_outline_is_found_at_any_alignment`
failed on the old sampling (offset 1: no box) and passes now. Cost: 1.18 ms per
1080p frame (budget 4 ms). The top and bottom 1 px edges can still fall between
sampled rows, so the two sides of a far outline may come as two boxes; the
analysis joins them (side-by-side rule of `_merge_pieces`).

**Not yet measured on a real match**: 0.3.2's recall gain, and whether the
denser sampling changes how many cells a flooded frame has (`BUSY_FRAME_CELLS`
was set on 0.3.1 boxes). Next match: record with 0.3.2 and debug frames on,
label a sample and rerun the scorer.

## Known limits

- **Anticipation rate 35–44%**: the movement toward the enemy often starts less
  than 100 ms after the box appears. Part of it is the detector seeing far
  enemies late (the player saw them first), which 0.3.2 should reduce; the rest
  is pre-aiming and tracking, which are real.
- **The engagement rule biases duels toward enemies the player aimed at**: an
  enemy the player never turned to (and lost to) is not a duel. For the generator
  that is the intent: it trains reactions that happened.
- **Death cam**: the killer is outlined in red while the player is dead and the
  mouse doesn't move the camera. The engagement rule drops almost all of it, but
  the kinematics still assume the camera follows the mouse during that time.
- Labels are one person's reading of 1/3-size images, sampled every 2 s: good
  for precision and for where enemies are lost, not for counting sightings.

## How to repeat this

1. Run recorder 0.3.2+, check "Save debug frames" in the Recorder tab, set the
   real sens and DPI, record a deathmatch.
2. Label the frames in `%LOCALAPPDATA%\lakaim\sessions\<match>\debug` as JSON
   Lines (one object per image: `frame`, `enemies` with `x, y, w, h` on the
   640×360 image and `state`, `scoreboard`, `other`), saved as
   `backend/evals/detection/labels/<match>.jsonl`.
3. `cd backend; python -m evals.detection.score "%LOCALAPPDATA%\lakaim\sessions\<match>" --stages --fp`
