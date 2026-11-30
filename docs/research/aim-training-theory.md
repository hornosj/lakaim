# Aim training theory: methodology and diagnosing the bottleneck

Purpose: background knowledge for the Lakaim generator agent, so it picks drills that target the measured gap and changes their surface features instead of repeating "one small static target" or "one big strafing target".
Researched 2026-11-30. Most aim-specific sources are community Google Docs and blogs, not controlled studies. Treat them as coaching consensus. Citations look like `[S3]` and point to the Sources list at the end.

---

## 1. Skill taxonomy

All the major community benchmarks (Voltaic, Revosect, Aimlabs, the Aiming Taxonomy glossary) use the same 3 × 2 structure. Viscose's benchmarks reorganize it by technique. [S1][S6][S9][S10]

| Category | Subskill | Definition (source wording) | What it really demands | Canonical scenarios |
|---|---|---|---|---|
| **Clicking** | **Static** | "Eliminate as many stationary dots as possible in the given time" [S6] | Flick accuracy and stopping power, then a micro-correction. "Keep clean lines on your initial flicks" [S1] | 1w6ts/1w5ts/1w3ts, Pasu, Gridshot, Sixshot, Microshot [S1][S7] |
| | **Dynamic** | "Track and click on dots that are moving around with a one shot kill weapon" [S6] | Click timing on moving targets, reading intercept points, and shot timing during strafes | VT Bounceshot, Multiclick, Angleshot, Dynamic Reflex Micro [S1][S4] |
| **Tracking** | **Precise / smooth** | "Emphasizes staying on the target more than reacting to its movement" (predictable paths) [S6] | Steady crosshair speed that matches target velocity with no jitter. "Smoothness at its core" [S1] | Smoothbot, PreciseOrb, Thin aiming long slow, long strafes [S1][S3] |
| | **Reactive** | "Uses unpredictable bot patterns to force the player to read the movements and react" [S6] | Fast reacquisition after a direction or speed change. "Avoid attempting to predict the bot's erratic movements" [S1]. "Be reactive, not predictive" [S2] | VT Plaza, VT Air, close-range erratic strafers [S1] |
| **Switching** | **Speed (Flick TS)** | "Consecutively kill floating targets as fast as possible" [S6] | Landing the initial flick, then routing to the next target. VDIM: speed switching is about "landing the initial flick" [S2] | psalmTS, skyTS, voxTS, Speedswitch Click [S1][S4][S8] |
| | **Evasive (Track TS)** | Switching onto targets with more health that move evasively [S6] | Flick, then **stability**: stay on the target until it dies. VDIM: "a smooth transition after the flick" [S2] | evaTS, bounceTS, CubeTS, regen spheres [S1][S5][S20] |
| (Strafe) | Movement aim | Aiming while you strafe. Voltaic scores it separately (mirror/anti-mirror) [S1][S10] | Keeping movement and aim independent | AngleStrafe, ArcStrafe, PatStrafe [S1] |

Notes
- **Viscose benchmarks** replace the switching category with **"flicking technique"**, grouped by which part of the flick a scenario trains. Tracking is split by **muscle group** (for example a "fingertip" subcategory). A rank needs ≥14 subcategory scores, against about 3–4 in Voltaic. Categories are "based on what a scenario *does*, not what it *is*." Easier scenarios are "refinement of your technique", harder ones "a stress test of that technique." [S9]
- **Aimlabs** names the categories **Tap / Track / Switch** and pairs each low subscore with a symptom (see §2) [S11].
- **Aimerz:** no public taxonomy found. **Viscose's written "aim training guide":** not found. Only secondhand Viscose quotes were available [S9][S22].
- **Valorant-specific claims** [S4][S12]:
  - Micro-corrections are "easily the most frequent aiming technique used by all VALORANT players". Good crosshair placement leaves the crosshair close to the target, so the final aim action is a small correction [S4].
  - Wide-angle flicks matter "when an immediate threat appears from an unexpected location" [S4].
  - "Tracking itself is almost completely untranslatable for Valorant", but tracking scores help diagnose. Reactive tracking is prescribed for weak dynamic-clicking speed/accuracy or slow reactions [S12].
  - Valorant also has the **deadzone** skill: shooting accurately during the brief window of a direction change. Woohoojin built a bot drill for it with a graded difficulty [S13].

