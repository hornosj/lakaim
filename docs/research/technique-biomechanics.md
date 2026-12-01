# Aim technique: what the hand does, what the maps train, what the recorder can see

Researched and simulated 2026-12-01 (branch `technique-research`). Purpose: the base for an
ingestor that reads a player's ranked and deathmatch recordings and builds a routine that attacks
the **technique** the hand failed, explained in plain language. Today Lakaim reads the game and
makes maps that look like it; aim training works on techniques, not on look-alikes.

Three kinds of evidence, tagged throughout:
- **[sci]** peer-reviewed motor control, anatomy, sports science and HCI;
- **[bench]** what the benchmark authors and coaches say (Viscose S1/S2, Voltaic S5.5, Raw Input, Voltaic resources);
- **[sim]** a simulated human playing the real KovaaK's maps on Lakaim's engine. **[sim-geometry]** marks results
  read from the maps themselves (target paths), which do not depend on the motor model; **[sim-model]** marks
  results that do, and inherit its assumptions.

Sources are listed at the end ([S…] science, [B…] benchmarks).

---

## 1. Bottom line

1. **What a map trains depends on the player's sensitivity more than on the map.** The size of the movements a
   map asks for is fixed in degrees; the body part that can make them depends on cm/360. At 40 cm/360,
   Smoothsphere needs the arm (83% of its sweeps exceed the wrist's ~5 cm), Air Angelic fits the fingers (73%),
   1w5ts the wrist (82%) [sim-geometry]. In the simulated hand, sensitivity explains 72–76% of how the arm and
   finger shares vary across maps; the map explains 18% [sim-model]. Viscose says it herself: her muscle-group
   classes "can break at certain sensitivities" [B1]. **A routine must pick maps by angle × the player's cm/360,
   not by the map's label.**
2. **The benchmark's muscle-group categories do not isolate muscle groups' precision.** On the "Arm", "Wrist" and
   "Fingertip" control-tracking maps, the deficits that cost the most are reading the target's motion (too little
   or too much prediction) and the speed of the correction loop, not the noise of the named segment [sim-model].
   This agrees with the science: in tracking, impedance (stiffness) and corrective gain add up to accuracy [S1],
   and corrections are intermittent at 2–3 per second [S2][S3]. The categories describe **where** the movement
   happens; what separates players is **how they read and correct**.
3. **Reading the target is the biggest single lever.** A player whose prediction is 2 population SDs too low loses
   up to 70% on dynamic clicking (Bounceshot), 62–67% on Floating Heads and psalmTS Click, 49–52% on Smoothsphere
   and Air CELESTIAL [sim-model]. Too much prediction costs on reactive/control maps: −35% VT Controlsphere,
   −23% Leapstrafes, −21% Air Pure. Voltaic's "be reactive, not predictive" is **wrong as a principle** (with
   ~100 ms of visual latency pure reaction always lags [S4][S5]); it is right as a warning: **don't commit to a
   guessed reversal** on erratic bots [bench + sci + sim].
4. **From the mouse alone, Lakaim can read *strategy errors*, not *precision errors*.** In a blind test on a battery
   of 6 maps, a player's planted deficit is recognized with AUC 0.75–0.93 when it is a systematic bias: flick that
   stops short or past, too little/too much prediction, shooting while sliding, over-confirming, slow correction
   loop [sim-model]. Noise of a specific segment (arm, wrist, fingers), vertical noise, blending cost and jerky
   pursuit sit at AUC ≈ 0.5–0.7: indistinguishable from the natural spread of people. Knowing the player's own
   history doubles 22-way accuracy (23% → 44%; chance 5%). **The ingestor must compare a player with themselves.**
5. **Grip tension is real but not yet readable.** Science: the optimum is not zero; co-contraction improves accuracy
   on small targets and falls with skill [S1][S6][S7]; stress raises grip force and slows tempo [S8].
   Simulation: tension can be estimated from counts only under one set of mechanical assumptions; with alternative
   (equally plausible) mechanisms its signature flips sign [sim-model]. **Do not tell a player "you are
   death-gripping" from mouse data until it is validated on real recordings.**
6. **Equipment is second order.** Pad (glass → control) and mouse weight (45–110 g) move simulated performance
   within ~10%; tension 0.35 was best on every pad; the worst combination was a light mouse with a loose grip on
   glass [sim-model]. Gamers do better at 50–90 g than at 100 g, and 40 g has the most errors [S9]. Equipment leaves
   faint traces that overlap with tension's, so **ask for it** (two questions), don't infer it.

---

## 2. Technique, as the benchmarks define it [bench]

**Voltaic S5.5** (current; no S6): Clicking (Dynamic, Static, Linear), Tracking (Precise, Reactive, Control),
Switching (Speed, Evasive, Stability); rank = harmonic mean of the 9 subcategory energies (lower weighted more),
each the best scenario's energy, piecewise-linear between thresholds [B2]. Categories describe **what the
scenario is**.

