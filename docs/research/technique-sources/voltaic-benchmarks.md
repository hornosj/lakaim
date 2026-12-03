# Report C — Voltaic benchmarks and technique (subagent, 2026-12-01)

## Benchmark (current: KovaaK's S5.5, voltaic.gg/benchmarks/kovaaks_s5_5; no S6; new site/app 2026-11-20 with Volts 0–100 per scenario, divisions I–IV)
3 categories × 3 subcats × 3 tiers: Clicking (Dynamic, Static, Linear), Tracking (Precise, Reactive, Control), Switching (Speed, Evasive, Stability). Strafe only for "Complete". Names "VT <name> <Tier> S5".
Thresholds (4 per tier → Novice Iron/Bronze/Silver/Gold; Intermediate Platinum/Diamond/Jade/Master; Advanced Grandmaster/Nova/Astra/Celestial):
| Sub | Scenario | Novice | Intermediate | Advanced |
|---|---|---|---|---|
| Dynamic | Pasu | 555/660/745/800 | 770/850/930/980 | 910/1020/1110/1230 |
| | Popcorn | 390/500/600/720 | 600/690/780/860 | 660/770/870/980 |
| | domiClick | 530/640/750/860 | 700/800/920/1010 | 870/980/1080/1175 |
| Static | 1w4ts(N)/1w3ts(I)/1w2ts(A) | 820/915/1010/1110 | 1120/1220/1300/1380 | 1310/1420/1500/1600 |
| | ww5t | 990/1090/1190/1290 | 1310/1400/1490/1560 | 1480/1590/1690/1780 |
| Linear | Frogtagon | 620/740/850/980 | 940/1040/1140/1230 | 1080/1200/1310/1450 |
| | Floating Heads | 375/460/540/640 | 610/690/770/860 | 740/840/930/1050 |
| Precise | PGT | 1900/2325/2775/3050 | 2275/2675/3050/3325 | 2800/3225/3660/4075 |
| | Snake Track | 2400/2750/3125/3425 | 2800/3175/3500/3750 | 3100/3500/3800/4100 |
| Reactive | Aether | 1525/1900/2250/2650 | 2175/2550/2900/3175 | 2750/3200/3550/3875 |
| | Air Angelic | 2550/3000/3450/3850 | 3750/4200/4500/4725 | 4400/4625/4800/4950 |
| | Ground | 2100/2500/2825/3100 | 2550/2850/3100/3350 | 2900/3200/3500/3725 |
| Control | Raw Control | 2125/2550/2975/3450 | 2775/3200/3550/3875 | 3175/3575/3900/4225 |
| | Controlsphere | 1575/1950/2400/2900 | 2750/3175/3525/3825 | 3100/3500/3800/4100 |
| Speed | DotTS | 845/940/1030/1090 | 1110/1180/1230/1280 | 1270/1340/1400/1470 |
| | voxTS | 750/860/950/1060 | 1000/1090/1170/1240 | 1170/1250/1320/1400 |
| | EddieTS | 640/730/810/890 | 880/950/1020/1080 | 980/1090/1190/1280 |
| Evasive | AvasiveTS | 420/490/550/600 | 380/440/500/560 | 510/560/610/670 |
| | FlyTS | 420/460/500/535 | 520/570/610/650 | 540/600/650/690 |
| Stability | ControlTS | 340/380/420/450 | 420/460/485/520 | 450/490/520/550 |
| | Penta Bounce | 290/340/390/445 | 450/490/540/580 | 520/580/620/660 |
S5 design: per clicking subcat one sqrt-accuracy scenario (Pasu, 1wxts, Floating Heads) and one reload scenario (Popcorn, ww5t, Frogtagon; ww5t Int: miss costs 30% ammo, hit refunds 7%). Switching designed for 103 hfov. Some tracking Gauntlet-style.
Energy (github VoltaicHQ/energy-calculation): Novice 100–400, Intermediate 500–800, Advanced 900–1200; piecewise-linear between thresholds, ghost threshold t0−(t1−t0) on non-novice tiers mapped to previous tier's top; extrapolate above top; subcat energy = floor(min(cap, max scenario energies)); overall = harmonic mean of 9 subcats (lower weighted more), need all 9; Celestial uncap.

