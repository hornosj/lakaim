# Scenario generator from Valorant matches

Status: **working end to end** (2026-11-24), proven with a synthetic recording
and with the real recorder on this machine. The first real match (11/25)
yielded 0 duels; the cause and the fix are below. Still missing: a real match
with recorder 0.3.0 in borderless window mode.

## The flow

```
Valorant (borderless window)
   │  Raw Input 1000 Hz + screen via DXGI, on the same QPC clock
   ▼
lakaim-recorder.exe (recorder/, on the player's PC, http://127.0.0.1:47800)
   │  mouse.parquet + enemies.parquet (boxes of the outline color) + manifest
   │  the SITE drives it: record, stop, list, download
   ▼
site (lakaim.fly.dev) → Machine (forwarding) → Sprite
   │  recording.py: boxes → tracks → duels
   │  generator.py: duels + scoring → ScenarioSpec (validated)
   │  coach: reads the duels, picks the focus, generates and explains
   ▼
"Generated for you" → the browser engine runs the spec
```

## Decisions

- **Enemy by outline color, on the player's PC** (`recorder/crates/vision`).
  Valorant paints the outline in a fixed color (red, purple or yellow). The
  recorder scans the central 80% of the screen, merges the cells of that color
  into boxes and records only the boxes. No video leaves the PC. It's external
  observation (the same Desktop Duplication OBS uses), and the game process is
  not touched. It costs 0.49 ms per frame at 1080p.
- **Three filters against false enemies** (`recording.py`). Shape: taller than
  wide and smaller than 25% of the screen; the desktop's red stripes all got
  caught here. HUD: whatever stays still on screen while the camera turns.
  Persistence: at least 80 ms.
- **Tracks in world space**: the camera **interpolated at the frame's
  instant** plus the box's angle. Taking the nearest 1 ms sample invented side
  switches during flicks (bug found and fixed with a test).
- **Overshoot against the head at that instant**, up to 300 ms after reaching
  it. Against the initial position, following a strafing enemy turned into
  7.6° of "overshoot"; it was the agent that exposed this, by reporting the
  number.
- **The generated scenario adapts the target SIZE.** The harness showed that
  the real head (0.26° to 0.35°) with strafe is unplayable: the "good"
  simulated player hit 8%. The target starts at 3× the head and the staircase
  (the adaptive one) shrinks it every two hits. The result is the equilibrium
  radius, and the goal is the real head. Simulated players: beginner 0.99°,
  average 0.79°, good 0.59°, elite 0.42°, all with 71–75% success.
- **The LLM picks the focus; the numbers come from the duels.** The possible
  focuses are all, slow, first shot and overshoot. The rules applied are
  written into the scenario itself (`source.rules`) and are shown to the
  player.

## The first real match (2026-11-25): 0 duels

The recording `valorant_2026-11-25_12-04-53` (recorder 0.2.0, yellow, 303 s)
was 192 KB and had no boxes. The cause is in the data:

- `screen_stats.json`: **1341 frames in 4.3 s**. The last frame was at 4.7 s.
  The mouse kept going until 303 s, with clicks in every 10 s block.
- Screen luminance changes at ~3 s (switching from the site to the game) and
  capture ends right after.
- Valorant's `GameUserSettings.ini`: `PreferredFullscreenMode=0`, **exclusive
  fullscreen** (1 = borderless, 2 = windowed).
- The `screen.rs` loop did `break` on the first `DXGI_ERROR_ACCESS_LOST`.
  That error fires on every display-mode switch. Capture died silently and
  nothing reported it.

It wasn't the color or the filters: the yellow detector never saw a single
game frame.

What changed (recorder 0.3.0):

- **Duplication is reopened** after `ACCESS_LOST` (every 250 ms until it comes
  back). It follows the monitor of the foreground fullscreen window (the
  game), not "monitor 0". Time without screen goes into `screen_stats.json`
  (`lost_s`, `access_lost`, `reopens`, `last_error`, `outputs`).
- **Color census** (`hue_hist`): vivid-color pixels per 10° hue band, on one
  frame every 15. It calibrates the outline color without any video leaving
  the PC.