**Viscose S2** (2026-04): 14 subcategories, one score each, rank = the minimum over subcategories [B1]. Categories
describe **what the scenario does to you**:
- *Control Tracking* by muscle group: **Arm, Wrist, Fingertip, Blending** ("all three muscle groups without
  noticeable delays when switching between them").
- *Reactive Tracking*: Control, Speed, **Reading** ("pick up on the bot's acceleration").
- *Flick Tech* by part of the flick: Speed, Stability ("never miss your initial flicks"), **Micro** ("smaller
  muscle groups"), **Post-Flick** ("tension control mid flick").
- *Click Timing*: Reading, Precision, Stability.

Viscose's body model [B1][B3]: arm = range and top speed; wrist = precision in a smaller range and quick
acceleration; fingertips = the finest corrections ("negligible" slower than ~50 cm/360). "The smaller group starts
the movement before the larger one continues it." Tension: each group has its own budget; adding tension to stop a
flick causes **lockout** (shaky first micro); the fix is **tension release** — let momentum carry the flick and
slow early enough to read the target before it ends. Good technique = as little movement as needed, as few
distinct movements as possible, each as fast as possible; underflick over overflick.

---

## 3. What the science says about a hand on a mouse [sci]

**Anatomy.** The two screen axes use different joints [S10]: sideways = wrist radial/ulnar deviation (a flexor and
an extensor working together), forearm swing about the elbow (shoulder rotation), shoulder ab/adduction;
forward/back = finger flexion/extension, elbow and shoulder flexion. The wrist's sideways range is ~50° (20° radial
+ 30° ulnar) — a few cm of mouse travel at a 7–13 cm lever — so large turns need the forearm or shoulder. Wrist
stiffness is anisotropic (stiffest in radial/ulnar) and passive stiffness dominates wrist dynamics [S11]. Arm
endpoint errors are larger in extent than in direction [S12].

**Proximal–distal sharing.** Shoulder/elbow amplitude scales with movement size; wrist/finger motion stays small and
improves precision [S13][S14]. But skilled aiming does not assign one joint per scale: it **co-varies all joints**,
suppressing only the variability that would move the aim [S15]. Fingers alone are the worst pointing effector
(throughput 2.96 bits/s vs 4.1 wrist/forearm) [S16]; adding them to the wrist helps.

**Aiming.** A fast primary movement plus corrections [S17]. The primary **undershoots on purpose** when reversing
costs more than continuing, and the optimal undershoot scales with the person's own variability [S18][S19]; when
overshooting is cheaper, the bias flips [S20]. Corrections start ~100–150 ms after the error is seen, as fast with a
mouse as with the bare hand [S4][S5]. Tracking is **intermittent**: event-triggered corrections, 2–3 per second,
after a ~0.8° deadzone [S2][S3]. Intercepting a moving target relies on continuously updated **prediction** [S21].

**Grip tension.** Co-contraction (antagonists together) stiffens the joint and reduces variability on small targets
[S6]; in tracking, stiffness and corrective gain add up [S1]; co-contraction rises after errors and falls with
learning [S7][S22]. Under mental pressure, mouse users raise grip force +51%, click force +40% and wrist-flexor
EMG +140%, with a small effect on accuracy and a large one on tempo [S8]. Physiological tremor peaks at 8–12 Hz and
its frequency is set by stiffness/mass [S23]; an anchored hand trembles 2–5× less than an unsupported one [S24].

**Shooting sports.** Elite shooters fire only in a sustained stable hold; triggering stability explains 24.5% of
score variance in air rifle [S25][S26]. For moving targets, 7–20 ms timing precision is achievable without a full
stop [S21]. A click can move the pointer (finger enslaving; the "Heisenberg effect") [S27].

**Learning.** Specificity of practice [S28]; external focus (on the effect, not the muscle) helps learning,
g = 0.58 retention/transfer, and lowers co-contraction [S29] — but one Aim Lab study found no focus effect [S30].
No controlled study shows that aim-trainer practice transfers to a game [S31].

**Gamers.** Pros use the elbow more (elbow/wrist rotation 2.95 vs 1.22) and more pad (1479 vs 473 cm²) [S32]; a
dual-sensor study found expertise and sensitivity shape wrist use [S33]. Pros differ from amateurs in perceptual
noise and motivation, not motor noise (Yoon 2025) [S34]. Performance is flat across ~20–80 cm/360 [S35].

---

## 4. The simulation

A human motor model plays the real Workshop `.sce` files on Lakaim's engine (`web/scripts/humanbot/`; how to run:
[backend/evals/humanbot](../../backend/evals/humanbot/README.md)).

