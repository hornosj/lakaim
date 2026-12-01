# Report A — Biomechanics & motor control of mouse aiming (subagent, 2026-12-01)
[S] = stated by source; [I] = inference.

## Joint contributions / sensor frame
- Wrist radial/ulnar ~15–25° during mouse pointing (anatomical 30–40°) [S Kim 2020 citing Burgess-Limerick 1999, Chaparro 2000]. Mouse yaw up to ~60° with shoulder/elbow [S Kim 2020]. Ulnar deviation 17.6° with mouse vs 1.8° without [S].
- Park et al. 2021 "Secrets of Gosu" (CHI, CS:GO, mocap 240 Hz): elbow/wrist rotation ratio pros 2.95±2.21 vs amateurs 1.22±0.78 (p=.04); sens pros 0.91 vs am 2.03; pad area 1479±845 vs 473±604 cm²; last-submovement yaw velocity higher in pros, disappears when normalised by sensitivity. Time enemy-appearance→first shot ~427–505 ms.
- Kim et al. 2024 CHI (dual-sensor mouse): W-index (slope of wrist angular velocity vs lateral mouse speed); mouse-yaw-estimated wrist velocity vs mocap R²>0.94; pros +20.2% W-index; W-index rises with sensitivity; more wrist ↔ more pad force.
- Sensor reports translation in the mouse-body frame: pure rotation about a body-fixed pivot = straight line in counts (verified; Kim 2020 model). Kim 2020 (6 players, AimBooster): rear sensor dX = 0.56 × front dX (R² .79), dY identical (1.01) → effective lateral pivot ~13 cm behind mouse centre [I] (between wrist 6–10 cm and elbow 30–35 cm). Lateral motion dominated by rotation about proximal pivots, forward/back not.
- Curvature sources [I]: multi-joint blends with different timing; accumulated yaw rotating later pad-straight pushes (Lee & Bang 2015 two-sensor mouse corrected "coordinate disturbance": −37% gesture errors [S]); finger flexion + lateral motion. Sensor position matters: centre sensor gives TP +11–14%, path deviation −20–23% [S Kim 2020].
- Axes [I]: with pronated forearm, wrist flexion/extension moves hand out of pad plane; lateral = radial/ulnar + forearm swing; forward/back = finger flexion (claw/fingertip), elbow and shoulder flexion.

## Bandwidth / control
- Langolf et al 1976: finger 38, wrist 23, arm 10 bits/s (considered inflated). Balakrishnan & MacKenzie 1997: finger MT 927 ms TP 2.96 err 8.8%; wrist 725/4.08/5.0%; forearm 741/~4.1/4.0%; thumb+index pinch 662/~4.5/5.6% — finger alone worst (tremor, low stability). Gamers mouse TP 4–7 bits/s [Kim 2020].
- Vallbo & Wessberg 1993: slow finger movements are not smooth — 8–10 Hz velocity discontinuities (steps every 100–125 ms), bigger steps for faster movements; wrist 6–12 Hz modulation.
- Mechanical-reflex resonance: finger 15–30 Hz, wrist 8–12 Hz, elbow 3–5 Hz; added inertia lowers it [Halliday 1999].
- Harris & Wolpert 1998 signal-dependent noise; Schmidt 1979 We ≈ a + b·A/MT; Flash & Hogan minimum jerk (peak v = 1.875 A/T); Meyer 1988 optimized submovements. Boudaoud et al: FPS submovement parser (lowpass 7 Hz, start >8°/s, end <4°/s, min 80 ms); submovement count rises with sensitivity; optimum sens 20–80 cm/360.
- Online corrections with a mouse start 100–150 ms after a jump [Brenner & Smeets 2003]; range across studies 105–330 ms.
- Intermittency: 2–3 discrete responses/s to unpredictable stimuli; refractory ~350 ms (1st-order system), ~550 (2nd-order) [Loram/Gollee]; tracking unpredictable targets degrades above 1–2 Hz; Miall 1993: intermittent corrections band 0.5–1.8 Hz, error dead-zone ~0.8° visual angle. Martín et al. 2021 TOCHI: intermittent-control fit to mouse data, neuromuscular 1/(0.05s+1)², min open-loop interval ~50 ms, event-triggered by prediction error.
- Smooth pursuit latency ~100 ms; catch-up saccades; hand tracking raises pursuit gain [Niehorster 2015].
- Aim Lab (Donovan 2022): skill ↔ shorter RT, faster peak speed, better precision, less "swipiness". Warburton 2023 PNAS Nexus: FPS look movements kinematically ≈ cursor pointing; practice −70 ms RT.

## Grip tension / co-contraction
- Gribble et al. 2003: smaller targets → more co-contraction, less trajectory variability, better endpoint accuracy; co-contraction declines with practice. Selen 2005: co-activation reduces variability only if stiffness rises faster than signal-dependent noise. Fatigue lowers co-contraction → more endpoint variability.
- Visser et al. 2004 (mouse): precision demands → grip force +51%, click force +40%, wrist-flexor EMG +21%; mental pressure larger effects, mostly on tempo.
- Tremor: frequency rises with stiffness (Joyce & Rack 1974, up to ~12 Hz); amplitude rises with force up to ½–¾ max then falls; hand tremor peak ≈99% predictable from resonance; slow voluntary movement raises tremor size and lowers its frequency (thixotropy; Lakie 2012/2015). Fatigue raises 8–12 Hz peak; mental stress raises amplitude and lowers frequency; caffeine weak/dose-dependent.
- Physiological tremor: ~30 µm finger at rest, ×2 hand extended, ×4–5 arm extended; hand tremor RMS 50–200 µm at 8–12 Hz. At 1600 DPI 1 count = 15.9 µm → tremor ≈ 1–12 counts (quantization floor) [I].
- Stiffness from kinematics without EMG: MouStress (Sun, Paredes & Canny CHI 2014) — mass-spring-damper fit per point-and-click; damped natural frequency (∝√stiffness) higher under stress. Kim 2021: LPC frequency ↔ MSD fit r≈0.7; stress classification 57–73%, better for longer movements.