## Execution advice (Voltaic + creators)
- Flick = initial flick (as close as possible within acceptable margin) + micro-correction. Overflick (crosshair ends on opposite side, must change direction), underflick (same side), line deviations. "Intentionally focusing on under flicking… compensates for human error." Stopping power needs more contraction, tensing may hurt micro-corrections. [UTwn10iBOqY]
- Bardoz method "super fast flick and slow correction"; minigod: evasive switchers flick slower for softer landings, lower tension; Bardoz-style for wide, soft low-tension for short [k01xxJlCkN8]. Intentional underflick: stop in the space before the target → pre-planned correction [PEkz4YncixM].
- Zeonlo static guide 2026: start with arm, let forearm/wrist guide; high tension initial flick, release as approaching, little for micro; fluidity = minimizing pause on each dot; faster flicks can slow visual confirmation → slower flick can give faster overall pace; "cluster farming"; flick = one motion with a threshold point where you start slowing [4cdQpKCCOGM].
- Overflicking guide: causes = full speed whole way, eyes following crosshair not target, tight grip; fix "start braking in the last third" [voltaic.gg/resources/fix-overflicking].
- Viscose tension guide (9JoDMDXVTcg): stepped motion from pressing; lockout; release tension early; independent tension budgets; start track with wrist, transition to arm; ≥2 muscle groups; flicking too fast in tracking games disconnects flick and track.
- FAQ: "Aim to use as little tension as you can"; fingertip grip highest ceiling, finest micro; claw most common. Aim Journey: lower sens → more arm, higher → wrist/fingers; arm aimers generally smoother.
- Smoothness: "no excess movement and continuity of motion from fine control of acceleration/deceleration"; shakiness ← tension ← lack of confidence; discontinuity ← distrust of reading → prediction, or difficulty combining wrist and arm; favor undershooting in every category.
- Reactive tracking: "Match the target's movement instead of chasing it… be reactive, not predictive. Track as if it will never turn, and when it does, react and return smoothly." Underaim (crosshair near opposite edge). Pitfall: overtensing → stuttery/jittery. Reactivity ≠ visual reaction time. Precise: steady without jitter, mostly arm on long strafes. Control: one smooth motion, not micro-jitters, matching speed.
- Dynamic clicking: hit confirmation (track briefly before clicking) vs target leading (flick to a point, let target meet it). Lorys: speed-match strafers, avoid aggressive micros, don't press hard into pad, "aiming discipline": fully land then micro, no spam-click. minigod: under-aim + speed-match on predictable-evasive strafes; instability from inability to match speed.
- No official cross-category diagnosis table. Source-backed: shaky micros after fast flicks ← tension stop/lockout; jittery reactive ← overtensing; non-smooth not shaky ← prediction or poor wrist→arm handoff; good linear but poor vs evasive ← over-prediction; vertical weakness ← palm grip.

## Kinematics research
- Donovan 2022 Frontiers (32 pros/semi-pros, Aim Lab, 120 Hz): sigmoid fit per submovement; peak speed, hypo/hypermetric endpoint, precision, RT, "swipiness" (shot time relative to movement midpoint: 0.5 swipe, ≥1 flick-and-land); higher acuity ↔ shorter RT and more swipe-like; small targets → more undershoot, slower, longer RT.
- Warburton 2023 PNAS Nexus (n=50, 86): phases RT, primary, corrections, click dwell; most common failure (48%) = not clicking in time while already in target; per +1 SD: primary extent −34 ms, its variability +25 ms, peak speed −37 ms, angular variability +60 ms; endpoints vary more in extent than direction.
- Boudaoud/Spjut/Kim 2022: 5th-order 7 Hz Butterworth; start 8°/s, end 4°/s, min 80 ms; submovement count rises with sens.
- Park 2021: elbow/wrist 2.95 vs 1.22; pros less "force inefficiency"; forearm EMG no difference shooting vs not.
- Kang/Kim 2024 CHI dual-sensor: expertise and sens impact wrist-aiming; more wrist ↔ workload.
- Yoon et al. 2025 IJHCS (10 pros vs 10 am): completion 515 vs 568 ms; accuracy 83.0 vs 75.6%; gaze RT 132 vs 170; motor RT 161 vs 162 (no diff); motor noise not noticeably lower in pros — differences in perceptual noise and motivation.
- Listman 2021 (7174 Gridshot): hits/s improved, hit rate little. Rogers 2024: KovaaK's metrics ICC > 0.9. Ham & Boudaoud 2026 arXiv 2604.20673: wavelet overlapping-submovement detection.