- **Hand.** Arm (translation of the wrist pivot), wrist yaw (±25°, 11 cm lever), fingers (±1.2/±1.6 cm). The sensor
  reports in the mouse's own frame, which rotates with the wrist, so a pure wrist rotation is a straight line in
  counts and an arm move made with the wrist deviated comes out diagonal unless the brain compensates [S36].
  Movements are split by their size in centimetres; pursuit by hand speed.
- **Control.** ~100 ms visual delay with an efference copy; ~215 ms reaction to new targets; a Fitts-timed primary
  that undershoots (gain 0.96); intermittent corrections (170 ms refractory, 110 ms latency); velocity matching with
  a prediction weight; a click when the estimate says "on it and not sliding". Signal-dependent noise per segment,
  perception noise on the target.
- **Grip, pad, mouse.** Tension sets a stick-slip deadband (normal force = mouse weight + the press a tense grip
  adds, times the pad's static−dynamic friction gap), freezes the fingers above 0.5, stiffens the endpoint, slows
  fast moves and shapes tremor and the click's push. Pads: glass, speed, balanced, control. Mouse 40–120 g.
  Viscose's "tension stop" (rebound + lockout) and a blending cost (delay when the leading segment changes) are
  explicit.
- **Sensitivity 3–160 cm/360**, with players adapted to their sensitivity (anchored hand at high sens, big pad at
  low sens, clutch only at the pad edge). Median performance stays at 80–97% of each map's best across the whole
  range; static clicking accuracy at 25–60 cm/360 is 84–88% (pros 83%, amateurs 76% in [S34]).
- **Audited.** An adversarial review found circularity and bugs; fixes: deficits planted at ~2 SD of a population in
  which every touched parameter varies, perception noise, slower correction loop, efference-copy timing, spectral
  resolution, quantization-aware features, causal click features, label-shuffle null, ablation of the features that
  mirror a planted parameter, and an **alternative world** with different mechanisms (no stick-slip, fixed tremor
  frequency, click push rising with tension, 300 ms refractory, noisier fingers). Clutch checked: every lift at the
  pad edge, sensor silent while lifted.
- **Not covered.** Engine fidelity for Voltaic S5-era maps (new scoring/physics) and SmoothBot Perfected (bot stuck)
  — excluded. No WASD movement (counter-strafe), no gaze, no fatigue, no learning.

Maps: 30, one or two per Viscose S2 subcategory plus four Valorant-style ones (31 Viscose S2 and 21 Voltaic S5.5
Intermediate scenarios were imported for research into `backend/kvk_maps/research/`, separate from the production
catalog).

---

## 5. Results

### E1b — the size of the movements each map asks for [sim-geometry]

Read from the target paths, converted to pad centimetres at 40 cm/360, and compared with the segment ranges
(fingers ≲1.2 cm sideways, wrist ≲5 cm, arm beyond [S10][S36]):

| Map | Viscose class | fingers | wrist | arm |
|---|---|---|---|---|
| Smoothsphere Viscose | Control · Arm | 0% | 17% | **83%** |
| Leapstrafes Control wobin | Control · Wrist | 11% | **89%** | 0% |
| VT Controlsphere Viscose | Control · Wrist | 19% | 24% | **57%** |
| Air Angelic 4 Voltaic Easy | Control · Fingertip | **73%** | 26% | 1% |
| cloverRawControl Viscose 50cm | Control · Fingertip | 33% | 40% | 27% |
| RawControlSphere | Control · Blending | 34% | 42% | 25% |
| Air CELESTIAL No UFO | Control · Blending | 19% | 63% | 19% |
| 1w2ts reload smallflicks / waldoTS | Flick · Micro | **57–64%** | 36–43% | 0% |
| 1w5ts reload | Flick · Stability | 8% | **82%** | 10% |
| kinTS / B180T | Flick · Post-Flick | 0–11% | 40% | **49–59%** |
| VT AngleShot Micro / PeekShot (Valorant) | — | **100%** | 0% | 0% |
| Counterstrafing Floating Heads | Valorant | 8% | 36% | **56%** |

At Viscose's recommended 30–50 cm/360, her Arm, Wrist (Leapstrafes), Fingertip (Air Angelic), Micro and Blending
(RawControlSphere spreads evenly: mix entropy 0.98) classes match the geometry; VT Controlsphere is an arm map
there and cloverRawControl is a blend. Each map has a sensitivity where it stops needing the fingers and one where
it needs the arm — e.g. Smoothsphere leaves the fingers at ~6 cm/360 and needs the arm from ~26; Air Angelic from
~70 and ~290; 1w5ts from 15 and 62.

### E1 — the same with the simulated hand [sim-model]
Across 30 maps × 9 sensitivities: sensitivity explains 72% of the arm share's variance and 76% of the fingers';
the map explains 18%. The wrist is the in-between segment (28% sens, 29% map).

### E2 — which technique failure costs what, on which map [sim-model]

8 players × 22 conditions × 30 maps; cost = drop in kills/min × √accuracy (Voltaic S5 clicking) or time on target,
against the same player without the deficit, same target sequence; deficits ≈ 2 population SDs.

| Map (class) | Biggest costs |
|---|---|
| Smoothsphere (Control·Arm) | too little prediction −49%, slow correction −13%, poor reading −10% |
| VT Controlsphere Viscose (Control·Wrist) | too much prediction −35%, slow correction −20% |
| Leapstrafes (Control·Wrist) | too much prediction −23%, too little −19%, slow correction −11% |
| Air Angelic 4 (Control·Fingertip) | too much prediction −17%, slow correction −17% |
| cloverRawControl (Control·Fingertip) | slow correction −31%, too much prediction −13% |
| RawControlSphere (Control·Blending) | micro noise −12%, finger noise −8% |
| Ground Plaza Sparky (Reactive·Control) | too little prediction −21%, flick noise −12%, **segment handoff −11%** |
| Plink Palace (Reactive·Speed) | too little prediction −28%, too much −18%, slow correction −15% |
| Air Pure (Reactive·Reading) | too much prediction −21%, slow correction −12%, no fingers −12% |
| voxTargetSwitch 2 (Flick·Speed) | nothing above −5% |
| 1w5ts reload (Flick·Stability) | loose grip −10%, death grip −8%, flick noise −8% |
| 1w2ts reload smallflicks (Flick·Micro) | **finger noise −7%**, loose grip −6% |
| B180T (Flick·Post-Flick) | too little prediction −45% |
| Bounceshot (Click·Reading) | too little prediction −70%, loose grip −16%, over-confirming −14% |
| 1w3ts Pasu Perfected Micro (Click·Precision) | too little prediction −28%, micro noise −11%, loose grip −11% |
| VoxTS Click (Click·Stability) | finger noise −10%, too little prediction −10% |
| psalmTS Viscose Click / Floating Heads Viscose (Click·Stability) | too little prediction −67% / −62% |
| Flux Valorant Reflex Flick | **deep underflick −54%**, vertical −26%, **tension stop −18%** |
| VT AngleShot Micro Valorant | too little prediction −26%, finger noise −14%, vertical −12% |

The share of a map's total cost taken by its top deficit ("isolation") ranges 0.11–0.65, median ≈ 0.33: **every map
trains a mixture**. Shooting while sliding never cost more than 6%; over-confirming cost up to 14%. A deep underflick
is cheap on static maps and catastrophic when targets expire (Flux: −54%), which is the science's "undershoot when
reversing costs more" turned around: under time pressure, falling short is the costly error [S18][S20].

### E3 — can the recorder read the deficit? [sim-model]

16 players (3–160 cm/360, grips, skills all varying) × 22 conditions × 6 maps; leave-one-player-out classifier on
features of the raw counts (tier A) or counts + target positions (tier B).

| Question | Mouse only | + targets |
|---|---|---|
| Which of 22? One map, blind | 6–16% | 6–18% |
| Which of 22? Battery of 6 maps, blind | 23% | 22% |
| Which of 22? Battery, vs the player's own baseline | **44%** | **48%** |
| Same without the features that mirror a planted parameter | 18% / 38% | |
| Labels shuffled (null) | 6% (chance 5%) | |

"Does this player have X?" — AUC, blind, battery; range over three worlds (base, alternative mechanisms, equipment
varying):

| Readable (AUC ≥ 0.75) | Usable with history (0.6–0.8) | Not readable (≈ 0.5–0.7) |
|---|---|---|
| too little prediction 0.84–0.93 · flick short 0.85–0.91 · flick past 0.75–0.84 · shooting while sliding 0.72–0.87 · over-confirming 0.71–0.83 · slow correction loop 0.70–1.00 · too much prediction 0.63–0.88 | tension stop 0.60–0.82 · death grip 0.64–0.75 · loose grip 0.57–0.88 · flick noise 0.59–0.83 · finger / micro noise 0.56–0.74 | reaction 0.48–0.69 · reading noise 0.58–0.74 · palm grip (no fingers) 0.55–0.80 · vertical 0.38–0.73 · arm noise 0.34–0.67 · segment handoff 0.50–0.71 · arm/wrist blend 0.46–0.58 · jerky pursuit 0.43–0.69 |

(16 players per class: AUC standard error ≈ 0.07–0.10.)

### E4 / E6 — grip tension [sim-model]
Performance against tension is flat-topped: best at 0.4–0.6 in the base world, dropping 10–35% only at the extremes
(Bounceshot, Air Angelic, 1w2ts). An unseen player's tension is estimated with R² 0.36–0.62 and "too loose vs too
tight" told apart in 75–97% of cases — **in the base world only**. In the alternative world the estimate collapses
(R² ≈ 0, 67–82%) and the features that follow tension flip sign (stick-slip zeros +0.82 → −0.35). The inverted U
itself moves (best 0.5–1.0): it is largely built by the stick-slip assumption.

### E7 — mousepad and mouse weight [sim-model]
All pad × weight × tension combinations reach 84–97% of each map's best. Tension 0.35 wins on every pad. Worst: a
45 g mouse with a loose grip on glass. On glass, wide flicks (Counterstrafing Floating Heads) did best with high
tension — stopping power. The pad's and the weight's traces in the counts are small and overlap with tension's.

---

## 6. Claims checked

Cross-checked by an independent reviewer with only the evidence in hand (science review, benchmark reports,
simulation results). E1 segment shares are partly circular (they follow the model's allocation); only E1b is
model-free. E2 gaps of a few points are not meaningful; −50% vs −10% is.

| # | Claim (who) | Science | Simulation | Verdict | Confidence | What it means for training |
|---|---|---|---|---|---|---|
| 1 | The muscle-group classes (Arm/Wrist/Fingertip/Blending) isolate a body part (Viscose) | Amplitude decides recruitment [S13][S14], but skilled aiming co-varies all joints [S15]; Viscose: "no scenario isolates one group" | E1b at 40 cm/360 matches 3 of 5 (Smoothsphere arm 83%, Leapstrafes wrist 89%, Air Angelic fingers 73%); VT Controlsphere is an arm map, cloverRawControl a blend. Segment noise costs ≤ −9% there; prediction and correction dominate | Partly | Medium | The label means "the movement scale this map asks for at the recommended sens", not "this segment is your bottleneck". "Wrist" may name the segment that *starts* the correction |
| 2 | "Blending" is a separate skill (Viscose) | No evidence of a distinct handoff ability [S15] | Multi-scale demand is real (RawControlSphere mix 0.98); a handoff/blend deficit costs ≤ −12% and is not readable | Partly (the demand is real) | Low | Use Blending maps as multi-scale practice; don't diagnose "blending" |
| 3 | Arm for big, wrist for medium, fingers for micro (both) | Range-driven split is supported; fingers alone have the worst throughput [S16]; pros' arm/wrist use disputed and sens-confounded [S32][S33] | Joint ranges force the arm above ~5 cm (geometry); the rest is the model's rule | Partly | Medium (ranges) / Low (precision) | It is a range constraint, not a precision ranking: fingers add freedom for small (vertical) nudges, they don't reduce noise |
| 4 | Relax the grip; there is a sweet spot (Voltaic, Viscose) | Optimum above zero [S1][S6]; stress adds excess and slows tempo [S8]; co-contraction falls with learning [S7] | Flat-topped curve, best 0.4–0.6, but it moves to 0.5–1.0 under other mechanisms | Partly | Medium (sci) / Low (sim) | Coach "drop the stress-driven excess, match tension to the task"; never give a tension number |
| 5 | Tension release beats tension stop (Viscose; Voltaic "brake in the last third") | Indirect: a longer deceleration leaves time for visual control [S17]; but end-of-move stiffness helps stability [S6] | Tension stop costs up to −18% on reflex maps, AUC 0.60–0.82 — because the model builds it in | Partly | Medium | Coach an early, gradual deceleration; explain it by the visual window, not by "relaxing" |
| 6 | Underflick beats overflick (both) | Supported when reversing costs more; optimal size scales with one's own scatter [S18][S19][S20] | Overflick up to −29%; a deep underflick −54% when targets expire | Supported (slight), contradicted (deliberate large) | High | Aim for a small undershoot scaled to your own scatter; flag habitual deep underflicks on timed targets |
| 7 | "Be reactive, not predictive" (Voltaic) | Unsupported as worded: ~100 ms latency means pure reaction always lags; interception uses updated prediction [S4][S21] | Too little prediction is the largest deficit anywhere (−70%); too much costs up to −35% on reactive maps | Contradicted literally; right as "don't guess reversals" | High | Train short-horizon velocity matching: predict the speed, react to the turn |
| 8 | Shoot only when stopped vs shoot through (Voltaic, Lorys) | Static precision: fire in the stable hold [S25][S26]; moving targets: 7–20 ms timing without a stop [S21]; the commonest failure is not clicking while already on target (48%, Warburton 2023) | Shooting through ≤ −6%; over-confirming up to −14% | Partly: hesitating costs more | Medium | Default to "click when on target, even moving"; full stops only for static micro-precision |
| 9 | Smoothness is a separate trainable skill (Viscose, Voltaic) | Weak: measurable, rises as submovements blend; smoother ≠ more accurate [S2] | Jerky pursuit ≤ −15% and not readable (AUC 0.43–0.69); jerkiness comes from prediction errors | Contradicted as a skill; supported as a symptom | Medium | Report smoothness as an output; fix the prediction and correction behind it |
| 10 | Sensitivity changes which body part a map trains (Viscose) | Supported [S32][S33][S35] | E1b thresholds (Smoothsphere 6/26 cm, Air Angelic ~70/290 cm); sens explains 72–76% in E1 | Supported | High | Compute each map's segment demand from the player's cm/360. Backs Viscose's "Fingertip invalid slower than 50 cm" |
| 11 | Vertical is a weak axis (coaches; palm grip) | Partly: horizontal fastest on a mouse; different joints and anisotropy [S11][S12]; stress widens groups vertically | Vertical costs up to −26% (assumed mechanism); AUC 0.38–0.73 | Partly | Low–Medium | Measure error per axis on maps with vertical demand; don't blame the grip without data |
| 12 | Isolated aim-trainer technique transfers to the game (implicit) | No direct evidence; transfer ∝ similarity [S28][S31] | Not modelled; game-like maps are broad mixtures | Untestable here | Low | Prefer game-similar transfer phases; measure transfer on the player's own matches |
| 13 | Equipment matters (community) | Partly: mass U-shape [S9] | All combinations within 84–97%; worst = 45 g + loose grip on glass | Partly, second order | Low–Medium | Record gear as metadata; don't diagnose it |
| 14 | Benchmark categories isolate techniques (both) | Specificity argues against clean isolation | Isolation 0.11–0.65, median 0.33; too little prediction dominates five different families | Contradicted as isolation; partly true as emphasis | Medium | A category score is a mixture: diagnose from movement features with the player's own baseline |
| 15 | A low Fingertip score means weak fine control (Viscose) | Finger control is noisy (8–10 Hz steps) but whether it limits the score is unknown | On Air Angelic and cloverRawControl, correction loop and over-prediction cost most; finger noise is not the top cost | Partly / contradicted | Low–Medium | Check the correction latency first |

**Not a primary dimension:** the body part itself. It enters only through the movement scale (sensitivity ×
geometry). **Gap:** voxTargetSwitch 2 (Flick Speed) responded to no deficit above −5%; whatever limits it (peak
speed, visual search) is missing from the deficit set or saturated.

---

## 7. What the recorder must capture (and what it misses today)

`lakaim-recorder` writes every `WM_INPUT` mouse event with its QPC timestamp, `dx`, `dy`, button flags and device
flags (Parquet), at the mouse's full rate since 0.3.3. DPI and in-game sensitivity are optional fields of the
session. That covers tier A. What the research says is missing:

1. **DPI must be mandatory.** Every body-part statement goes through centimetres on the pad (§5 E1b). Without DPI
   the counts are angles only. Add a 10-second ruler drill in the trainer ("move the mouse 10 cm") to verify it.
2. **Movement keys.** Valorant accuracy depends on stopping before the shot (counter-strafe; Woohoojin's
   "deadzone" is a movement technique [B4]). Register the keyboard in the same raw-input sink and keep **only**
   W/A/S/D, Ctrl, Shift and Space (a whitelist; every other key dropped at the source). Then "shot while
   still moving", "counter-strafe timing" and "peek → stop → shoot" become measurable per duel.
3. **Gear, by asking.** Two questions (pad: glass/speed/balanced/control; mouse weight) and grip style. E7: the
   traces are too faint to infer and they overlap with tension's.
4. **History is part of the measurement.** E3: comparing a player with their own past doubles what can be read
   (23% → 44%). Store per-player feature baselines per map type and per sensitivity, not only population norms.
5. **Calibration drills, because one sensor cannot tell the joints apart.** No study has classified the moving
   segment from a single sensor; only dual-sensor mice or motion capture did [S32][S33]. In the simulation, the
   noise of a specific segment was not readable (AUC ≈ 0.5). A 2-minute trainer drill — "arm only", "wrist only",
   "fingers only" sweeps and micro-holds — gives each player's own signature (amplitude, speed profile, settling
   frequency, yaw coupling) to anchor later recordings. Optional later: webcam hand pose during trainer sessions
   as ground truth.
6. **What not to claim** until validated on real recordings: grip tension, which segment is noisy, vertical
   weakness, blending.

---

## 8. The ingestor this points to

```
ranked + DMs (recorder) ─► duels with enemy boxes (existing) + keys (new)
   ─► per-duel technique readings on six dimensions (below), each with a confidence from E3
   ─► compare with the player's own history and with the population at the same sensitivity
   ─► one focus (two at most)
   ─► maps chosen by: the dimension's cost row in E2 (the map must punish that failure)
                      × the movement sizes in E1b at the player's cm/360 (the right body part)
   ─► routine: warm-up → isolate → overload → transfer (Valorant-like) → re-measure in the next recordings
```

The six dimensions that explain the E2 matrix, and what can be read today:

| Dimension | What fails | Readable from | Trains it (E2) |
|---|---|---|---|
| **Reading the target** (prediction) | chases where the target was / bets on a reversal that doesn't come | counts + targets, strong | Bounceshot, psalmTS Click, Floating Heads Viscose, Air CELESTIAL (too little); VT Controlsphere, Leapstrafes, Air Pure (too much) |
| **Correction loop** | late, sparse corrections | counts, strong | cloverRawControl, VT Controlsphere, Air Angelic, Plink Palace |
| **Flick extent** | stops short / past | counts, strong | Flux Reflex Flick, kinTS (short); kinTS, Pasu Reload (past) |
| **Click timing** | shoots while sliding / waits too long | counts + clicks, strong | Bounceshot, CatClick, Flux (over-confirming) |
| **Fine control** | noisy micro, small targets | weak (history needed) | VT AngleShot Micro, 1w3ts Pasu Micro, RawControlSphere, VoxTS Click, 1w2ts smallflicks |
| **Grip and stopping** | loose / tense / tension stop | weak, not validated | 1w5ts reload, Bounceshot (loose); VT Controlsphere, Flux (tense); Flux, PeekShot (tension stop) |

---

## 9. Explaining it without the math

Today's explanations lead with measures (degrees, °/s, rates). The science of feedback points the other way:
external focus (the effect, not the muscle) [S29], and less frequent, summarized feedback for retention [S37]. Every
finding the ingestor reports should follow one card:

1. **What happened**, in game terms, with a count instead of a statistic: *"In 9 of your 14 duels against a
   strafing enemy, your crosshair kept going the old way after he changed direction."*
2. **Why**, in one sentence about the hand, with the confidence said plainly: *"Your hand is betting on where he'll
   be instead of following him. (We're fairly sure: this shows up clearly in recordings.)"*
3. **What to do**, one cue on the effect: *"Let the head come back to your crosshair, then follow it."*
4. **The drill**, a map and what to watch: *"VT Controlsphere Viscose, 3 runs. Watch for the moment he turns: you
   should react, not guess."*
5. **How you'll know it worked**: *"Next ranked: fewer duels where you overshoot a strafe."*

Numbers stay one tap away ("see the data"). Confidence comes from §5 E3: "we're sure" (AUC ≥ 0.8), "likely"
(0.65–0.8), and below that the finding is not shown, or is shown as a question ("Do you grip harder in clutches?").

---

## 10. Open questions and the cheapest way to settle each

1. **Can wrist vs arm be read from one sensor in real players?** Tape a second cheap mouse behind the main one
   (the rear-sensor method of [S36]) or film the wrist at 240 fps with markers; record the owner on the 6-map
   battery at 2–3 sensitivities; test the stroke-extent and yaw-coupling features against that ground truth.
2. **Does grip tension leave a consistent mark in the counts, and in which direction?** The two simulated worlds
   disagree. Same map in instructed relaxed / normal / tight blocks (optionally a ~US$10 force sensor on the mouse
   sides), across days and pads; keep only the features whose direction holds.
3. **How much do real players vary in prediction and correction latency?** Fit lag/lead per strafe and the latency
   to the first correction on the owner's Smoothsphere, Air Pure and Bounceshot runs, then on other players: real
   SDs recalibrate every E2 ranking and every E3 threshold.
4. **Does trainer practice transfer to the game?** A single-case ABAB on the owner: two-week blocks on one dimension
   (e.g. prediction) against a control block, measured on a game-like Lakaim map and on match headshots and time to
   kill.
5. **What limits Flick Speed maps, and does tension release beat tension stop in real hands?** Split the owner's
   1w2ts and voxTargetSwitch recordings into reaction, primary, correction and dwell (Warburton's phases); compare
   blocks with an instructed early deceleration against a hard stop (score, velocity-profile asymmetry, jitter
   100–300 ms after the peak).

---

## Sources

Science
- [S1] Selen, Beek & van Dieën 2006, J Neurophysiol, doi:10.1152/jn.00552.2006
- [S2] Miall, Weir & Stein 1993, J Mot Behav, doi:10.1080/00222895.1993.9941639
- [S3] Gollee et al. 2017, J Physiol, doi:10.1113/jp274288; Loram/Gollee intermittent control PMC3043535
- [S4] Brenner & Smeets 2003, Spatial Vision, doi:10.1163/156856803322467581
- [S5] Smeets, Oostwoud Wijdenes & Brenner 2016, Motor Control 20:137
- [S6] Gribble et al. 2003, J Neurophysiol 89:2396
- [S7] Osu et al. 2002, J Neurophysiol, doi:10.1152/jn.2002.88.2.991
- [S8] Visser et al. 2004, Ergonomics, doi:10.1080/00140130310001617967
- [S9] Chen et al. 2012, Eur J Appl Physiol, doi:10.1007/s00421-011-2198-3; mouse mass in gamers, Applied Ergonomics 2022; HFES 2022, doi:10.1177/1071181322661516
- [S10] Ryu et al. 1991 (wrist ROM); Sako et al. 2017, doi:10.1080/10803548.2016.1275140
- [S11] Charles & Hogan 2011, J Biomech, doi:10.1016/j.jbiomech.2010.11.016; Formica et al. 2012, doi:10.1152/jn.01014.2011
- [S12] Gordon, Ghilardi & Ghez 1994, Exp Brain Res, doi:10.1007/bf00241415
- [S13] Lacquaniti et al. 1987, J Neurosci 7:819
- [S14] Schillings et al. 1996, J Mot Behav, doi:10.1080/00222895.1996.9941749
- [S15] Scholz, Schöner & Latash 2000, Exp Brain Res, doi:10.1007/s002210000540
- [S16] Balakrishnan & MacKenzie 1997, CHI, doi:10.1145/258549.258764
- [S17] Elliott et al. 2010, Psychol Bull, doi:10.1037/a0020958; Meyer et al. 1988, doi:10.1037/0033-295X.95.3.340
- [S18] Engelbrecht et al. 2003, Psychol Sci, doi:10.1111/1467-9280.03431; Worringham 1991, doi:10.1080/00222895.1991.9941595
- [S19] Lyons et al. 2006, Exp Brain Res, doi:10.1007/s00221-006-0426-6
- [S20] Oliveira, Elliott & Goodman 2005, Motor Control, doi:10.1123/mcj.9.1.101
- [S21] Brenner & Smeets 2011, Hum Mov Sci, doi:10.1016/j.humov.2010.12.007; 2015, J Vis, doi:10.1167/15.3.8
- [S22] Franklin et al. 2008, J Neurosci, doi:10.1523/jneurosci.3099-08.2008; Burdet et al. 2001, Nature, doi:10.1038/35106566
- [S23] Lakie et al. 2015, J Physiol, doi:10.1113/jp270464; Joyce & Rack 1974, PMC1331021
- [S24] Physiological tremor ranges (finger at rest ~30 µm, ×2 hand extended, ×4–5 arm extended); Halliday et al. 1999
- [S25] Konttinen, Landers & Lyytinen 2000, Scand J Med Sci Sports, doi:10.1034/j.1600-0838.2000.010003169.x
- [S26] Lang & Zhou 2024, Sports Biomech, doi:10.1080/14763141.2022.2055627
- [S27] Wolf, Gugenheimer et al. 2020, CHI ("Heisenberg effect"); Zatsiorsky, Li & Latash 2000, doi:10.1007/s002219900261
- [S28] Proteau et al. 1992, QJEP, doi:10.1080/14640749208401298
- [S29] Chua et al. 2021, Psychol Bull, doi:10.1037/bul0000335
- [S30] Lamers James & O'Connor 2023, PLOS ONE, doi:10.1371/journal.pone.0288937
- [S31] Rogers et al. 2024, Front Sports Act Living, doi:10.3389/fspor.2024.1309991 (KovaaK's reliability, not validity)
- [S32] Park et al. 2021, CHI ("Secrets of Gosu"), doi:10.1145/3411764.3445217
- [S33] Kim et al. 2024, CHI (dual-sensor mouse), doi:10.1145/3613904.3642797
- [S34] Yoon et al. 2025, IJHCS (pros vs amateurs, perceptual vs motor noise)
- [S35] Boudaoud, Spjut & Kim 2022, arXiv:2203.12050; IEEE ToG 2023, doi:10.1109/TG.2023.3293692
- [S36] Kim, Lee, van Gemert & Oulasvirta 2020, CHI (sensor position, mouse rotation), doi:10.1145/3313831.3376735
- [S37] Schmidt & Wulf 1997, Human Factors, doi:10.1518/001872097778667979
- Also used: Harris & Wolpert 1998 (doi:10.1038/29528), Flash & Hogan 1985, Schmidt et al. 1979, Vallbo & Wessberg 1993 (PMC1143891), Martín et al. 2021 TOCHI (doi:10.1145/3461836), Donovan et al. 2022 (doi:10.3389/fnhum.2022.979293), Warburton et al. 2023 (doi:10.1093/pnasnexus/pgad249), Whisenand & Emurian 1995 (CHI), Buskerud et al. 2022 (doi:10.3389/fpsyg.2022.894169).

Benchmarks and coaches
- [B1] Viscose: "The new best way to train your aim", rin-site.pages.dev/resources/viscbenches; "The Viscose Benchmarks, Explained" (youtube fQ4nR8vfSLI); S1/S2/Entry sheets; KovaaK's benchmark API ids 686–688, 2335–2338, 2477
- [B2] Voltaic S5.5 benchmark, voltaic.gg/benchmarks/kovaaks_s5_5; energy calculation, github.com/VoltaicHQ/energy-calculation
- [B3] Viscose, Tension Management Guide (youtube 9JoDMDXVTcg); rin-site.pages.dev/resources/tension, /flick, /smoothness; Voltaic, fix-overflicking, reactive-tracking, aim-faq
- [B4] Woohoojin's deadzone drill (dotesports.com coverage)