## Hardware
- PMW3360: lift-off 2–3 mm, 250 IPS, 50 g; counts stop when lifted. Polling 1000 Hz async with sensor frames → 0/n alternation at slow speed. Angle snapping = excess exact zeros on one axis in oblique strokes. Mouse mass: V-shape wrist ROM/EMG minimum at 130 g (Chen 2012); gamers 4% faster, 9% more accurate at 50–90 g vs 100 g; 40 g highest error. Latency +30 ms hurts targeting (Spjut 2019).

## Classification
- No published study classifies limb segment from single-sensor data. Validated segment inference only with dual sensors (Kim 2024, Park 2021) or mocap. Mouse-dynamics biometrics 86–92% (Balabit). FPS-skill classifiers ~0.86–0.90. Simulators to start from: Do, Chang & Lee CHI 2021 (intermittent point-and-click), Martín et al. TOCHI 2021.

## Simulator parameter table [mostly I, anchored]
| Segment | pad range per stroke | peak speed | bandwidth | noise | produces |
|---|---|---|---|---|---|
| Fingers | dy 1–3 cm, dx 0.5–1.5 | 0.1–0.3 m/s | voluntary ≤5–7 Hz; resonance 15–30; 8–10 Hz steps | highest relative tremor; TP ~3.0 | dy-dominant small corrections |
| Wrist (rad/uln) | 2–5 cm dx (max ~8) at R 7–13 cm | 0.5–1.5 m/s | resonance 8–12; voluntary 4–5 | TP ~4.1; SDN k≈0.05–0.08·A | straight dx; yaw = Δx/R |
| Forearm about elbow | 10–20 cm | 1–3 m/s | 3–5 Hz | smoother, larger absolute SD | straight dx, little yaw/cm |
| Shoulder translation | 20–40 cm | 2–4 m/s | 2–3 Hz | least tremor | any direction, no yaw, lifts |
Timing: RT 200–250 ms lab; corrections 100–150 ms; neuromuscular 2×50 ms; intermittent min ~50 ms, typical 300–500 ms; pursuit latency ~100 ms; correction threshold 4–8°/s.

## Signatures in 1000 Hz counts [I]
1. Yaw-coupling radius: vertical strokes leak into dx in proportion to accumulated wrist yaw (Δθ ≈ Δx/R); fitted R separates wrist (7–13 cm), elbow (30–40), translation (∞).
2. Stroke extent and speed: >10 cm or >1.5 m/s needs arm; <3 cm high accel suggests wrist; small dy nudges fingers.
3. Settling-oscillation frequency after stops (AR/LPC): ~3–5 Hz arm, 8–12 wrist, >15 fingers.
4. Sensor-frame curvature: single joint straight; S-shape multi-joint.
5. 8–10 Hz velocity discontinuities in slow tracking ↔ distal control.
6. Clutch: zero-count gap tens–hundreds ms then same-direction continuation.
7. Grip tension: higher MSD/LPC damped frequency; stop-transient resonance up; 8–12 Hz power ratio during slow tracking/holds; lower endpoint variability with slower tempo; larger click-coincident displacement (click force +40% under precision). Fatigue vs stress differ in frequency direction.
8. Artifacts: angle snapping, polling aliasing (resample 5–10 ms), quantization; static friction hides tremor at rest — analyse during motion.

Sources: Balakrishnan & MacKenzie 1997 doi:10.1145/258549.258764; Langolf 1976 doi:10.1080/00222895.1976.10735061; Kim et al. 2020 doi:10.1145/3313831.3376735; Park et al. 2021 doi:10.1145/3411764.3445217; Kim et al. 2024 doi:10.1145/3613904.3642797; Lee & Bang 2015 HCI 30; Boudaoud et al. arXiv 2203.12050; Donovan 2022 doi:10.3389/fnhum.2022.979293; Warburton 2023 doi:10.1093/pnasnexus/pgad249; Brenner & Smeets 2003 Spatial Vision 16:365; Harris & Wolpert 1998 doi:10.1038/29528; Flash & Hogan 1985; Meyer 1988 doi:10.1037/0033-295X.95.3.340; Schmidt 1979 doi:10.1037/0033-295X.86.5.415; Miall 1993 doi:10.1080/00222895.1993.9941639; Loram/Gollee PMC3043535; Martín 2021 doi:10.1145/3461836; Do, Chang & Lee 2021 doi:10.1145/3411764.3445514; Vallbo & Wessberg 1993 PMC1143891; Halliday 1999; Lakie 2012 PMC3424765, 2015 PMC4594250; Joyce & Rack 1974 PMC1331021; Gribble 2003 J Neurophysiol 89:2396; Selen 2005 doi:10.1007/s00422-005-0015-y; Visser 2004 doi:10.1080/00140130310001617967; Sun et al. 2014 MouStress doi:10.1145/2556288.2557243; Kim 2021 arXiv 2010.13836; Chen 2012 doi:10.1007/s00421-011-2198-3; Spjut 2019 doi:10.1145/3355088.3365170; PMW3360 datasheet.
