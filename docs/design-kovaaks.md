# KovaaK's pack in the trainer

Status: **deployed** on 2026-11-24 (commit `7f5b4e6`), to the Sprite `lakaim-joao` and the Machine
`lakaim.fly.dev`; checked in the local browser and over HTTP on the public site.

The owner brought the "KVK Settings 2025" pack (a `.zip` of KovaaK's settings)
and asked for its visuals, crosshairs and sounds in Lakaim.

## What went into the site

| Piece | Where | How many |
|---|---|---|
| Sounds (`.ogg` and `.wav`) | `web/public/kvk/sounds/` | 480 |
| Crosshairs (`.png`) | `web/public/kvk/crosshairs/` | 73 |
| Themes, compiled | `web/public/kvk/themes.json` | 138 |
| Lists and the author's settings | `web/public/kvk/manifest.json` | — |

It's ~11 MB, served at `/kvk` (`server.py` mounts the folder when it exists in
`dist`). They're only downloaded on demand:
- the manifest and the themes, when the tab opens;
- each crosshair and each sound, when it's chosen;
- the session sound, decoded on the click that locks the mouse, during the
  countdown.

**Owner's decision: embed everything in the site.** The alternative was
importing the `.zip` in each person's browser. The pack has sounds ripped from
games (Quake 3, Overwatch, CS), anime voices and crosshairs with characters,
and the risk of publishing that on a public site was laid out before the
choice.

### How to regenerate

```powershell
# extract the .zip into a folder and:
cd web
node scripts/kvk-pack.mjs "<extracted folder>" public/kvk "KVK Settings 2025"
```

**What the script does:**
- only reads data and executes nothing from the pack;
- accepts JSON in UTF-8 or UTF-16;
- converts Unreal's (linear) tints to sRGB;
- drops the `.sfk` files (audio editor cache) and `mycrosshair.png~`;
- pulls the author's settings from `PrimaryUserSettings.json`.

The pack also includes `UI.json`, `Palette.ini` and `New Aimlab Themes.zip`.
Those are for the KovaaK's and Aim Lab HUDs and don't apply to Lakaim.

## How Lakaim uses it

**"KovaaK's" tab** (`web/src/screens/KvkPanel.tsx`):
- **"Apply the pack's settings":**
  - applies the `clover-alternate` theme, the `saya_kick_deeper` kill sound,
    the `Bell5` spawn sound and turns off the miss sound (the author's miss
    volume is 0);
  - the author's sens and FOV (42 cm/360, 800 DPI, FOV 103) only come in with
    a separate checkbox ticked, because Lakaim measures the player's own arm.
- **Theme:** 138 themes with search. Each one shows as a swatch of the wall,
  the floor and the target color.
- **Crosshair:** the grid of 73 crosshairs and the scale (0.25× to 3×). The
  crosshair is drawn at its native size in screen pixels, centered, as in
  KovaaK's. The 8 images at 1920×1080 are full-screen overlays.
- **Sounds:** four kinds (kill, spawn, miss and tick) and a list of all 480
  with search. Clicking plays the sound and assigns it to the selected kind.

**From the KovaaK's theme to Lakaim's look** (`trainer/kvk.ts`, `themeAppearance`):
- **Surfaces:** KovaaK's tints textured materials. Without the textures, each
  material becomes an approximate base color (marble, brick, wood, concrete,
  grate…) multiplied by the tint and with a bit of light (`fullBright`).
  Tiled materials get the grid lines.
- **Room:** the front wall, the floor, the ceiling and the sides have solid
  colors (`floorColor`, `ceilColor`, `sideColor`, optional in `Appearance`).
- **Target:** the enemy's body color. With the crosshair on it, the color only
  changes if the theme changes color on look-at (`changeEnemyColorOnLookAt`)
  or on hit.

**Sounds** (`trainer/sound.ts`):
- A pack sound is `kvk:<file>` in `kill`, `spawn`, `missSound` and
  `tickSound`, and the old defaults still work.
- If the sound hasn't decoded yet, or the browser can't play Ogg, the kill
  falls back to the synthesized click: there's never a silent kill.
- The spawn sound plays when a target with a new id appears (`engine.ts`).

## Verified

- **In the browser**, on a local server on port 8010:
  - all 480 sounds decode (`decodeAudioData`, including the `.wav` files and
    names with spaces) and the 73 crosshairs load;
  - the apply button saved the theme, the sounds and the crosshair in
    `localStorage`;
  - the session screen (before locking the mouse) shows the
    `clover-alternate` room and the `PopDot` crosshair;
  - no errors in the console.
- `npm run typecheck`, `npm run build` and the 146 backend tests pass.
- **Still missing the human test:** playing a session with the mouse locked
  and hearing the kill and spawn sounds, because the automated browser
  doesn't lock the mouse.
