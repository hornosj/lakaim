# Simulation results — human motor model playing real KovaaK's maps (2026-12-01)

## The model (web/scripts/humanbot)
- Hand: arm (shoulder+elbow translation of the wrist pivot), wrist yaw (radial/ulnar, ±25°, lever 11 cm), fingers (±1.2 cm x, ±1.6 cm y). The sensor reports displacement in the mouse frame (rotates with the wrist). Arm plan compensates only part of the mouse rotation (rotationComp 0.85).
- Allocation of a submovement: by amplitude in cm on the pad (fingers below ~0.6 cm horizontal / 0.9 vertical, wrist to ~5 cm, arm beyond), clipped by ranges; vertical has no wrist. Pursuit: fingers for slow hand speeds (<1.5 cm/s), wrist share falls with speed, arm takes the rest. One duration per submovement (slowest segment with >10% share: finger 80, wrist 100, arm 140 ms).
- Noise: signal-dependent (Schmidt/Harris-Wolpert) per segment + floor; direction noise; vertical multiplier; perception noise on target position (0.08 r) and velocity (10%), OU-correlated 60 ms.
- Controller: visual delay ~100 ms + efference copy (Smith predictor); reaction ~215 ms for new targets, ~130 ms planning for already-visible ones; Fitts-timed primary with gain 0.96 (undershoot); intermittent corrections (refractory 170 ms, latency 110 ms); pursuit = velocity matching with prediction weight 0.8; click when estimated error < 0.75 r and relative speed < 25°/s.
- Grip tension (0..1): stick-slip deadband (normal force = mouse weight + 150 g·tension²; × static−dynamic friction gap of the pad), finger freezing above 0.5, impedance (endpoint noise ×1.25 at loose, ×0.9 at tight), slower fast moves above 0.45, tremor amplitude rises then flattens and frequency 8→12 Hz with tension, click displacement (−: looser = more; alternative +: tenser = more).
- Equipment: pads glass/speed/balanced/control (μs/μd 0.22/0.18, 0.42/0.30, 0.55/0.40, 0.75/0.55); mouse 40–120 g (U-shaped endpoint noise, min 70 g; heavier = slower; lighter = bigger click push).
- "Tension stop" (Viscose): rebound at the end of the flick + lockout before the micro. Handoff delay when the leading segment changes (blending cost).
- Sensitivity 3–160 cm/360, players adapted to their sens: tremor/floors/stiction scale with √(cm360/40) (anchored hand at high sens), pad/arm range grows at low sens (up to ±45 cm × ±20 cm), clutch (lift 180 ms, sensor silent, re-centre) only at the pad edge (verified: 100% of lifts at the edge, 0 counts while lifted).
- Engine: Lakaim's .sce engine (web/src/trainer/sce.ts) running the real Workshop files; aim point = head when the head pays more, wall occlusion respected. Not faithful for Voltaic S5-era maps (new scoring/physics) and SmoothBot Perfected (bot stuck in a corner) — excluded.
- Calibration: at 25–60 cm/360, static clicking accuracy 84–88% (Yoon et al. 2025: 75.6% amateurs, 83.0% pros); median performance across 30 maps 80–97% of each map's best sensitivity over the whole 3–160 cm range (worst: tiny-target micro maps at 3 cm, wide-arc tracking at 160 cm).
- Adversarial review (other agent) found: circularity (allocation constants decide E1; tension mechanisms mirror tension features), deficits outside population range, correction rate too high, no perception noise, efference-copy duration bug, Welch resolution, quantization-driven zero counts, non-causal click features. All fixed or answered: deficits now ~2 population SD with variance on every touched parameter; refractory 170 ms; perception noise; efference fixed; spectrum on contiguous windows with fine bins; "excess zeros" only where ≥1.5 counts/ms; causal shot speed; ablation + label-shuffle null; a robustness world with alternative mechanisms (no stiction, fixed tremor 10 Hz, click push rising with tension, refractory 300 ms, latency 150 ms, fingers noisier than wrist).

