# Valorant reference for Lakaim

Research date: 2026-11-30. Riot publishes few hard numbers, so each value below is tagged:

- **[R]** Riot (patch notes, dev blog, support site)
- **[W]** community wiki (valorant.fandom.com, read through its MediaWiki API)
- **[C]** community tool, guide or measurement
- **[L]** checked on a local Windows install of VALORANT (Nov 2026)
- **[E]** our own estimate or calculation

Treat **[C]** and **[E]** values as starting points that should be calibrated before we rely on them.

---

## 1. Player model and hitboxes

### What is known

| Fact | Value | Tag |
|---|---|---|
| All agents share the same hitbox, whatever the model looks like | Riot design intent: "Changing hp or hitbox has significant impact on gameplay and we want agents to be chosen for their toolkits" | [R] via Dexerto (Classick AMA) |
| In-game agent height | "set to 1.96 meters" (wiki trivia, no source given) | [W], unverified |
| Units | VALORANT is an Unreal Engine game. Unreal's convention is 1 uu = 1 cm, and Riot and the wiki give speeds in m/s (for example knife 6.75 m/s). Riot has not published a mapping. | [E] |
| Head, body and leg hitbox dimensions | **Not published** by Riot, and no reliable datamine was found | — |

### Third-party estimates (ValTrainer, an open-source Godot trainer, 2026)