- **`sw`/`sh` per box** in `enemies.parquet`: the monitor can change midway.
- **Valorant's display mode** is read from `GameUserSettings.ini` (file read
  only). `/status` returns it, and the site warns before recording. It also
  goes into the manifest (`game_window_mode`).
- **`/status` with live screen health** (`screen`: capturing, frames, boxes,
  seconds since the last frame, last error). The site warns mid-match.
- `recording.diagnose()` explains on the site, from most to least severe:
  - the screen stopped or had gaps;
  - no outline of the color was seen (the census separates "wrong color in the game" from "band needs tuning");
  - boxes without a person's shape;
  - no tracks;
  - few duels.

  `/generate` repeats the cause in the 422.
- The `.exe` comes out of the Dockerfile (`recorder` stage) and is served at
  `/download/lakaim-recorder.exe`. The repository is private, and a GitHub
  release asset would require a token.

### Why not send the VOD to the site for analysis

The owner suggested it. The recommendation is to **keep ADR 0004** (no video
leaves the PC), because the failure wasn't in the analysis and the VOD would
make precision worse:

| | Boxes (today) | VOD |
|---|---|---|
| Privacy | only rectangles | the whole match: nicknames, chat, on-screen notifications |
| Upload | ~200 KB to a few MB per match | 1080p60 at ~6 Mbps: ~1.3 GB in 30 min (9 min of upload at 20 Mbps) |
| Cost on the Sprite | ~0 (small parquet) | decoding and scanning ~100k frames per match, plus disk |
| Precision | raw frame on the mouse's QPC clock | H.264's 4:2:0 chroma blurs exactly the thin, colored outline; video time isn't QPC and needs alignment |
| In favor of the VOD | — | reprocess with another detector later, debug by looking at the image, read the kill feed |

If the color still fails with capture working, the next step is the color
census already recorded and, if that's not enough, **optional, local
samples** (a few crops saved on the PC, sent only if the player wants), not
the whole VOD.

## How to test without Valorant

- `lakaim.synth_recording` writes the same parquets as the recorder, with
  planted duels, a fixed HUD icon and the wide desktop stripe. It also
  reproduces the 11/25 failure (`screen_until_ms`, `app_version="0.2.0"`), the
  color with no outline (`enemies=False` + `stats_extra={"hue_hist": ...}`)
  and the per-box width. The tests `test_recording.py`, `test_generator.py`
  and `test_recordings_api.py` require recovering what was planted.
- `npm run harness -- --spec <file>` (or `node … --spec`) puts the simulated
  players to play a generated scenario.
- The recorder builds in Docker (`recorder/docker-test.ps1`, the `vision`
  tests on Linux; `-Exe` builds the Windows `.exe` with MinGW), because this
  PC has no MSVC linker.
- `LAKAIM_SCREEN_DROP_EVERY_S=3` makes the recorder drop duplication every
  3 s, through the same path as `ACCESS_LOST`. Proven on 11/25: 3 drops,
  3 reopens, 0.25 s without screen.
- `.claude/launch.json` has two test configurations:
  - `lakaim-gravador-teste`: backend on 8020, no access code, with data in `%TEMP%\lakaim-teste\data`;
  - `lakaim-recorder-teste`: recordings in `%TEMP%\lakaim-teste\sessions`, accepting the 8020 origin.

## What's missing

- A real match with recorder 0.3.0, **in borderless window mode**, to
  calibrate the color (the HSV bands are approximate; the recording's
  `hue_hist` tells whether yellow falls in the 48° to 66° band) and the shape
  thresholds. It also remains to be seen whether exclusive fullscreen
  delivers frames after reopening.
- The mouse in the 11/25 match came in at ~125 Hz (median interval of 8.0 ms
  between movements, average |dx| of 42 counts). The mouse may be set to
  125 Hz, or Windows may be batching Raw Input for a background app. Check in
  the mouse software before blaming the recorder.
- Read the kill feed (who won the duel); today `likely_kill` is a proxy.
- Sign the binary (today SmartScreen warns; the site explains "Run anyway").
- Run the harness as an agent tool on the Sprite, so it validates the
  scenario before publishing.
