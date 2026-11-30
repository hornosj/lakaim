# Scenario Archetypes for the Lakaim Generator

Research date: 2026-11-30. Purpose: give the generator agent a broad, sourced menu of drill archetypes so it stops defaulting to "one small static target" or "one big strafing target". The catalog covers sphere drills from KovaaK's/Aimlabs/Voltaic, humanoid Valorant-style bot drills, and scenery-based drills.

**Evidence tags.** **[S#]** = the claim comes from the numbered source at the bottom. **[~]** = inferred from the scenario name or community convention, or from my general knowledge; not confirmed by a primary description. **Knob ranges marked "suggested"** are Lakaim design proposals, not values taken from the original scenarios. Lakaim drills are at most 60 s (1–3 phases), so original lengths (often 60 s per run) are irrelevant; only the mechanics carry over.

Taxonomy used (from the community aim glossary [S6] and Voltaic S5 [S1]):
- **Clicking:** static (targets don't move, die in one click), dynamic (moving, one click), and *linear* (readable straight-line movers, a newer subcategory [S7]).
- **Tracking:** precise/smooth (predictable paths), reactive (frequent direction or speed changes), and control (smooth acceleration).
- **Switching:** speed (low TTK, slow targets), evasive (medium TTK, hard-to-track targets), and stability.
- **Strafe aim:** the player moves while aiming (mirroring and anti-mirroring) [S6].

---

## A. Static clicking and flick switching

| # | Archetype | Real scenarios | What happens | Trains | Knobs (suggested ranges) |
|---|---|---|---|---|---|
| 1 | **Hold-fire static switching** | Pokeball Frenzy, Pokeball Frenzy Auto 1w2ts / 1w4ts, Pokeball 5 Sphere Hipfire | "4 small targets on a wide wall that have instant regenerative health" [S4]. The Auto variants have you hold fire and switch between 2 or 4 respawning static targets [S4]. Voltaic notes Pokeball-style TTK is shorter than DotTS [S1]. | Switching speed without overflicking; macro-flick then settle [S4] | targets 2–5; TTK 0.1–0.3 s at full-auto; spread across a wide wall of 60–120°; instant respawn |
| 2 | **One wall, N small statics** | 1wall6targets (TE / small), 1w4ts / 1w3ts / 1w2ts reload, VT 1w6ts/1w5ts/1w3ts | Small stationary bots spawn at random spots on one XY plane [S2]. A kill respawns one. Reload variants refund ammo per hit [S2][S4]. Size variants trade off: "30% smaller" stresses precision, "30% larger" stresses speed [S4]. S5's 1wxts uses a diamond spawn region and low count [S1]. | Short flicks, micro-correction, click timing | count 2–6; radius 0.6–1.5° at play distance; spawn-region shape (rect, diamond, ring); reload on or off |
| 3 | **Wide wall, two tiny targets** | ww2ts, ww2t Voltaic, ww3t, ww5t | A very wide wall with 2 tiny static targets that respawn instantly [S4]. Trains straight-line target-to-target movement plus micro-correction [S4]. ww5t uses a wide curved wall with a higher count [S1]. | Long, straight flicks; landing accuracy | wall width 90–160°; target radius 0.4–0.8°; count 2–5 |
| 4 | **Tile / grid shot** | Tile Frenzy, Tile Frenzy 180, Tile Frenzy Strafing; Aimlabs Gridshot | Gridshot: 3 targets on a grid, and each hit spawns a new one [S9]. Tile Frenzy is a tile grid on a wall [~]. The 180 version spreads it across 180° ("wide-angle flicks"), and the Strafing version moves the tiles [S5]. One forum comment calls plain Tile Frenzy mostly a sensitivity warm-up [~]. | Speed and rhythm; wide flicks (180 variant) | grid 3×3 to 5×5; visible 3; angular spread 40–180° |
| 5 | **Dense cluster / hipfire spheres** | Sixshot, 6/10/12 Sphere Hipfire, 1w6ts trustechain, Micro 2 Sphere | Sixshot: 6 tiny balls at once, each hit replaced [S9]. 10 Sphere Hipfire is a cluster of 10 small targets that trains cluster precision [S4]. Micro 2 Sphere VALORANT: 2 small statics in a small play space [S8]. | Micro-flicks; routing the nearest next target | count 2–12; cluster radius 5–15°; target radius 0.3–0.8° |
| 6 | **Center-return flick** | Spidershot; Ghostshot | One target at a time. ValTrainer describes Spidershot as "a centre target, then a random one" [S13]. Distance and size change [S9]. Ghostshot shows a ghost outline of the next side target before it spawns [S11]. | Flick out and back; whole-screen coverage | peripheral radius 20–90°; size jitter ±50%; optional preview outline |
| 7 | **Multi-wall box** | VT Multiclick 120/180 | Medium stationary bots spawn on the 3 inner walls of a rectangular prism [S2]. | Large-angle flicks across walls and depths | angular span 120–180°; 3–5 visible |
| 8 | **Reactive pop-up flick** | Reflex Micro++ Flick Small, Reflexshot, ValTrainer Pop-up Reflex | One static target spawns near the crosshair in a confined space [S10]. Reflexshot targets appear at random times rather than right after a hit [S9]. Pop-up Reflex heads "vanish in a split second" [S13]. Aimlabs warns targets may disappear before you shoot [S10]. | Visual reaction time plus a fast micro | lifetime 250–900 ms; spawn delay 0.3–1.5 s random; offset from crosshair 2–25° |
| 9 | **Growing or shrinking targets (pressure)** | fuglaaPressure NoReload; Doubleshot | fuglaaPressure: 4 static targets that grow rapidly [S4]. Doubleshot: 3 floating targets need two hits and shrink after the first [S11]. | Urgency and decision under a changing hitbox | grow or shrink rate; hits per target 1–2 |

## B. Dynamic and linear clicking

| # | Archetype | Real scenarios | What happens | Trains | Knobs |
|---|---|---|---|---|---|
| 10 | **Diagonal wall movers (Pasu)** | VT Pasu, 1w5targets_pasu, 1w4t Pasu | Single-click bots travel in straight lines at various angles on an XY plane, change direction unpredictably, and bounce off walls. The weapon holds 3 shots [S2]. S5 Pasu uses medium-to-small spheres, square-root accuracy, and wall repel [S1]. The 1w4t Pasu variant mixes horizontal, diagonal, vertical and erratic movers [S4]. | Reading moving dots; click timing | count 3–5; speed 3–10°/s; direction-change interval 0.5–2 s |
| 11 | **Popcorn leapers** | Popcorn, Popcorn Voltaic | Small spheres leap and arc vertically [S1]. They don't strictly pogo-jump: they stay grounded briefly and accelerate faster on the ground. Jump velocity is shared, and height varies through gravity. Targets bounce off the side walls, in an arena narrower than 180° [S1]. The 360° Voltaic version has "predictable arc movements and height variances" [S4]. The advice is to click near the apex [S4]. | Arc reading; apex timing | gravity 0.5–2× per target; ground dwell 0.2–1 s; count 3–6 |
| 12 | **Bounce arcs (B180 / Bounceshot)** | B180 Voltaic, Bounce 180, VT Bounceshot, Leap 180 | B180: a 180° map with 4 bots on predictable arcs [S4]. Bounceshot: bots leap in mid-high arcs on a flat surface and change depth; 3 shots, with a full reload per kill [S2]. Aimlabs notes players handle horizontal motion more easily than vertical [S19]. | Apex timing; depth changes | arc height 1–4 m; horizontal speed; arena 90–180° |
| 13 | **Linear floating heads** | Floating Heads Timing, VT Floating Heads, Frogtagon | Small heads strafe strictly horizontally at varied elevations [S7]. S5 adds three stacked chambers and subtle vertical drift [S1]. Frogtagon: spheres move in straight lines and reverse at an octagon boundary [S1]. The technique is to lead: pre-place ahead of the path and click on arrival [S7]. | First-shot timing on readable movers (the TacFPS duel) [S7] | lanes 1–3 heights; speed constant per target; radius 0.3–0.7° |
| 14 | **Single random mover** | Aimlabs Motionshot | One ball at a time moves in random directions, changing size and distance; a hit spawns the next [S9]. | Acquisition on a moving target | speed 2–8 m/s; size 0.5–1.5× |
| 15 | **Strafe-and-stop shot** | Strafeshot VALORANT, Headshot VALORANT | Strafeshot: 4 targets at different heights strafe horizontally and stop often, to recreate hard Valorant situations [S8]. Headshot VALORANT: 4 movers go side to side, reverse at walls, and sit at mixed depths [S8]. | Shooting on the stop (the counter-strafe window) | stop probability 0.2–0.6; stop length 150–500 ms |
| 16 | **Incoming or despawning swarm** | Quadshot, Asteroidshot, Pianoshot, Speedshot | Quadshot: 4 targets spawn at the sides, turn toward you, and fly at the camera. Asteroidshot: a constant stream approaches, and leaks cost points. Pianoshot: tiles fall and despawn at the bottom. Speedshot: targets dash from the center to the sides, then float [S11]. | Prioritization under a deadline | approach speed; leak penalty; spawn rate 1–3/s |

## C. Tracking

| # | Archetype | Real scenarios | What happens | Trains | Knobs |
|---|---|---|---|---|---|
| 17 | **Smooth 3D glider** | Smoothbot (VT), Smoothsphere, Glider, PreciseOrb | One invincible thin bot makes long and short strafes in 3D with smooth transitions [S2]. Described as "arm aiming and 360 tracking through the air" [S4]. Glider descends while long-strafing [S4]. PreciseOrb makes tall, fast leaps around the player [S2]. | Smooth arm tracking at large angles | path curvature; speed 3–8 m/s; vertical share 0–50% |
| 18 | **Horizontal long or fast strafes** | Close Long Strafes (Invincible), Close Fast Strafes, Thin Aiming Long, Midrange Fast Strafes, Vertical Long Strafes | "Close strafing horizontal targets with long strafes" [S4]. The goal is to react to direction swaps rather than predict them [S4]. The Vertical version isolates vertical tracking [S5]. | Basic reactive or smooth tracking; direction-change reaction | strafe length 0.5–4 s; speed; distance 5–30 m; axis H or V |
| 19 | **Air / Air Angelic (aerial reactive)** | Air, Air Voltaic, Air Angelic 4/7, Air NUNS, Aether | VT Air: after taking damage, each of 5 bots strafes horizontally and vertically inside a box and expires 10 s after it starts moving [S2]. Air Angelic 7 is a quick, short-strafing bot close to the player that trains horizontal and diagonal reactivity [S4]. Aether strafes on both axes with fast direction changes [S1]. | Reactive tracking with verticality | strafe length 0.2–1 s; vertical share 30–60%; distance 4–15 m |
| 20 | **Ground plaza gauntlet** | Ground Plaza (Voltaic), VT Plaza, Ground (S5) | VT Plaza: 5 bots in turn, each with unique horizontal strafes on a flat plane, activated by damage and expiring 12 s after they start moving [S2]. The S5 Ground target is a cylinder that strafes only horizontally with fast direction changes [S1]. Gauntlets have no filler targets [S1]. | Horizontal reactive tracking against varied patterns | bots 3–5; per-bot lifetime 6–12 s; pattern per bot |
| 21 | **Blink / teleport tracking** | Flicker XYZ, Flicker Plaza, FuglaaXYZ | The bot moves slightly and blinks (teleports) often [S4]. FuglaaXYZ is a smooth bot with infrequent blinks [S4]. | Reacquisition after discontinuity | blink interval 0.4–3 s; blink distance 2–20° |
| 22 | **Dash-and-stop** | Trackstop, Flicker Plaza No Strafes Dash | The bot strafes and stops at varied intervals [S4]; the Dash version dashes, then stays still [S4]. | Not predicting; stopping your hand when the target stops | dash speed; stop length 0.2–1.5 s |
| 23 | **Control sphere (accel/decel)** | Controlsphere, Whisphere, Raw Control, Snake Track, PGT | Controlsphere strafes both axes in a circular arena with smoother turns and wall repel [S1]. Raw Control moves on XYZ [S1]. Snake Track: a thin cylinder strafes horizontally at changing speeds in a dish arena [S1]. These anchor the Viscose benchmarks [S17]. | Speed matching and control | acceleration 2–10 m/s²; target radius small |
| 24 | **Aimlabs Strafetrack / FreeTrack** | Strafe Track VALORANT, StrafeTrack, FreeTrack | One invincible target moves horizontally "with slight back and forth motions" [S8]. StrafeTrack has one big high-HP target [S9]. FreeTrack has a person-sized target that walks around, with the head as the ideal aim point [S9]. | Target reads; tension control | HP or time; humanoid or sphere |

## D. Target switching

| # | Archetype | Real scenarios | What happens | Trains | Knobs |
|---|---|---|---|---|---|
| 25 | **Speed TS** | patTargetSwitch (patTS), voxTS, psalmTS, DotTS, EddieTS | psalmTS: spherical bots drift slowly horizontally and must be tracked briefly to die [S2]. DotTS uses static dots with hold-fire and a longer TTK than Pokeball [S1]. patTS/voxTS "Voltaic 30% Smaller" are 180° slow long-strafing targets [S4]. | Switching speed; landing then settling | TTK 0.2–0.6 s; count 3–6; arena 120–180° |
| 26 | **Evasive TS (long TTK)** | domiSwitch, tamTargetSwitch Smooth, kinTS, DriftTS, FlyTS | domiSwitch and tamTS are "evasive long TTK bots, that emphasize landing accuracy and post-flick micro" [S15]. Voltaic lists domiSwitch Easy under Clicking [S16], so treat its category as ambiguous. DriftTS: short strafes with constant acceleration [S1]. FlyTS: XYZ strafes with a high TTK [S1]. | Smooth transition out of a flick [S16] | TTK 0.6–1.5 s; strafe length 0.3–1 s |
| 27 | **Bounce TS / stability** | B180T Voltaic, VT bounceTS, ControlTS, PentaBounce | bounceTS: leaping bots that must be tracked to elimination [S2]. B180T Grandmaster has regenerating health [S4]. PentaBounce: spheres bounce inside a pentagon at low gravity and keep momentum [S1]. | Tracking-then-switching on arcs | gravity; regen on or off |
| 28 | **Humanoid evasive TS** | Aimlabs Skateswitch, Strafeshot Multi | 3 humanoid targets strafe, jump and dash in front of the player; headshots deal double damage [S12]. Strafeshot Multi uses 3 humanoids at varied distances and heights, each needing multiple shots [S12]. | Switching on real body shapes; head priority | count 2–4; head multiplier 2–4× |

## E. Strafe aim (player moves)

| # | Archetype | Real scenarios | What happens | Trains | Knobs |
|---|---|---|---|---|---|
| 29 | **Strafe while shooting** | VT AngleStrafe, PatStrafe, AirStrafe, Pistol Strafe Gallery, Angle Track VALORANT | Score includes a movement component, e.g. capped at 200 or 1000 [S2][S4]. Pistol Strafe Gallery uses cylinder bots with spherical heads and asks for headshots while strafing [S4]. Angle Track: you move in a half circle while tracking a static target, to train crosshair placement when taking angles [S8]. | Mirroring and anti-mirroring [S6]; moving-aim stability | required movement %; target motion |

## F. Valorant-specific humanoid bot drills

The first two are existing products. The rest are patterns drawn from fan trainers ValTrainer [S13] and Tactical Aim Lab [S14], which model real Valorant peeks.

| # | Archetype | Evidence | What happens | Trains | Knobs (suggested) |
|---|---|---|---|---|---|
| 30 | **Range strafe bots** | Valorant Range | Bots strafe. Options include speed (Easy/Medium/Hard), a 50 or 100 elimination streak, and armor on or off [S18]. One less reliable source says Hard bots also crouch [S18]. | Head-level tracking of ADAD | speed tier; count 50–100 → scale to 60 s |
| 31 | **Wide swing** | ValTrainer Peek Practice ("bots wide-swing") [S13]; Tactical Aim Lab peek type [S14] | A bot runs full speed across an opening from behind a wall edge. Variant: 2–4 bots swing in sequence. | Reaction plus flick on a fast crossing; leading | swing speed 5–7 m/s [~ Valorant run speed]; gap width 2–6 m; delay random 0.5–3 s |
| 32 | **Jiggle and shoulder bait** | ValTrainer Jiggle Peek and Mixed Peeks [S13]; Tactical Aim Lab "jiggle, shoulder-bait, then commit", tracking wasted bait shots [S14] | Bots expose a shoulder briefly (bait), retreat, then commit to a real peek. Scoring penalizes shots fired at baits. | Shot discipline; not reacting to fakes | bait count 0–3; bait exposure 100–300 ms; commit probability |
| 33 | **Counter-strafe duel** | ValTrainer Counter-Strafe ("strafe, stop, and one-tap the bot that appears") and Strafe Duels (the bot "strafes, crouches and stop-shoots") [S13] | The player must be stationary when firing, so moving-accuracy penalties apply [~ design]. A humanoid ADADs and stops to shoot. | Stop-then-shoot timing | bot stop interval; player movement required |
| 34 | **Peek from cover edge** | Aimlabs Peekshot VALORANT ("holding a corridor where enemies can peek from either side") [S8]; Tactical Aim Lab peek state machine hidden→prep→out→hold→back [S14] | Bots emerge from the left or right wall edge, hold briefly, and return. | Reactivity plus micro at the edge [S8] | exposure 0.4–1.5 s; side random; peek depth (shoulder to full) |
| 35 | **Crouch-spam / ADAD duel** | Tactical Aim Lab crouch-spray and ADAD peeks, with a crouch-frequency slider [S14]; Strafe Duels [S13] | The bot alternates A/D with random crouches, so head height drops. | Vertical micro-adjust on a head that drops | crouch prob 0–0.5; crouch Δhead ≈ 0.4–0.6 m [~] |
| 36 | **Headshot-only distance ladder** | ValTrainer Sheriff One-Taps (8–45 m) and Long-range Taps (30–50 m) [S13]; KovaaK's workshop "Valorant Peekers – Headshot Only" [S21] | Static or slow humanoids at stepped distances; only head hits count. | First-shot head precision vs angular size | distances 8 / 20 / 35 / 50 m; body hit = 0 or penalty |
| 37 | **Angle hold (crosshair placement)** | Tactical Aim Lab Angle Holding: "bots that peek and escape count against you" [S14]; ValTrainer Mixed Peeks [S13] | The player pre-aims at head height on a chosen angle; bots peek at random times from 1–2 spots. Scoring is time-to-kill from exposure, with escapes as misses. | Crosshair placement; reaction | spots 1–3; idle wait 0.5–4 s; head-height offset |
| 38 | **Prefire corners** | ValTrainer Site Clear ("attack through chokes against defenders holding angles") [S13] | Bots sit in common off-angles. Lakaim adaptation: a scripted camera slide (no WASD) reveals corners one by one, and the bot is already there. | Pre-aim at head height; fast pathing | corners 3–6; reveal speed; bot pre-aimed or not |
| 39 | **Pop-out from doors and boxes** | Derived from Peek Practice and Site Clear [S13]; Aimlabs Ghostshot preview idea [S11] | Humanoids step out of doorways or rise from behind boxes. Optional telegraph: the door shadow appears first. | Multi-location scanning; reaction | openings 2–6; telegraph 0–300 ms |
| 40 | **Deathmatch multi-bot** | ValTrainer Deathmatch (3–6 bots, first to 30 or 5 min) [S13]; Tactical Aim Lab (up to 10 bots) [S14] | Several bots roam and strafe, entering and leaving cover. Lakaim adaptation: a static player and a 30–60 s wave. | Target priority, switching, tracking | bots 3–6; simultaneous exposed 1–3 |
| 41 | **Operator gap crossing** | ValTrainer Operator: bots cross a gap at 22–45 m [S13] | Humanoids sprint across a narrow gap at range; one shot. | Pre-place and fire on entry | gap 1–3 m; distance 20–45 m |

## G. Scenery-based archetypes

These mostly change *occlusion* and *where heads can be*, not how targets move.

| # | Archetype | Evidence | What happens | Trains | Knobs |
|---|---|---|---|---|---|
| 42 | **Wall with windows** | [~ design; closest is Peekshot] | A building facade with 4–8 windows; heads appear in random windows. | Scanning a grid of fixed head spots; vertical flicks | windows 4–8; rows 1–3 |
| 43 | **Corridor / hallway** | Microshot VALORANT: 2 evasive targets in a long hallway [S8]; Psalm Clicking Small: 2 small targets down a hall [S4] | Depth-dominated layout: targets differ mostly in distance, so angular size varies. | Micro-corrections at varying angular sizes | length 10–40 m; width 2–5 m |
| 44 | **Pillar occlusion** | [~ design; Flicker blink [S4] is the sphere analog] | A bot strafes behind a row of pillars and becomes visible in the gaps. | Reacquisition and tracking through occlusion | pillar width and spacing |
| 45 | **Boxes as cover** | Tactical Aim Lab bots hide behind real cover and duck when hurt or reloading [S14] | Bots crouch behind boxes and pop up head-only, or step out to the side. | Head-level placement at box height | box height 1–1.5 m; pop interval |
| 46 | **Multi-level heights** | Floating Heads stacked chambers [S1]; Strafeshot heights [S8]; evaTS large vertical spacing [S2] | Bots on a stair, balcony, or catwalk at 0 / +2 / +4 m and on lower levels. | Vertical flick and placement | levels 2–4; Δheight 1–5 m |

---

## Combinatorial recipe

A drill is a tuple across six axes. The generator should pick **at least 3 axes that differ from the previous phase** (and the previous drill) to force variety.

| Axis | Options |
|---|---|
| **Target model** | sphere (radius), thin cylinder/pole, tile, humanoid (head + torso + legs; scoring: head-only / head×k / body), head-only floater |
| **Motion** | static; linear strafe (constant speed); ADAD (short random reversals); jiggle (out-in < 300 ms); dash-stop; crouch spam; jump/arc (gravity per target); bounce/physics (wall repel, momentum); orbit around player; 3D glide; blink/teleport; approach (fly at camera); grow/shrink |
| **Spawn rule** | fixed count with instant respawn (1w6ts); center-return (Spidershot); random time pop-up (Reflexshot); gauntlet sequence (Plaza); from-cover edge / door / window / behind box; telegraphed (ghost outline); wave (deathmatch) |
| **Geometry** | open void; flat wall (1 or 3 walls); wide curved wall; 180°/360° arena; corridor; window facade; pillars; boxes; multi-level; gap/doorway |
| **Scoring** | hits/time; square-root accuracy [S1]; reload economy (ammo refunded per hit [S1][S2]); TTK from exposure; on-target time % (tracking); head-only; penalty for bait shots or escapes [S14]; leak penalty [S11] |
| **Timing** | lifetime (250 ms – ∞); TTK (1 click / 0.2–1.5 s hold); exposure window; phase length 10–30 s; difficulty ramp inside a phase |

**Rules of thumb for the generator:**
1. Never repeat the (model, motion) pair inside one drill.
2. When moving to humanoids, attach a head-scoring rule; otherwise the drill collapses into body tracking.
3. Use geometry to create variety cheaply: the same motion behind pillars, from a doorway, or on stairs is a different drill.
4. Match the scoring to the skill: clicking uses accuracy or reload economy, tracking uses on-target %, and Valorant duels use TTK from exposure with misses penalized.

### 10 example novel drills

| # | Bottleneck | Drill (≤ 60 s) | Axes combined |
|---|---|---|---|
| 1 | **Switching speed** | *"Pokeball Heads"*: 4 humanoid **heads only** on a wide wall, hold fire, TTK 0.2 s, instant respawn at a new spot. Phase 2: same, but heads at 3 depths. | head floater × static × instant respawn × wide wall × hits/time |
| 2 | **Strafe-follow (ADAD)** | *"Box ADAD"*: one humanoid ADADs behind a waist-high box, so only head and chest are visible. Score = head on-target %. Phase 2: adds random crouches. | humanoid × ADAD + crouch × behind box × tracking % |
| 3 | **Vertical placement** | *"Stairwell"*: bots appear on 4 stair levels (0 to +4 m) one at a time, each a brief peek, head-only. | humanoid × peek × from-cover × multi-level × TTK |
| 4 | **Reaction / first shot** | *"Window Pop"*: 6-window facade, a head appears for 400 ms in a random window, 0.5–2 s gaps. Escapes count as misses. | head × pop-up × random-time × windows × escape penalty |
| 5 | **Shot discipline** | *"Bait or Commit"*: one wall edge; the bot does 0–3 shoulder baits (150 ms), then a full peek. Bait shots cost points. | humanoid × jiggle → peek × edge × bait penalty |
| 6 | **Linear first-shot timing** | *"Wide Swing Lane"*: 3 bots cross a 4 m opening at run speed, one after another, at different depths (10/20/30 m). One click, head ×2. | humanoid × linear × gauntlet × doorway gap × accuracy |
| 7 | **Reacquisition** | *"Colonnade"*: a smooth-strafing humanoid behind 5 pillars. Track it while visible; on-target % counts only while exposed. | humanoid × long strafe × pillars × tracking % |
| 8 | **Micro precision at range** | *"Distance Ladder"*: static heads at 10 → 25 → 45 m along a corridor, revealed in sequence; square-root accuracy scoring. | head × static × sequence × corridor × sqrt-acc |
| 9 | **Arc reading (vertical)** | *"Jump Peekers"*: humanoids jump-peek from behind a box (Popcorn-style arc, short ground dwell). Click near the apex. | humanoid × jump arc × behind box × apex timing |
| 10 | **Multi-target priority** | *"Mini Deathmatch"*: 5 humanoids enter and leave cover (boxes and a doorway); max 2 exposed at a time; each one shoots back after 600 ms (a damage-taken penalty). | humanoid × mixed peeks × wave × mixed cover × TTK + penalty |

Bonus combinations: *Pasu humanoids* (diagonal-gliding heads on a wall, 3 shots with reload economy); *Ground Plaza gauntlet with humanoids* (5 bots, each 8 s, unique strafe pattern); *Asteroid rush* (humanoids sprint toward the camera down a corridor, leaks cost points).

---

## Uncertainties and gaps

- **Not confirmed from a primary description:** Tile Frenzy's exact layout (tile count and size); domiSwitch's exact mechanics (only "evasive long TTK" [S15], and Voltaic lists it as Clicking [S16]); and patTS's base settings, since only the Voltaic 30% Smaller variant was described [S4].
- **Aimlabs official task pages were not reachable** (the fan wiki returned HTTP 402). Gridshot, Sixshot, Spidershot and Motionshot come from secondary guides [S9][S13]. Sources disagree on whether Motionshot is flicking or tracking.
- **Reddit could not be fetched,** so community claims come from Google Docs routines, Voltaic, and Steam instead.
- **Valorant movement constants are approximate,** including run speed and crouch head drop. Calibrate them against the engine's own humanoid model.

## Sources

- [S1] Voltaic, "Announcing the Voltaic Season 5 Aiming Benchmarks Beta for KovaaK's": https://voltaic.gg/blog/announcing-the-voltaic-season-5-aiming-benchmarks-beta-for-kovaaks/
- [S2] Voltaic KovaaK's Benchmarks (S4 scenario descriptions): https://docs.google.com/document/d/1vHiQRZMBJlmI69-SgHm3i0eS5ALfq2hEu-ZPyvC6ycE/mobilebasic
- [S3] Voltaic x KovaaK's Benchmarks Season 2 sheet: https://docs.google.com/spreadsheets/d/1XbXf8Q_WTW5ekxuZWhvO64-kvNBvusqX3bghhBaok4I/edit
- [S4] Fundamental KvKs Routines 2.5: https://docs.google.com/document/u/0/d/1iunv6vXKWZpjpFvclGLGBeFg6WudwsavozZ-TlGDq_c/mobilebasic
- [S5] Kr4m, Complete KovaaK's guide: https://kr4m.com/kovaaks/
- [S6] Aiming taxonomy glossary: https://aiming-taxonomy.github.io/glossary
- [S7] Linear clicking resource: https://rin-site.pages.dev/resources/linear
- [S8] Aimlabs, VALORANT Aim Basics Routine: https://aimlabs.com/articles/aimlabs/the-valorant-aim-basics-routine-your-new-favorite-playlist/
- [S9] TheGlobalGaming, Aim Lab modes for Valorant: https://theglobalgaming.com/valorant/how-to-use-aimlab-to-improve
- [S10] Aimlabs, Refining your reflexes (reactive flicking): https://aimlabs.com/articles/aimlabs/refining-your-reflexes-for-the-finals/
- [S11] Aimlabs, Six new Supershot tasks: https://aimlabs.com/articles/aimlabs/train-every-phase-of-supershot-with-these-six-new-aimlabs-tasks/
- [S12] Aimlabs, Apex Legends Aim Basics routine (Skateswitch, Strafeshot Multi): https://aimlabs.com/articles/aim-basics-routines/master-tracking-and-switching-with-the-apex-legends-aim-basics-routine/
- [S13] ValTrainer (fan-made, open source): https://valtrainer.github.io/
- [S14] Tactical Aim Lab, valorant-aim-lab (fan-made): https://github.com/devshojol/valorant-aim-lab
- [S15] Steam discussion, "Which are the best Target Switching Scenarios?": https://steamcommunity.com/app/824270/discussions/0/759554831917729263/
- [S16] Voltaic VDIM S5 Switching II: https://voltaic.gg/resources/vdim-s5-switching-ii-kovaaks
- [S17] Viscose Benchmarks (evxl): https://evxl.app/u/Viscose/Viscose%20Benchmarks/Easier
- [S18] Strafe.com, Valorant Range guide: https://www.strafe.com/articles/read/valorant-range-map-all-you-need-to-know-guide/
- [S19] Aimlabs, Tracking bouncing enemies: https://aimlabs.com/articles/aimlabs-academy/training-that-you-can-use-to-track-bouncing-enemies/
- [S20] Boosteria, Valorant peeking guide (peek definitions, not fetched in full): https://boosteria.org/guides/valorant-peeking-guide-2026-jiggle-wide-shoulder-peeks
- [S21] KovaaK's Steam Workshop listing ("Valorant Peekers – Headshot Only", seen in search results only): https://steamcommunity.com/workshop/browse/?appid=824270&actualsort=trend&p=2