Useful glossary terms [S10]:
- **Reacquisition:** getting back on target after it changes direction.
- **Chasing:** correcting toward the target's current position instead of reading it.
- **Edge tracking:** aiming at the trailing half of the hitbox.
- **Routing:** the order in which targets are taken.
- **Cheesing:** exploiting scenario design.
- **Deathgripping:** over-tensing the grip.

---

## 2. Diagnosing the bottleneck

### 2.1 Speed–accuracy framing
- **Fitts's law** says movement time grows with distance / target width. FPS view-rotation aiming fits it well, but it is slower than 2D pointing [S14][S15].
- In Aim Lab data from 32 pro and semi-pro players, Fitts fit **each task separately but not both tasks pooled**. The cause was strategy: on large targets (Gridshot, 1.3–1.7° visual angle) players "swiped" and fired mid-movement, while on small ones (Sixshot, ≈14% of Gridshot's size) they flicked and landed and were more **hypometric** (they undershot) [S15].
- "Two players with identical SAT curves could have different strategies." **To separate skill from strategy, measure the same player on two target sizes** [S15].
- **Coaching rule:** if accuracy is near the norm for your level and speed lags, train speed. If speed is fine and accuracy lags, train precision or slow down [S16][S1].
- **Leaderboard data (Aiming.Pro)** [S16]:
  - Top multi-target scores run at **70–85% accuracy**.
  - Top single-target scores run at **90–95%**.
  - "None of the top scores demands over 95% accuracy."
- **Game context (hnA tacFPS guide)** [S8]:
  - Pros often have **<30% headshot rates** in game, so 90%+ in-trainer accuracy is not the in-game norm.
  - "Speed is limited by your ability to stop your crosshair precisely."
  - Error is an ellipse along the flick direction, and faster flicks stretch it.

### 2.2 Over- and underflicking, micro vs macro, tension
- **Prefer underflicking.** An underflick lets you "push momentum into the target", while an overflick needs a reversal [S5][S4]. Voltaic x WHJ cues: "intentionally underflick the initial flick motion"; flicks "accelerate and decelerate rapidly and should not drag or mosey" [S4].
- **Before raising speed,** land the movement correctly about **85%** of the time. "Slow is smooth, smooth is fast" [S5].
- **Micro vs macro (wrist vs arm).** A small play area of ≤5.6 cm of mouse travel can be done with wrist and fingers alone [S15]. Coaches report that:
  - smooth-style scenarios load the upper arm;
  - control-style scenarios load the wrist and fingertips [S5];
  - horizontal movement uses 2–3 hinges (arm, wrist, fingers), while vertical relies on the shoulder and elbow, a "less precise lever" [S8].
  - Aimlabs lists wrist-only or arm-only aiming as a common mistake [S17].
- **Tension.** "Hold as little tension in your hand as you can." Shaky tracking can come from poor reading, with the brain "making tons of micro-decisions" [S5]. Overshooting is often blamed on tension or speed (low-quality source) [S18]. Deathgripping is listed as a fault [S10].
- **Spam clicking.** In viewer VOD reviews, the Voltaic x WHJ authors saw "weak initial flicks, rushed overflicks and panicked spam-clicking". Fix: "make visual hit-confirmations before you fire" [S4].

### 2.3 Symptom → drill table

Use this mapping when Lakaim measures a gap. The "Drill properties" column lists the knobs to set (see §5).

| Observed symptom (in game or in trainer) | Likely bottleneck | Drill properties | Example scenarios |
|---|---|---|---|
| High accuracy but slow time-to-kill. Waits before shooting. | Under-committed speed; over-confirming | Time pressure: short target lifetime, several targets on screen at once, score = kills/time, medium-large targets so speed is safe. Run speed sets at 60–80% accuracy [S8] | Pokeball Frenzy, 1w4ts, Gridshot-style, Reflex Micro Flick 250ms, speed TS [S8][S12][S16] |
| Fast but low accuracy, sprays, many misses | Speed beyond control, spam clicking | Accuracy-weighted scoring: limited ammo (Pasu-style 3-shot magazine refilled per kill [S1]), small targets, an accuracy gate of **91–94%** [S4], "confirm before each click" | 1w4ts Clusters, 1w2ts Smallflicks, Micro Multi (3 clicks/target), TwoShot Pressure [S4] |
| Overshoots then pulls back | Flick deceleration / tension | Wider spacing with clusters that force an underflick; slow down until ~85% clean; a relaxed grip cue | 1w4ts Clusters ("forced underflicks") [S4], BerryTS Static [S4] |
| Lands near the head, then slow or shaky final correction | Micro-correction | Tiny targets close together, hipfire-hold micros, targets that "blink" to a nearby spot | 5 Sphere Hipfire Small, Microshot, Adjust Track VALORANT [S4][S7] |
| Loses the target when it changes direction | Reactivity / reacquisition | Erratic, short, randomized strafes, medium/close range, longer TTK so the player must stay on | VT Plaza, VT Air, Track Reactive. Aimlabs: "Weak in Track Reactive? Direction changes are throwing you off" [S1][S11] |
| Loses the target on *long* strafes (overshoots where the target keeps going) | Over-prediction | Long, predictable strafes and smooth paths. "If you always lose target when the bot long strafes… you're predicting too much" [S3b] | Smoothbot, long strafes, Thin aiming long slow [S1][S3] |
| Jittery tracking, the crosshair skips | Smoothness / tension | Slow, predictable movers, thin targets, regen targets that "force you to stay on target" [S5] | Smooth Strafe Sphere, VeerTrack, regen spheres [S4][S19] |
| Shots fired as the crosshair passes a strafer, mistimed | Dynamic click timing | One-shot moving targets with a strafe pattern; click at the intercept point | Bounceshot, Angleshot, Dynamic Reflex Micro. Aimlabs: low Tap Time = "mistiming shots on strafing targets" [S1][S4][S11] |
| Slow first movement toward a new target | Reaction / acquisition | Targets appear unpredictably with a short lifetime; one target at a time | Reflex flick scenarios. Aimlabs: "Switch Acquisition… hesitating before your mouse even moves" [S11] |
| Kills first enemy fine but is slow or off on the second | Switching / routing | 3+ targets, kill and move on, "don't follow one target for more than one click" | Speedswitch Click, psalmTS, voxTS [S4][S8] |
| Bad on threats far off-crosshair | Wide-angle flick (arm) | Wide spawn area, up to 180°, wider FOV (Voltaic uses 115–125 OW FOV for switching) [S1] | 3T Wide, BerryTS, Spidershot 180 [S4][S7] |
| Horizontal fine, vertical poor (or the reverse) | Axis-specific control | Isolate the weak axis, e.g. vertical-only strafes | WPV "Predictable Vert/Hori" playlists [S12] |
| Stops on target well, but cannot hit while the enemy strafes/peeks | Valorant deadzone / strafe timing | Targets that stop briefly or reverse; shooting window at the reversal | Woohoojin deadzone drill [S13], Anglehold VAL [S19] |
| High score variance between runs | Consistency | Keep the same scenario and difficulty for several runs before raising it. Do not jump between scenario families (coach heuristic) | Aimlabs: hold a level until accuracy recovers [S20] |

---

## 3. Motor-learning principles applied to aim

| Principle | Evidence | Aim-training translation |
|---|---|---|
| **Contextual interference (CI)** | Shea & Morgan 1979: random practice was worse during acquisition and better at retention and transfer [S23]. 2024 meta-analysis: medium effect on **transfer**, SMD = 0.55 in favor of random practice [S24]. | Interleave 2–3 drill variants instead of blocking one. Voltaic: "alternate these scenarios to avoid too much pattern recognition" [S3]. A worse score during practice is expected and does not mean the drill failed. |
| **Variability of practice** (Schmidt 1975 schema theory) | Predicts better transfer to novel variations. Van Rossum's 1990 review calls the empirical base "weak" [S25]. Landin et al. 1993: "generally, but not entirely" supportive [S25]. | Vary size, speed, distance and pattern *around* the target skill. Viscose: search base-scenario variants (slower, faster, larger, blinks), since "each change targets something different" [S9]. |
| **Specificity of practice** (Proteau) | Learning is specific to the sensory information present during practice. Support comes mostly from **aiming** studies [S26]. | Keep game-relevant features: Valorant sensitivity and FOV, head-sized targets, a stop-then-shoot rhythm. Do not train only on cues the game lacks. |
| **Challenge point / optimal difficulty** | Guadagnoli & Lee 2004: the optimal difficulty depends on skill level and task difficulty, and it moves as skill grows. Conditions that hurt short-term performance can help learning [S27]. Wilson et al. 2019 "85% rule" (≈15.87% error) is derived for **binary perceptual learning**. The authors warn against extrapolating it [S28]. | Coach thresholds are in the same range but are heuristics: "harder task until accuracy drops below 80%, then hold" [S20]; ~85% clean before speeding up [S5]; speed runs 60–80% and accuracy runs 90–95% [S8]. A working zone of about 70–85% success is reasonable. Not "too hard": if the player "cannot tell what is going wrong", habits degrade [S2]. |
| **Progressive overload** | Coaching principle, not tested in aim studies. Aiming.Pro: "overload" variants with "smaller, faster, and less predictable targets" make the target drill feel easy [S21]. Aimlabs: "isolation, specificity, and progressive overload" [S11]. One coach's view: plateaus come from "lack of progressive overload" (raise speed and shrink the target by x% after mastery) [S3b]. | Train slightly beyond game demands (smaller than a head, faster than a peek), then return to game-scale targets in the same session. |
| **Spacing / session length** | Spaced practice beats massed: d = 0.46 across 63 studies [S29]. | Short focused blocks with rests. Voltaic x WHJ: 30 min, scenario pairs, then a 2-min rest [S4]. Aimlabs: 15-min focused sessions [S11]. Warn against grinding [S20]. Lakaim's ≤60 s drills fit this well. |
| **Deliberate practice / anti-autopilot** | VDIM: improvement needs "deliberate identification of mistakes" [S2]. | One focus per block: "Give each session one focus… Do not mix competing goals in one block" [S20]. Playing with no goal is "rehearsing, not training" [S20]. Each phase should carry a single cue, e.g. "underflick", "confirm before click", or "react, don't predict". |
| **Stability vs novelty** | Aimlabs: "Switching tasks every session slows progress… After three weeks, replace one of those tasks, not all of them" [S20]. Revosect: if you only replay benchmarks, "you might get better at the tasks rather than improve mechanically" [S6]. | Keep the **target skill** stable across sessions and vary the **surface** (size, count, pattern, spawn) inside it. Rotate one variant at a time. |

---

## 4. How routines are structured

**Typical arc: warm-up → focus → transfer/benchmark.**
- **Warm-up.** Aimlabs suggests 15–30 min covering flicking, tracking and switching. Its core principle is variety ("it's variety"). Then move into the game: training grounds or DM [S30].
- **Focus.** Most time goes to the weakest subskill [S11][S20].
- **Benchmark.** Aiming.Pro's Aim Coach orders every workout as **Core skills → Ramp-up** (easier: larger, slower, predictable; up to 6 levels) **→ Overload** (smaller, faster, less predictable) **→ Benchmark** (the target drill itself) [S21].
- **Weekly cycle.** Aimlabs: diagnose early in the week, drill the weakest skill mid-week, finish with in-game transfer [S20].

**Published routines and how they vary drills**

| Routine | Structure | Variation method |
|---|---|---|
| **Voltaic Daily Improvement Method** [S2] | One subskill per day, Mon–Sat (static, dynamic, precise, reactive, speed TS, evasive TS). 5 levels. About 1 h per day. Difficulty rises within the playlist toward the benchmark scenario. | The subskill rotates daily. Several scenarios per subskill. |
| **Voltaic Fundamentals** [S3] | 60 min per rank (Bronze→Master). Each rank mixes tracking, clicking and switching blocks of 5–10 min. | Higher ranks move to "invincible", "reload/no reload", small-target and tighter variants, and "alternate these scenarios". |
| **Voltaic x Woohoojin (Valorant)** [S4] | 30 min, 8 scenarios × 3 runs, in pairs with a 2-min rest. Played **after** game sessions, not as a warm-up. | Each pair alternates a mechanic: smooth track → blink track → wide flick → small pokeball → hipfire micro → cluster flicks → multi-click micro → pressure/switch. Accuracy gates of 91–94% on clicking drills. |
| **Aimlabs VALORANT Aim Basics** | Two small static targets in a small space for micros [S7]. Third-party claim: 8 × 1-min tasks × 3 = 24 min (unverified) [S7]. | Multiple short tasks. |
| **WPV Valorant Regiment** [S12] | A benchmark sheet then playlists: Flicking (Speed/Precision/Micro/Micro Speed/Smooth), Dynamic (Speed/Accuracy/Randomized/Predictable V-H/Acquisition), Tracking (Precise/Reactive). | When speed and accuracy scores are similar, play the "Randomized Dynamic" playlist. |
| **hnA tacFPS** [S8] | 3 routines, one per day: (1) speed/stopping power, (2) speed→consistency, (3) smoothness/pathing. | Sensitivity varies by routine (35–70 / 25–35 / 20–25 cm/360). Separate speed runs from accuracy runs. |

---

## 5. Difficulty knobs and typical ranges

Numbers are given only where a source states them. Otherwise the cell gives a direction only.

| Knob | Easier → harder | What it shifts | Known numbers |
|---|---|---|---|
| **Target size** | Large → small (head-sized and smaller) | Large rewards speed and swiping. Small forces flick-and-land and precision [S15][S8] | Gridshot 1.3–1.7° visual angle; Sixshot ≈14% of that size [S15]. "30% smaller" variants are used as overload [S8] |
| **Target speed / time-scale** | Slow → fast | Tracking and dynamic-click load. Some trainers "time-scale" the whole scenario [S8] | No standard values found |
| **Movement pattern** | Static → predictable strafe → randomized / erratic → blinks/teleports | Precise vs reactive emphasis; prediction vs reaction [S1][S12] | Voltaic Plaza bots expire 12 s after first moving, Air bots 10 s [S1] |
| **Strafe length / direction-change rate** | Long strafes → short, frequent reversals | Tests over-prediction vs reactivity [S3b] | — |
| **Target count on screen** | 1 → 2 → 3–6 | Routing and switching. Two targets "make pacing harder" [S4] | 1w2ts–1w6ts family; Gridshot 3, Sixshot 6 [S1][S15] |
| **Target lifetime** | Long → short | Forces speed and acquisition | Top Aiming.Pro multi-target games: 1.1–1.3 s lifetimes. Flick drill: 0.8 s. "Reflex 250 ms" variants [S16][S8] |
| **Spawn distance / spread** | Clustered → wide → 180° / out of view | Micro (wrist) vs macro (arm) | Wrist-only area ≤5.6 cm of mouse travel [S15]. FOV 103 min; 115–125 OW for out-of-view switching [S1] |
| **Target HP / TTK** | One-shot → several hits / regen | Click vs track/stability | Track TS targets have "more health" than Flick TS [S6] |
| **Ammo / reload** | Unlimited → 3-shot magazine refilled per kill | Penalizes spam and weights accuracy | Pasu: 3 shots, +1 bullet per kill. Bounceshot/Multiclick: 3 shots, full refill on kill [S1] |
| **Scoring rule** | Kills only → accuracy-weighted / partial damage / accuracy gate | What the player optimizes. Kovaak's scores partial kills, which helps tempo; Aimlabs usually scores only full kills [S5] | Accuracy gates of 91–94% [S4] |
| **Self-movement** | Stationary → strafing player | Movement-aim independence | PatStrafe needs about 30–40% anti-mirroring [S1] |
| **Run length** | Coaches use about 60 s runs (Aim Lab tasks in the study were 60 s [S15]) | — | Voltaic benchmark: 5 runs per scenario [S1] |

**Target accuracy bands** (all heuristics):

| Run type | Accuracy band |
|---|---|
| Speed-focused | 60–80% [S8] |
| Accuracy-focused | 90–95% [S8] |
| Flick before raising speed | ~85% clean [S5] |
| Overload-level | ≥80% before progressing [S20] |

---

## 6. Implications for Lakaim's generator (synthesis)

1. **Diagnose on two axes, not one.** First the subskill (clicking static/dynamic, tracking precise/reactive, switching speed/evasive, plus Valorant micro and deadzone). Then the failure mode inside it: speed vs accuracy, over vs underflick, reactive vs predictive, micro vs macro.
2. **Hold the targeted subskill constant and vary the surface.** Change size, count, spawn spread, pattern, lifetime and scoring rule [S9][S20]. Two drills on the same gap should differ in at least 2 knobs.
3. **Use the 3 phases as a Ramp → Overload → Transfer arc** [S21]:
   - **Ramp:** easier and confirm-focused.
   - **Overload:** smaller, faster, less predictable than in-game.
   - **Transfer:** head-sized targets with Valorant-like timing, e.g. stop-and-shoot strafers or angle holds.
4. **Interleave rather than block** when 2–3 phases target related skills (CI effect on transfer [S23][S24]). Keep one coaching cue per phase [S20].
5. **Pick the scoring rule to fit the diagnosis.** Accurate-but-slow needs time pressure, short lifetimes and kills/time. Fast-but-sloppy needs limited ammo, an accuracy gate and small targets [S1][S4][S16].
6. **Calibrate difficulty to about 70–85% success.** Raise one knob after success. Avoid "too hard to tell what's wrong" [S2][S20][S27].
7. **Hard limits on monotony.** For a session, never emit the same (movement pattern, size bucket, count) triple twice in a row. Rotate pattern families: static grid, clustered micros, wide flicks, reactive strafer, long-strafe smooth, blink/teleport, multi-target switching, stop-and-go deadzone.

---

## Sources

- [S1] Voltaic KovaaK's Benchmarks guide — https://docs.google.com/document/d/1vHiQRZMBJlmI69-SgHm3i0eS5ALfq2hEu-ZPyvC6ycE/mobilebasic
- [S2] Voltaic Daily Improvement Method (VDIM) — https://docs.google.com/document/u/0/d/159k7gh4uDQ2FPcO3MjhAkROKOFQRkFJT3ge2yZLjgw4/mobilebasic
- [S3] Voltaic Fundamental aim training routines — https://docs.google.com/document/d/1BPiDxbaqQVxInKwFfdr_AJdJDYVGKbUBGHJDKOeUy-Q/mobilebasic
- [S3b] "Aim Training Theories and Experiments" (anonymous community doc) — https://docs.google.com/document/d/1savkUK0I4lJTfIDGh8Q4E5won32Ze1_D36_d0AfuMyc/mobilebasic
- [S4] Voltaic x WHJ (Woohoojin) Routine, Valorant — https://docs.google.com/document/d/1OXv2OLCyIgmz93E63ytRbkXTSBo-ansSCCjTrOp1vRE/mobilebasic
- [S5] Aim training crash course Part 10: Evasive Target Switching (community doc) — https://docs.google.com/document/d/1GOKYujfiL1JqW27Zzs_uwJjO9tl5taWJ/mobilebasic
- [S6] Revosect Benchmarks Guide for Aimlabs — https://docs.google.com/document/d/1n-9BESnTSUxY8osjFbCIDd0tT7ufkFGSxpffe5ftoEQ/mobilebasic
- [S7] Aimlabs Valorant Aim Basics / task overview — https://aimlabs.com/articles/aimlabs/start-aim-training-right-with-the-aimlabs-aim-basics-series/ ; https://www.sportskeeda.com/valorant/5-best-aim-lab-routines-valorant
- [S8] hnA tacFPS Aim Guide (formerly AimGud) — https://docs.google.com/document/d/1WZbVuSqRiDhY77jsVDOOVaylWtHiKc06S0Xvw2QJveo/mobilebasic
- [S9] Viscose, "The Viscose Benchmarks, explained" — https://rin-site.pages.dev/resources/viscbenches
- [S10] Aiming Taxonomy glossary — https://aiming-taxonomy.github.io/glossary
- [S11] Aimlabs, building a routine from benchmarks — https://aimlabs.com/articles/aimlabs/how-to-build-an-aim-training-routine-from-your-aimlabs-benchmarks/
- [S12] West Proter Valorant Training Regiment — https://docs.google.com/document/d/16SWi0YbNbWUpwpQxIBWGJBQvukfuSiPLltKPVsth5Nw/mobilebasic
- [S13] Dot Esports on Woohoojin's deadzone drill — https://dotesports.com/valorant/news/valorant-coach-proves-how-one-simple-training-drill-can-help-you-land-better-shots
- [S14] Boudaoud et al., Mouse Sensitivity Effects in First-Person Targeting Tasks — https://arxiv.org/pdf/2203.12050.pdf ; Looser & Cockburn, Fitts in 3D games — https://csse.canterbury.ac.nz/andrew.cockburn/papers/fitts-game.pdf
- [S15] Donovan et al. 2022, Assessment of human expertise and movement kinematics in FPS games, Front. Hum. Neurosci. — https://pmc.ncbi.nlm.nih.gov/articles/PMC9744923/
- [S16] Aiming.Pro, Accuracy vs Speed — https://aiming.pro/accuracy-vs-speed-aiming
- [S17] Aimlabs, aim mistakes video summary — https://aimlabs.com/articles/aimlabs/new-video-on-youtube-aim-mistakes-that-are-quietly-killing-your-aim/
- [S18] Flick-shot FAQ (low quality) — https://xboxplay.games/flickshots-/how-to-improve-flick-shots-69723
- [S19] Aimlabs, Unlocking calm aim — https://aimlabs.com/articles/aimlabs/unlocking-the-secrets-to-calm-aim/
- [S20] Aimlabs, When your aim training hits a plateau — https://aimlabs.com/articles/aimlabs/when-your-aim-training-hits-a-plateau/ ; Aimlabs speed switching — https://aimlabs.com/articles/aimlabs/step-up-your-speed-switching-game/
- [S21] Aiming.Pro Aim Coach — https://aiming.pro/aim-coach
- [S22] Viscose quotes on microadjustment practice (secondhand) — https://rin-site.pages.dev/resources/mouse-accel
- [S23] Merbah & Meulemans 2011, review of CI (incl. Shea & Morgan 1979) — https://orbi.uliege.be/bitstream/2268/105261/1/Merbah%20%26%20Meulemans%202011%20Psychologica%20Belgica.pdf
- [S24] Czyż et al. 2024, CI effect on transfer: systematic review and meta-analysis — https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11349744/
- [S25] Van Rossum 1990, schema theory and variability of practice — https://www.bohrium.com/en/paper-details/schmidt-s-schema-theory-the-empirical-base-of-the-variability-of-practice-hypothesis/812457163275370497-7686 ; Landin et al. 1993 — https://www.gwern.net/docs/spaced-repetition/1993-landin.pdf
- [S26] Specificity of practice (Proteau), Keetch et al. 2005 — https://www.Gwern.net/doc/psychology/spaced-repetition/2005-keetch.pdf
- [S27] Challenge Point Framework (Guadagnoli & Lee 2004) — https://en.wikipedia.org/wiki/Challenge_point_framework
- [S28] Wilson et al. 2019, The Eighty Five Percent Rule for optimal learning, Nat. Commun. — https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6831579/
- [S29] Donovan & Radosevich 1999, spaced vs massed practice meta-analysis — https://www.gwern.net/docs/spaced-repetition/1999-donovan.pdf
- [S30] Aimlabs, The importance of warming up — https://aimlabs.com/articles/aimlabs/the-importance-of-warming-up-in-aim-training/