## E1 — which segment each map demands (simulated hand, 30 maps × 9 sensitivities × 3 seeds)
Variance of the segment share explained by sensitivity vs by map: arm 72% vs 18%; fingers 76% vs 18%; wrist 28% vs 29%.
Examples (segments carrying ≥30% of motion): Smoothsphere F at 3–8, WF at 15–40, AW 60–100, A 160; Air Angelic F up to 60 cm; 1w5ts F ≤15, WF 25, AW 40–60, A ≥100; Leapstrafes F ≤15, WF 25–40, W 60, AW ≥100.

## E1b — model-free: movement sizes the maps ask for (from target paths), and the segment whose range fits them at 40 cm/360 (fingers ≤1.2 cm, wrist ≤5 cm, arm beyond)
| map | Viscose/Voltaic claim | finger | wrist | arm |
|---|---|---|---|---|
| Smoothsphere Viscose | Control·Arm | 0% | 17% | 83% |
| Leapstrafes Control wobin | Control·Wrist | 11% | 89% | 0% |
| VT Controlsphere Viscose | Control·Wrist | 19% | 24% | 57% |
| Air Angelic 4 Voltaic Easy | Control·Fingertip | 73% | 26% | 1% |
| cloverRawControl Viscose 50cm | Control·Fingertip | 33% | 40% | 27% |
| RawControlSphere | Control·Blending | 34% | 42% | 25% (mix entropy 0.98) |
| Air CELESTIAL No UFO | Control·Blending | 19% | 63% | 19% (0.83) |
| 1w2ts reload smallflicks | Flick·Micro | 57% | 43% | 0% |
| waldoTS | Flick·Micro | 64% | 36% | 0% |
| 1w5ts reload | Flick·Stability | 8% | 82% | 10% |
| kinTS / B180T | Flick·Post-Flick | 0–11% | 40% | 49–59% |
| VT AngleShot Micro / PeekShot (Valorant) | — | 100% | 0% | 0% |
| Counterstrafing Floating Heads | Valorant | 8% | 36% | 56% |
Median movement → cm/360 where it leaves the fingers (>1.2 cm) / needs the arm (>5 cm): e.g. Smoothsphere 6 / 26; Leapstrafes 25 / 104; Air Angelic ~70 / ~290; 1w5ts 15 / 62; VT AngleShot Micro 121 / 506.

## E2 — which deficit costs what on which map (8 players × 22 conditions × 30 maps; performance = kills/min × √accuracy, or time on target; median % change vs the same player without the deficit; deficits ≈ 2 population SD)
Top costs per map:
- Smoothsphere (Arm): no_predict −49%, slow_correction −13%, poor_reading −10%
- VT Controlsphere Viscose (Wrist): over_predict −35%, slow_correction −20%, no_predict −14%
- Leapstrafes (Wrist): over_predict −23%, no_predict −19%, slow_correction −11%
- Air Angelic 4 (Fingertip): over_predict −17%, slow_correction −17%, poor_reading −5%
- cloverRawControl (Fingertip): slow_correction −31%, over_predict −13%, death_grip −7%
- RawControlSphere (Blending): micro_noise −12%, over_predict −9%, finger_noise −8%
- Air CELESTIAL (Blending): no_predict −52%
- Ground Plaza Sparky (Reactive Control): no_predict −21%, flick_noise −12%, over_predict −11%; handoff_delay −11%
- Plink Palace (Reactive Speed): no_predict −28%, over_predict −18%, slow_correction −15%
- Air Pure / Air Voltaic Inv 4 (Reactive Reading): over_predict −21/−14%, slow_correction −12%, no_fingers −12/−10%
- voxTargetSwitch 2 (Flick Speed): nothing above −5%
- 1w5ts reload (Flick Stability): loose_grip −10%, death_grip −8%, flick_noise −8% (isolation 0.11)
- 1w2ts reload smallflicks (Flick Micro): finger_noise −7%, loose_grip −6%, flick_noise −5%
- kinTS (Post-Flick): overflick −29%, flick_noise −21% (very noisy ±25–46)
- B180T (Post-Flick): no_predict −45%
- Pasu Voltaic Reload (Click Reading): no_predict −21%, jerky_pursuit −15%, finger_noise −12%
- CatClick (Click Reading): no_predict −50%, over_predict −13%, poor_reading −11%
- VT Bounceshot (Click Reading S1): no_predict −70%, loose_grip −16%, over_confirm −14%
- 1w3ts Pasu Perfected Micro (Click Precision): no_predict −28%, micro_noise −11%, loose_grip −11%
- VoxTS Click (Click Stability): finger_noise −10%, no_predict −10%, loose_grip −9%
- psalmTS Viscose Click / VT Floating Heads Viscose (Click Stability): no_predict −67/−62%
- Valorant: Flux Reflex Flick heavy_underflick −54%, vertical −26%, tension_stop −18%; VT AngleShot Micro no_predict −26%, finger_noise −14%, vertical −12%; Counterstrafing Floating Heads all ≤ −9%.
Per deficit, max cost anywhere: slow_reaction −12% (Bounceshot); flick_noise −21%; overflick −29%; heavy_underflick −54% (time-limited targets); micro_noise −14%; finger_noise −14%; arm_noise −9%; death_grip −12%; loose_grip −16%; vertical −26%; no_predict −70%; over_predict −35%; jerky_pursuit −15%; shoot_through −6%; over_confirm −14%; slow_correction −31%; poor_blend −12%; no_fingers −12%; tension_stop −18%; handoff_delay −11%; poor_reading −11%.
"Isolation" (share of the total cost taken by the top deficit) 0.11–0.65; median ≈ 0.33: maps train mixtures.

