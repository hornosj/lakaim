# 0004 — Valorant matches recorded on the player's PC, driven by the site

Date: 2026-11-24 · Status: accepted (calibration with a real match still pending)

## Context

The user wants scenarios that come from the real game: "based on the valorant
VODs and on the score itself", with "direct interaction with the Rust
recorder". The browser can't read the mouse outside its tab or see the game's
screen. aimscope already had a Rust recorder for Raw Input at 1000 Hz with a QPC
clock.

## Decision

1. **`lakaim-recorder.exe`** (`recorder/`, a workspace with the crates `vision`,
   `session`, `capture`, `cli` and `agent`):
   - records Raw Input and the screen via DXGI Desktop Duplication, on the **same QPC clock**;
   - is an external observer, like OBS: the game process is not touched.
2. **Enemies are found by outline color** (red, purple or yellow), **on the PC
   itself** (`crates/vision`, 0.49 ms per frame at 1080p).
   - Only the boxes go to disk (`enemies.parquet`). **No video leaves the PC.**
3. **The site drives the recorder** through a local HTTP API (`tiny_http` on `127.0.0.1:47800`):
   - accepts only the allowed origins;
   - answers the Private Network Access preflight;
   - the site starts, stops, lists and uploads the recording to the Sprite.
4. On the Sprite (`backend/lakaim/recording.py`), the boxes become **tracks in
   world space** and then **duels**:
   - the camera is interpolated at the frame's instant;
   - three filters block false enemies: shape, static HUD and persistence of at least 80 ms;
   - overshoot is measured against the head at that instant.
5. **Builds** via Docker: tests on Linux and a MinGW cross-compile for the
   `.exe`. This machine doesn't have the MSVC linker.

## Rationale

- Only the PC sees the game. Detecting there and sending only boxes solves
  bandwidth and privacy at once.
- The local API keeps the recorder headless. The site is the only screen the
  player uses.

## Consequences

- Detection depends on the outline color configured in the game and on
  borderless window mode. **It has not been calibrated with a real match
  yet**: only with a synthetic recording and with the real recorder on this
  machine.
- The kill feed is not read. The "likely kill" is a proxy: the enemy disappears
  right after a shot on it.
- Distributing the `.exe` (GitHub release) is still pending.

## Revision of 2026-11-25: the first real match

The match gave 0 duels because recorder 0.2.0's screen capture stopped at
4.7 s of 303 s. Valorant was in exclusive fullscreen, and the recorder gave up
on the first `DXGI_ERROR_ACCESS_LOST`. The decision still stands:

- Recorder 0.3.0 reopens the capture and follows the game's monitor. It
  measures the time without a screen, runs a color census (no video) and reads
  the display mode from Valorant's local settings.
- The site explains the cause when there are 0 duels and serves the `.exe`
  (`/download/lakaim-recorder.exe`, built in the Dockerfile). The repository is
  private, so the GitHub release doesn't work for the download.
- Sending the VOD to the site was evaluated and rejected: privacy, ~1 GB per
  match, cost on the Sprite and worse precision (4:2:0 chroma blurs the outline;
  the video isn't on the QPC clock). See [design-generator](../design-generator.md).