| Parameter | Value | Tag |
|---|---|---|
| Standing eye height = head hitbox centre | 1.65 m | [C] |
| Crouched eye height | 1.15 m (head drops about 0.5 m) | [C] |
| Standing / crouched collision height | 1.80 m / 1.20 m | [C] |
| Body radius | 0.34 m (Unreal's default capsule radius is also 34 cm) | [C] |
| Head hitbox radius | 0.14 m, so a 0.28 m diameter. Their website describes "~25 cm head-sized" targets. | [C] |

These conflict with the wiki's 1.96 m. **Lakaim should make every hitbox dimension a config value and calibrate it** with this method:

1. In the Range at 1920×1080, place a bot at a known distance.
2. Measure the head's width in pixels from a screenshot.
3. Compute `width_m = px × d / 763.6`. At 1080p with a 103° hFOV, the focal length is `960 / tan(51.5°) = 763.6 px`.

### Head size on screen

VALORANT's FOV is locked to 103° horizontal at 16:9 [C: mouse-sensitivity.com, Sportskeeda citing Classick], which gives a vertical FOV of about 70.53° [E]. The values below use `angle = 2·atan(w / 2d)` and `px@1080p = 763.6 · w / d` [E].

| Distance | 0.22 m head | 0.25 m head | 0.28 m head |
|---|---|---|---|
| 5 m | 2.52° / 33.6 px | 2.86° / 38.2 px | 3.21° / 42.8 px |
| 10 m | 1.26° / 16.8 px | 1.43° / 19.1 px | 1.60° / 21.4 px |
| 20 m | 0.63° / 8.4 px | 0.72° / 9.5 px | 0.80° / 10.7 px |
| 30 m | 0.42° / 5.6 px | 0.48° / 6.4 px | 0.54° / 7.1 px |
| 40 m | 0.32° / 4.2 px | 0.36° / 4.8 px | 0.40° / 5.3 px |

At 1440p, multiply px by 1.333. For comparison, the Vandal's first-shot spread is 0.25° standing and 0.21° crouched, and the Phantom's is 0.20° [W]. The wiki does not say whether these are radius or diameter values. Mouse yaw is 0.07° per count × sensitivity [C].

### Engagement distances

Riot publishes **no statistics** on engagement distance. The useful anchors are:

- **Range "Target Practice":** 5, 10, 20, 30 and 50 m [C: turbosmurfs].
- **Weapon breakpoints:** Phantom damage falls off at 20 m. Vandal damage is flat across the wiki's 0–50 m table [W].

Assumption **[E]**: most rifle duels happen at 5–30 m, so Lakaim's default distribution should put the most weight on 10–25 m.

### Damage

| Weapon | Range | Head | Body | Leg | Fire rate | Magazine | Tag |
|---|---|---|---|---|---|---|---|
| Vandal | 0–50 m | 160 | 40 | 34 | 9.75 rps | 25 | [W] |
| Phantom | 0–20 m | 156 | 39 | 33 | 11 rps | 30 | [W] |
| Phantom | 20–50 m | 140 | 35 | 29 | | | [W] |

- **Multipliers:** head ×4, legs ×0.85 [W]. The Phantom falloff bracket moved to 20 m in patch 9.10 [C].
- **Health:** full HP plus heavy shields = 150 [C]. A Vandal headshot kills at any range. A Phantom headshot beyond 20 m does not (140 < 150).

---

## 2. Movement

### Speeds

| Quantity | Value | Tag |
|---|---|---|
| Base run speed (knife) | 6.75 m/s | [W] Melee page |
| Run speed with a rifle (Vandal/Phantom) | 5.40 m/s (80%) | [W] |
| Run speed with the Classic | 5.73 m/s | [W] |
| Moving while ADS with a Vandal/Phantom | 76% → 4.104 m/s | [W] |
| Walk speed | **Not published.** Sources range from "about half" of run speed to 3.8 m/s. ValTrainer assumes 0.55 × run. | [C], unverified |
| Crouch-walk speed | **Not published.** ValTrainer assumes 0.45 × run. | [C], unverified |
| Accuracy deadzone | Shots are fully accurate at or below **27.5% of max speed**: 25% → 30% in 0.50, then 30% → 27.5% in 3.0. With a rifle that is 1.485 m/s. | [R]/[W] patch history |

### Stopping, acceleration and jumping

**Deceleration** (Riot dev Classick, Phantom, quoted second-hand by turbosmurfs) [R via C]:

| Stop method | To walk-level accuracy | To deadzone (old 25%) | To full accuracy |
|---|---|---|---|
| Counter-strafe | 0.055 s | 0.104 s | 0.160 s |
| Release keys | 0.065 s | 0.110 s | 0.170 s |

By these figures, counter-strafing saves only about 10 ms. ValTrainer frame-counted user clips at about 0.107 s (n=9) for a counter-strafe stop [C].

**Acceleration:** Riot gives no figure. ValTrainer frame-counted 0.27–0.39 s from standstill to full speed in the Range and models it as about 18 m/s² [C].

**Jump:** Riot gives no height figure.

- ValTrainer measured an air time of **0.71 ± 0.01 s** (n=10, Range) [C]. It assumes about a 0.90 m apex from Unreal's stock jump [C/E].
- Landing inaccuracy is binary: **+7° for 0.225 s** (patch 1.09) [W].

**Movement spread penalties, Vandal** [W]:

| State | Penalty |
|---|---|
| Crouched | +0.8° |
| Walking | +3° (global walk inaccuracy 2 → 3 in 9.10) |
| Running | +6° |
| Airborne | +10° |

Since patch 6.11, shots fired while moving land almost uniformly inside the spread cone [W]. Crouching multiplies spread by 0.85 [W].

### Peek and duel techniques

These are community definitions. Riot gives no numbers for any of them.

| Technique | Meaning | Numbers found |
|---|---|---|
| Counter-strafe | Tap the opposite strafe key to brake to the deadzone, then shoot | See the deceleration table |
| ADAD strafe | Alternate short strafes in a duel, stopping (counter-strafing) for each tap or burst | ValTrainer's project estimate: 0.16–0.45 s per direction. A 0.2–0.4 s tap moves about 0.4–1.4 m [C/E]. |
| Jiggle peek | Rapid in/out strafe at an angle's edge to bait a shot or gather information, without committing | 20–40 cm per strafe [C: aimfinder]. ValTrainer uses 0.10–0.16 s jiggles [C]. |
| Shoulder peek | Show only the shoulder or edge of the hitbox briefly to bait a shot, often an Operator shot | — |
| Wide swing | Swing far out from the wall at full speed, so the holder must flick and track instead of holding a tight pixel | — |
| Ferrari peek | Varies by source. Usually a very fast, wide peek at full speed that relies on peeker's advantage. Sometimes used for satchel peeks. | Definition uncertain [C] |
| Crouch spam | Crouching or uncrouching mid-spray to move the head hitbox. Crouching also gives ×0.85 spread [W]. Widely discouraged in guides. | — |

**Peeker's advantage:**

- About 141 ms baseline. Riot cut it by about 40 ms; at 144 FPS the total falls to about 71 ms [R].
- Servers run at 128 tick [R].
- Duels "often came down to 20-50ms" [R].

---

## 3. Crosshair

### Settings (in-game UI, profile JSON names in parentheses) [L][C]

- **General:**
  - Use Advanced Options (`bUseAdvancedOptions`)
  - Override all primary crosshairs with my primary crosshair (`bUseCustomCrosshairOnAllPrimary`)
  - ADS uses the primary crosshair (`bUsePrimaryCrosshairForADS`)
  - Up to 15 profiles (patch 5.04) [R/W]
- **Primary and ADS:**
  - Colour: preset (`color`) or custom 6-digit hex (`colorCustom`, `bUseCustomColor`; patch 5.04)
  - Outlines (`bHasOutline`, `outlineThickness`, `outlineOpacity`, `outlineColor`)
  - Center dot (`bDisplayCenterDot`, `centerDotSize`, `centerDotOpacity`)
  - Override firing error offset with crosshair offset (`bFixMinErrorAcrossWeapons`)
  - Fade crosshair with firing error (`bFadeCrosshairWithFiringError`)
  - Show spectated player's crosshair (`bShowSpectatedPlayerCrosshair`)
  - `bHideCrosshair`
- **Inner and outer lines:** each has
  - show (`bShowLines`), opacity, length (`lineLength`), vertical length (`lineLengthVertical`, unlocked by unlinking, `bAllowVertScaling`)
  - thickness, offset
  - movement error toggle and multiplier (`bShowMovementError`, `movementErrorScale`)
  - firing error toggle and multiplier (`bShowShootingError`, `firingErrorScale`)
  - `bShowMinError`
- **Sniper:** center dot show, colour or custom colour, size, opacity.
- **Also stored in the profile JSON:** a `focusMode` crosshair (a console/controller feature) and a profile-level **`bScaleToResolution`** flag. No patch note documents the latter; it was `false` on every profile we inspected [L].

### Profile code format

- A code is a `;`-separated list. The first token is the format version, always `0`.
- Then come optional general `key;value` pairs.
- Then sections `P` (primary), `A` (ADS) and `S` (sniper), each followed by `key;value` pairs.
- Keys starting with `0` are **inner lines** and keys starting with `1` are **outer lines**.
- **Only non-default values are written.** The code `0` alone is the default crosshair.

Sources:

- Lily Bergonzat's [Crosshair bot](https://github.com/LilyBergonzat/Crosshair) (`src/util/CrosshairUtil.ts`): key table, ranges and defaults.
- [genesy/crosshair-codes](https://github.com/genesy/crosshair-codes) (`codegenerator.ts`): defaults.
- [unkwsr/open-aim](https://github.com/unkwsr/open-aim) (`app/valorant-import.js`): JSON field ↔ key mapping.

Riot does not document the keys [C].

**General keys (before `P`):**

| Key | Meaning | Default |
|---|---|---|
| `p` | ADS uses the primary crosshair | 1 |
| `c` | Override all primary crosshairs with mine | 0 |
| `s` | Use advanced options | 0 |

**`P` and `A` section keys:**

| Key | Meaning | Range | Default |
|---|---|---|---|
| `c` | Colour preset: 0 White, 1 Green, 2 Yellow-Green, 3 Green-Yellow, 4 Yellow, 5 Cyan, 6 Pink, 7 Red, 8 Custom | 0–8 | 0 |
| `u` | Custom colour, `RRGGBBAA` hex (used when `c;8`) | hex | FFFFFFFF |
| `b` | Use custom colour flag (open-aim writes `c;8;b;1;u;…`) | 0/1 | 0 |
| `h` | Outlines on | 0/1 | 1 |
| `t` | Outline thickness | 1–6 | 1 |
| `o` | Outline opacity | 0–1 | 0.5 |
| `d` | Center dot on | 0/1 | 0 |
| `z` | Center dot thickness | 1–6 | 2 |
| `a` | Center dot opacity | 0–1 | 1 |
| `m` | Override firing-error offset with crosshair offset | 0/1 | 0 |
| `f` | Fade crosshair with firing error (P only) | 0/1 | 1 |
| `s` | Show spectated player's crosshair (P only) | 0/1 | 1 |

**Line keys** (prefix `0` = inner, `1` = outer):

| Suffix | Meaning | Inner range / default | Outer range / default |
|---|---|---|---|
| `b` | Show lines | 0/1, 1 | 0/1, 1 |
| `t` | Thickness | 0–10, 2 | 0–10, 2 |
| `l` | Length (horizontal when unlinked) | 0–20, 6 | 0–10, 2 |
| `v` | Vertical length (used when `g;1`) | 0–20, 6 | 0–10 or 0–20 (sources differ), 2 |
| `g` | Unlink vertical length | 0/1, 0 | 0/1, 0 |
| `o` | Offset (gap) | 0–20, 3 | 0–40, 10 |
| `a` | Opacity | 0–1, 0.8 | 0–1, 0.35 |
| `m` | Movement error | 0/1, 0 | 0/1, 1 |
| `f` | Firing error | 0/1, 1 | 0/1, 1 |
| `s` | Movement error multiplier | 0–3, 1 | 0–3, 1 |
| `e` | Firing error multiplier | 0–3, 1 | 0–3, 1 |

**`S` (sniper) section keys:**

| Key | Meaning | Range | Default |
|---|---|---|---|
| `b` | Use custom colour | 0/1 | 0 |
| `c` | Colour preset | 0–8 | 7 (red) |
| `t` | Custom hex | hex | — |
| `d` | Show center dot | 0/1 | 1 |
| `s` | Dot size | 0–4 | 1 |
| `o` | Dot opacity | 0–1 | 0.75 (Lily) or 0.8 (genesy): **uncertain** |

**Worked example:** `0;P;c;5;h;0;0l;4;0o;2;0a;1;0f;0;1b;0` means cyan, no outlines, inner lines length 4, offset 2, opacity 1, inner firing error off, outer lines hidden. Everything else is default (inner thickness 2, no dot). The parser should skip unknown keys rather than reject the code.

**Preset colours as RGB** (community renderers; Riot's exact values are unverified): White `#FFFFFF`, Green `#00FF00`, Yellow-Green `#7FFF00`, Green-Yellow `#DFFF00`, Yellow `#FFFF00`, Cyan `#00FFFF`, Pink `#FF00FF`, Red `#FF0000`. In the profile JSON the preset is stored as an RGB value (`color`), so map it back to a preset index by exact match.

### Mapping to pixels

- Community tools treat every dimensional value (length, vertical length, thickness, offset, outline thickness, dot size) as **screen pixels that do not scale with resolution**. The same code looks smaller at 1440p, and converters such as sciencejiho/valorant-crosshair multiply by the height ratio [C].
- The `bScaleToResolution=false` field supports this default [L], but no Riot statement confirms it. **Verify with a 1:1 screenshot** before shipping.
- Behaviour under stretched resolutions is **unknown**.
- Geometry used by Lily's renderer [C]:
  - Each arm is a rectangle `length × thickness`, centred on the axis, starting `offset` px from the center.
  - The outline is drawn as a border of `outlineThickness` around each rectangle and around the dot.
  - The dot is a `z × z` square.
  - With firing error on (and `m` off), the renderer adds about 4 px to the gap at rest. This is a heuristic, not a Riot value.

### Local storage on Windows (verified on a live install, Nov 2026) [L]

**Locating the files:**

- Active account: `%LOCALAPPDATA%\VALORANT\Saved\Config\WindowsClient\RiotLocalMachine.ini` has `[UserInfo]` with `LastKnownUser=<puuid>`.
- That PUUID is the prefix of the account folder `%LOCALAPPDATA%\VALORANT\Saved\Config\<puuid>-<region>\`, for example `…-br`. There is one folder per account used on the PC.

**The settings file:** `…\<puuid>-<region>\Windows\RiotUserSettings.ini`.

- It has a `[Settings]` section with keys `EAres{Float|Bool|Int|String}SettingName::<Name>=<value>`.
- The files were modified the same day we inspected them, so the game still writes them in 2026.
- **The profiles live in `EAresStringSettingName::SavedCrosshairProfileData`.** The value is a quoted, backslash-escaped JSON string.
  - Strip the outer quotes, unescape, then `JSON.parse`. open-aim simply parses twice.
  - The JSON is `{currentProfile, profiles[≤15]}`.
  - Each profile has `profileName`, `primary`, `aDS`, `focusMode` and `sniper` objects, plus flags: `bUsePrimaryCrosshairForADS`, `bUsePrimaryCrosshairForFocusMode`, `bUseCustomCrosshairOnAllPrimary`, `bUseAdvancedOptions`, `bScaleToResolution`.
  - Colours are `{r,g,b,a}` from 0 to 255. The active crosshair is `profiles[currentProfile]`.
- Legacy flat keys are also present, for example:
  - `EAresStringSettingName::CrosshairColor=(R=0,G=255,B=255,A=255)`
  - `EAresFloatSettingName::CrosshairInnerLinesLineLength`
  - `EAresStringSettingName::CrosshairSettings` (single-crosshair JSON)

  **Prefer `SavedCrosshairProfileData`.** We found no key named `EAresIntSettingName::CrosshairColor`.
- The file holds **only non-default values**, so treat a missing key as the default [C: open-aim docs]. Sensitivity is in the same file (`EAresFloatSettingName::MouseSensitivity`).

**Server copy:**

- The authoritative copy is **server-side**: Riot's player-preferences `Ares.PlayerSettings` blob, base64 + raw deflate.
- Tools such as ValoUtils read it through the local Riot Client API using the lockfile's auth [C].
- The local ini is a cache. It can be stale if the player changed settings on another PC and has not launched the game on this one.

**How Lakaim can read it with no memory access and no auth:**

- **Simplest:** the player pastes their profile code (Settings → Crosshair → Export).
- **Browser:** the user picks `RiotUserSettings.ini` through `<input type=file>` or the File System Access API (`showOpenFilePicker`). A browser cannot read `%LOCALAPPDATA%` on its own.
- **Optional helper:** a tiny local helper reads `RiotLocalMachine.ini` → `LastKnownUser` → that account's `RiotUserSettings.ini`, read-only.
- Convert the JSON to a profile code with open-aim's field ↔ key table:

  | JSON field | Code key |
  |---|---|
  | `bHasOutline` | `h` |
  | `outlineThickness` | `t` |
  | `outlineOpacity` | `o` |
  | `bDisplayCenterDot` | `d` |
  | `centerDotSize` | `z` |
  | `centerDotOpacity` | `a` |
  | `bFixMinErrorAcrossWeapons` | `m` |
  | `bFadeCrosshairWithFiringError` | `f` |
  | `bShowSpectatedPlayerCrosshair` | `s` |
  | `bShowLines` | `b` |
  | `lineThickness` | `t` |
  | `lineLength` | `l` |
  | `lineLengthVertical` | `v` |
  | `bAllowVertScaling` | `g` |
  | `lineOffset` | `o` |
  | `opacity` | `a` |
  | `bShowMovementError` | `m` |
  | `bShowShootingError` | `f` |
  | `movementErrorScale` | `s` |
  | `firingErrorScale` | `e` |

  Inside `innerLines` / `outerLines`, prefix the key with `0` / `1`.
- **Never write to the file.** Another project notes that making it read-only breaks the game's restart prompt [C].

---

## 4. Deathmatch

| Rule | Value | Tag |
|---|---|---|
| Players | FFA, **12** (cut from 14 after patch 4.03; Riot's support page still says 14), so 11 enemies | [W] [R] |
| Win | First to **40 kills**, or most kills after **9 minutes** (since 1.10; was 30 kills / 6 min) | [R]/[W] |
| Respawn | **1.5 s** (was 3 s, patch 4.03) at a random location, with a reveal pulse of all enemies on respawn | [R]/[W] |
| Spawn logic | 4.03: spawns favour points far from where you died and "increase the likelihood that you will be facing each other" | [R] |
| Spawn protection | Invulnerable "for a few seconds or until they move". At launch: 8 s, ended by moving or shooting. | [W], [C: ONE Esports] |
| Loadout | Random owned agent, no abilities, heavy armour given, free weapons, switch any time | [R]/[W] |
| Sustain | Each kill gives a full reload. The victim drops a health pack (10 s) that restores full HP and armour. | [R]/[W] |
| Team Deathmatch (reference) | 5v5, first to 100 kills, 9:30, 1.5 s respawn | [C: turbosmurfs] |

Engagement patterns (qualitative, from Riot's design notes plus common practice):

- Short 1v1 fights right after a spawn reveal.
- Frequent third-party kills.
- Corner peeks against a target that is already moving.
- Most players use Vandal or Phantom (a convention, not a statistic).

No public DM distance or time-to-engagement data was found.

---

## 5. What separates rank tiers mechanically

| Signal | Data | Tag |
|---|---|---|
| Headshot % by rank | tracker.gg: Iron 12.4 … Gold 21.0, Plat 23.4, Diamond 25.4 … Radiant 31.1 (cited second-hand; the page returned 403). UpForge medians (n=422): Gold 22.4 (IQR 18.3–27.1), Plat 26.0, Diamond 27.7. The ranks overlap heavily. | [C] |
| Reaction time | Riot: "human reaction times often fall in the 300ms range" and duels are decided by 20–50 ms. A thesis with 37 VALORANT players found only a weak correlation between Human Benchmark RT and rank. WPI 2020: choice RT ≈ 350 ms (low skill) vs ≈ 325 ms (high skill). | [R], [C] |
| Aim-trainer score vs rank | No published correlation found | [C] |
| First-shot accuracy, TTK, crosshair placement by rank | **No public VALORANT data found.** CS2's Leetify reports crosshair-placement angle and counter-strafe % but no VALORANT equivalent. | — |

Implication [E]: HS% (roughly +2–3 points per tier) and stop discipline (shots fired inside the deadzone) are the only signals we can benchmark against public data. The bands overlap a lot, so any rank estimate needs wide error bars.

---

## Sources

- Riot, Peeking into VALORANT's Netcode: https://www.riotgames.com/en/news/peeking-valorants-netcode
- Riot support, FFA Deathmatch: https://support.riotgames.com/el-gr/valorant/gameplay/valorant-game-mode-ffa-deathmatch
- Patch notes 1.10 / 4.03 / 5.04: https://playvalorant.com/en-gb/news/game-updates/valorant-patch-notes-1-10/ · https://playvalorant.com/en-us/news/game-updates/valorant-patch-notes-4-03/ · https://playvalorant.com/en-us/news/game-updates/valorant-patch-notes-5-04/
- VALORANT wiki (Vandal, Phantom, Melee, Classic, Weapons, Agents, Deathmatch pages, via api.php): https://valorant.fandom.com/wiki/Vandal
- Dexerto, every agent has the same hitbox: https://dexerto.com/valorant/valorant-dev-explains-every-agent-same-stats-hitbox-1336740
- turbosmurfs (Classick deceleration table, damage, Range distances, TDM): https://turbosmurfs.gg/article/how-to-improve-aim-in-valorant
- ValTrainer (estimates for eye height, hitboxes, acceleration, jump; research docs): https://github.com/idoraz1/ValTrainer
- Crosshair code parsers: https://github.com/LilyBergonzat/Crosshair · https://github.com/genesy/crosshair-codes · https://github.com/faheem-s27/ValorantCrosshairParser · https://github.com/salw2e/crosshair
- Resolution scaling of codes: https://github.com/sciencejiho/valorant-crosshair · https://gamegrids.io/valorant/blog/valorant-resolution-specific-reticle-guide/
- Local file import (RiotUserSettings.ini, SavedCrosshairProfileData): https://github.com/unkwsr/open-aim (`docs/valorant-settings-import.md`, `app/valorant-import.js`)
- Cloud settings API (Ares.PlayerSettings): https://valapidocs.techchrism.me/endpoint/settings · https://github.com/windowsedd/ValoUtils
- FOV 103 / yaw 0.07: https://www.mouse-sensitivity.com/forums/topic/8438-valorant-locked-fov/
- Movement guides: https://aimfinder.pro/guides/valorant-movement-and-tracking · https://gearshifters.org/ferrari/how-to-ferrari-peek-valorant
- Rank data: https://tracker.gg/valorant/insights · https://upforge.gg/valorant/stats/average-headshot-percentage · https://web.cs.wpi.edu/~claypool/papers/reaction-time/paper.pdf · https://digitalarchives.upd.edu.ph/item/61559/981/alkHEkG8Ka2DACddFHdGHk8i
- ONE Esports, DM launch rules: https://www.oneesports.gg/valorant/free-for-all-deathmatch-is-finally-coming-to-valorant-heres-how-it-works/