## E3 — can the deficit be read from the recording? (16 players × 22 conditions × 6 maps: Counterstrafing Floating Heads, VT PeekShot Valorant, 1w5ts reload, VT Bounceshot, Smoothsphere, Air Pure; leave-one-player-out shrinkage LDA)
22-way classification, balanced accuracy (chance 5%): blind, mouse only, battery of 6 maps 23% (single map 6–16%); with the player's own baseline 44%; + target positions 22% blind / 48% baseline; without "mirror" features 18% / 38%; labels shuffled 6% (null OK).
Binary AUC (deficit vs none, blind, battery), three worlds [base | alternative mechanisms | equipment varied in population]:
- no_predict 0.84–0.93 | heavy_underflick 0.85–0.91 | overflick 0.75–0.84 | shoot_through 0.72–0.87 | over_predict 0.63–0.88 | slow_correction 0.70–1.00 | over_confirm 0.71–0.83
- tension_stop 0.60–0.82 | death_grip 0.64–0.75 | loose_grip 0.57–0.88 | flick_noise 0.59–0.83 | finger_noise 0.58–0.74 | micro_noise 0.56–0.74
- slow_reaction 0.48–0.69 | poor_reading 0.58–0.74 | no_fingers 0.55–0.80 | vertical 0.38–0.73 | arm_noise 0.34–0.67 | handoff_delay 0.50–0.71 | poor_blend 0.46–0.58 | jerky_pursuit 0.43–0.69
(16 players per class → AUC standard error ≈ 0.07–0.10.)

## E4/E6 — grip tension 0..1 (6 players × 6 maps × 2 seeds)
Performance vs tension: flat-topped, best 0.4–0.6 in the base world (drops of 10–35% only at the extremes on Bounceshot/Air Angelic/1w2ts); in the alternative world the best moves to 0.5–1.0 (the inverted U is largely built by the stick-slip assumption).
Features following tension (Spearman): base world slow_zero_frac +0.82, shot_speed −0.51, speed_cv −0.45; alternative world shot_speed +0.48, slow_zero_frac −0.35 (signs flip).
Estimating tension for an unseen player: base R² 0.36–0.62 (5/6 maps), loose-vs-tight told apart 75–97%; alternative R² −0.5–0.3, 67–82%.

## E7 — equipment (pad × weight × tension, reference player, 5 maps)
All combinations 84–97% of each map's best. Tension 0.35 best on every pad. Worst: light mouse (45 g) + loose grip, especially on glass (84%). Glass on wide flicks (Counterstrafing Floating Heads) does best with high tension (0.7) — stopping power. Equipment traces in features are small and overlap with tension's.
