# 0014 — A duel is an enemy you reacted to; detection is calibrated on labeled frames

Date: 2026-11-29 · Status: accepted; not published

## Context

The first borderless Valorant matches gave ~1,000 "duels" in 5–6 minutes of
deathmatch, with the first shot on the body in 3% of them. Any track of red
boxes that lasted 80 ms was a duel, and the only HUD filter was "still on screen
while the camera turns". The player said it plainly wasn't that many duels, and
there was no way to see what the detector saw.

Options:

- tune thresholds by watching the numbers (duel count, first shot on body);
- record video (VOD) and review it (rejected in
  [0004](0004-matches-recorded-on-pc-driven-by-site.md): privacy, size, the
  chroma of H.264 blurs the thin outline);
- save small debug frames with the detector's marks, label them by hand and
  score the pipeline against the labels.

## Decision

1. **Debug frames, opt-in, local** (recorder 0.3.1): every 2 s a 640×360 PNG with
   the color gate in magenta and the boxes in green; never uploaded. Named by the
   frame's QPC timestamp since 0.3.2.
2. **Ground truth and a scorer in the repo**: `backend/evals/detection/` (labels
   of 178 frames of a real deathmatch, `score.py` with per-stage losses and
   `--set` variants). Changes to `lakaim.recording` are judged by precision and
   recall against the labels, like the coach is judged by its evals.
3. **Valorant HUD zones and flooded frames** are cut before anything else, and
   pieces of one outline are joined per frame.
4. **Sightings**: a track that reappears within 600 ms and 6° continues the same
   enemy.
5. **A duel requires engagement**: the crosshair came within max(1°, half the
   body height) of the body during the 1.5 s window.
6. **Recorder 0.3.2 samples every column** so 1 px outlines of far enemies are
   seen at any alignment; the site asks for 0.3.2.

## Rationale

- On the labeled match, engagement took the duel boxes from 49–55% to 100% on an
  enemy (15/15), and the duel count from ~350 to 77, for 7 points of recall
  (43% → 36%), lost on enemies the player never aimed at.
- Scenery and the death cam can't be told from an enemy by color or shape, but
  the player's reaction tells them apart, and the generator's purpose is to train
  the reactions that happened.
- Labels exposed a bug no metric would have shown: the 0.3.1 debug images were
  121 ms off their boxes.

## Consequences

- Duel statistics are conditioned on engagement: an enemy that killed the player
  before any turn toward them is not counted. Documented in
  [design-detection](../design-detection.md).
- The HUD zones are Valorant-specific (`game == "valorant"`); another game needs
  its own zones and labels.
- 0.3.2's recall gain and the flooded-frame threshold under denser sampling are
  still to be measured on a new labeled match.
- Debug frames take ~55 MB per 6 minutes; they're off by default.
