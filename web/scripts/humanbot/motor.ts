// A human motor model holding a mouse: arm (shoulder + elbow), wrist and fingers,
// grip tension, delayed vision with an efference copy, submovements and tremor.
// It is a research tool (docs/research/technique-biomechanics.md): it plays the
// real .sce maps on the browser's engine so we can see what each map demands of
// each body part, which deficits cost score on which maps, and whether a deficit
// leaves a trace in the raw mouse counts the recorder captures.
//
// Geometry (pad frame, cm): x to the right, y forward (away from the player).
//   S = A + R(phi) · (F + (0, L))
// A: the wrist pivot, moved by the arm (pad frame); phi: wrist yaw (radial/ulnar
// deviation, CCW positive); F: the mouse offset the fingers make, in the palm
// frame; L: wrist pivot to sensor. The mouse rotates with the wrist, and the
// sensor reports displacement in ITS frame, so a pure wrist rotation is a
// straight horizontal line in counts and an arm movement made while the wrist is
// deviated comes out diagonal unless the brain compensates (`rotationComp`).

export type V2 = [number, number];
export type Seg = "arm" | "wrist" | "finger";
export const SEGS: Seg[] = ["arm", "wrist", "finger"];

/** Mousepad surfaces: static and dynamic friction coefficients (relative, typical
 *  ranges for cloth/hybrid/glass; exact values vary by unit and humidity).
 *  Stick-slip comes from the gap between static and dynamic friction; braking
 *  (stopping power) from dynamic friction; both scale with the normal force. */
export const PADS: Record<string, { mus: number; mud: number; like: string }> = {
  glass: { mus: 0.22, mud: 0.18, like: "glass pads (SkyPAD, Pulsar Superglide pad)" },
  speed: { mus: 0.42, mud: 0.3, like: "speed cloth/hybrid (Artisan Raiden, Hayate Kou)" },
  balanced: { mus: 0.55, mud: 0.4, like: "balanced cloth (Artisan Hayate Otsu)" },
  control: { mus: 0.75, mud: 0.55, like: "control cloth (Artisan Zero, Hien soft)" },
};
const REF_PAD = PADS.balanced;
const REF_G = 60;

export interface Body {
  cm360: number;
  dpi: number;
  wristToSensorCm: number;
  fingerRangeCm: V2; // ± per axis of the palm frame
  wristRangeRad: number; // ± yaw
  /** amplitude (cm, horizontal) where the fingers hand most of the move to the wrist */
  fingerCrossCm: number;
  /** vertical: fingers hand over to the arm (the wrist yaw does not move the mouse forward) */
  fingerCrossYCm: number;
  /** amplitude where the wrist hands most of the move to the arm */
  wristCrossCm: number;
  /** 0..1: how much of the mouse's rotation the arm plan accounts for */
  rotationComp: number;
  /** how far the arm can carry the wrist from the centre of the pad (cm, ±x, ±y);
   *  past it the player lifts the mouse and re-centres (a clutch) */
  armRangeCm: V2;
  liftMs: number;
  /** equipment */
  pad: keyof typeof PADS | string;
  mouseG: number;
}

export interface Skill {
  rtMs: number; // visual reaction to an unexpected target
  rtSdMs: number;
  switchPlanMs: number; // next target already visible: planning only
  visualDelayMs: number; // what the eye sees is this old
  corrLatencyMs: number; // end of a submovement → earliest correction start
  intermittentMs: number; // refractory period between corrections (intermittent control)
  speedScale: number; // movement time multiplier (Fitts)
  primaryGain: number; // planned fraction of the distance (< 1: undershoot)
  noiseRel: Record<Seg, number>; // signal-dependent endpoint noise (SD / amplitude at 200 ms)
  noiseFloorCm: Record<Seg, number>;
  verticalMul: number; // noise multiplier on the forward/back axis
  dirNoiseDeg: number; // planning error of the movement direction
  predict: number; // 0 = chase the seen (delayed) position, 1 = extrapolate the seen velocity fully
  pursuitGain: number; // fraction of the target velocity the hand matches
  velNoiseRel: number; // multiplicative velocity noise while pursuing
  confirmDegS: number; // fires only when the crosshair moves slower than this relative to the target
  aimTol: number; // fires when the estimated error is under this fraction of the radius
  tension: number; // 0 loose .. 0.35 relaxed-firm .. 1 death grip
  tremorCm: number; // RMS physiological tremor at tension 0.35
  clickRefractoryMs: number;
  /** model-robustness switches: scale of the stick-slip deadband (0 = none) and a
   *  fixed tremor frequency (0 = it rises with tension) */
  stictionScale: number;
  tremorHzFixed: number;
  /** −1: a firmer grip resists the click's push (less displacement); +1: a tenser
   *  hand clicks harder (more displacement). The literature does not settle it. */
  clickTensionSign: number;
  /** 0..1: how much the flick is stopped by tensing (Viscose's "tension stop"):
   *  a rebound at the end and a lockout before the micro can start */
  stopStyle: number;
  /** delay when the movement changes the segment that leads it (blending cost), ms */
  handoffMs: number;
  /** perception noise: target position (fraction of its radius) and velocity (relative) */
  perceptPos: number;
  perceptVel: number;
  primaryNoiseMul: number; // extra noise on ballistic primaries (flick precision)
  corrNoiseMul: number; // extra noise on corrections (micro precision)
}

export const BODY: Body = {
  cm360: 40,
  dpi: 800,
  wristToSensorCm: 11,
  fingerRangeCm: [1.2, 1.6],
  wristRangeRad: (25 * Math.PI) / 180,
  fingerCrossCm: 0.6,
  fingerCrossYCm: 0.9,
  wristCrossCm: 5,
  rotationComp: 0.85,
  armRangeCm: [16, 9],
  liftMs: 180,
  pad: "balanced",
  mouseG: 60,
};

export const SKILL: Skill = {
  rtMs: 215,
  rtSdMs: 30,
  switchPlanMs: 130,
  visualDelayMs: 100,
  corrLatencyMs: 110,
  intermittentMs: 170,
  speedScale: 0.8,
  primaryGain: 0.96,
  noiseRel: { arm: 0.07, wrist: 0.05, finger: 0.05 },
  noiseFloorCm: { arm: 0.02, wrist: 0.008, finger: 0.004 },
  verticalMul: 1.0,
  dirNoiseDeg: 2,
  predict: 0.8,
  pursuitGain: 0.95,
  velNoiseRel: 0.1,
  confirmDegS: 25,
  aimTol: 0.75,
  tension: 0.35,
  tremorCm: 0.004,
  clickRefractoryMs: 90,
  primaryNoiseMul: 1,
  corrNoiseMul: 1,
  stictionScale: 1,
  tremorHzFixed: 0,
  clickTensionSign: -1,
  stopStyle: 0.1,
  handoffMs: 5,
  perceptPos: 0.08,
  perceptVel: 0.1,
};

// ------------------------------------------------------------------ randomness

export function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function gauss(rnd: () => number) {
  const u = Math.max(1e-12, rnd());
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * rnd());
}

const rot = (v: V2, a: number): V2 => [v[0] * Math.cos(a) - v[1] * Math.sin(a), v[0] * Math.sin(a) + v[1] * Math.cos(a)];
const clamp = (x: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, x));
const minjerk = (u: number) => (u <= 0 ? 0 : u >= 1 ? 1 : u * u * u * (10 - 15 * u + 6 * u * u));

// ------------------------------------------------------------------ the hand

interface Comp {
  seg: Seg;
  t0: number;
  T: number;
  amp: V2; // arm: pad-frame cm; finger: palm-frame cm; wrist: [radians, 0]
  done: number; // min-jerk fraction already applied
  kind: Kind;
}

export type Kind = "primary" | "correction" | "click" | "lift" | "rebound";

/** One planned submovement, for the ground truth. */
export interface SubTruth {
  t0: number;
  T: number;
  kind: Kind;
  cm: Record<Seg, number>; // planned amplitude per segment (cm at the sensor)
  deg: number; // planned crosshair displacement
}

export class Hand {
  A: V2 = [0, 0];
  phi = 0;
  F: V2 = [0, 0];
  // the sensor position the pad sees (stick-slip) and the commanded one
  Sexe: V2;
  slipping = false;
  comps: Comp[] = [];
  // pursuit velocity (per segment, cm/ms or rad/ms) and its target
  armVel: V2 = [0, 0];
  armVelT: V2 = [0, 0];
  wristVel = 0;
  wristVelT = 0;
  fingerVel: V2 = [0, 0];
  fingerVelT: V2 = [0, 0];
  velNoise = 0;
  // tremor: a 10 Hz oscillator per axis
  tr: V2 = [0, 0];
  trV: V2 = [0, 0];
  carry: V2 = [0, 0];
  // ground truth (mouse-frame cm path length per segment and per mode)
  path: Record<Seg, number> = { arm: 0, wrist: 0, finger: 0 };
  pathPursuit: Record<Seg, number> = { arm: 0, wrist: 0, finger: 0 };
  pathTremor = 0;
  slips = 0;
  stuckMs = 0;
  lifts = 0;
  liftPending = false;
  liftUntil = -1;
  lockoutUntil = -1;
  /** each clutch: when, where the arm was (cm from the pad centre), why, and the
   *  direction of the move that hit the edge (to check the rowing is right) */
  liftLog: { t: number; A: V2; why: string; lastMove: V2 }[] = [];
  lastArmMove: V2 = [0, 0];
  liftWhy = "";
  lastLead: Seg | null = null;
  subs: SubTruth[] = [];
  readonly cpcm: number; // counts per cm
  readonly degPerCm: number;

  constructor(
    readonly body: Body,
    readonly skill: Skill,
    readonly rnd: () => number,
  ) {
    this.cpcm = body.dpi / 2.54;
    this.degPerCm = 360 / body.cm360;
    // a player is adapted to their own sensitivity: at high sens the hand rests
    // on the pad (an anchored hand trembles 2–5× less than an unsupported one)
    // and fine control is trained at the scale the sens demands; at low sens the
    // pad is big and the arm owns it. 1 at 40 cm/360.
    this.adapt = clamp(Math.sqrt(body.cm360 / 40), 0.25, 1.5);
    this.armRange = [Math.max(body.armRangeCm[0], Math.min(45, body.cm360 * 0.3)), Math.max(body.armRangeCm[1], Math.min(20, body.cm360 * 0.12))];
    this.Sexe = this.sensorCmd();
  }

  readonly adapt: number;
  readonly armRange: V2;

  sensorCmd(): V2 {
    const r = rot([this.F[0], this.F[1] + this.body.wristToSensorCm], this.phi);
    return [this.A[0] + r[0] + this.tr[0], this.A[1] + r[1] + this.tr[1]];
  }

  get padF() {
    return PADS[this.body.pad] ?? REF_PAD;
  }

  /** stick-slip deadband on the sensor (cm). The normal force is the mouse's weight
   *  plus the downward press a tense grip adds; the deadband grows with it and with
   *  the static−dynamic friction gap of the pad. Defaults reproduce the base model. */
  get stiction() {
    const k = this.skill.tension;
    const gap = (this.padF.mus - this.padF.mud) / (REF_PAD.mus - REF_PAD.mud);
    return (0.003 * (this.body.mouseG / REF_G) + 0.03 * k * k) * gap * this.skill.stictionScale * this.adapt + 1e-9;
  }

  /** equipment effects on the endpoint: dynamic friction × normal force brakes the
   *  mouse (less glide past the end of a move), and the mouse's mass is a U:
   *  very light ones are pushed around by noise, heavy ones carry momentum
   *  (40 g worst, 50–90 g best in the gamer studies). 1 at the defaults. */
  get gearNoise() {
    const k = this.skill.tension;
    const N = this.body.mouseG + 150 * k * k;
    const Nref = REF_G + 150 * 0.35 * 0.35;
    const brake = Math.pow((REF_PAD.mud * Nref) / (this.padF.mud * N), 0.25);
    const m = this.body.mouseG;
    const mass = (1 + 0.15 * ((m - 70) / 40) ** 2) / (1 + 0.15 * ((REF_G - 70) / 40) ** 2);
    return brake * mass;
  }

  /** a heavier mouse and a grippier pad cost time on fast moves */
  get gearSlow() {
    return (1 + 0.15 * (this.body.mouseG - REF_G) / REF_G) * (1 + 0.3 * (this.padF.mud - REF_PAD.mud));
  }

  /** fingers freeze with a death grip (Bernstein's freezing of degrees of freedom) */
  get fingerFreedom() {
    return 1 - 0.85 * clamp((this.skill.tension - 0.5) / 0.5, 0, 1);
  }

  /** endpoint noise multiplier from impedance: loose = less damping, firm = stiffer */
  get impedanceNoise() {
    const k = this.skill.tension;
    return k < 0.35 ? 1 + 1.0 * (0.35 - k) : 1 - 0.25 * (k - 0.35);
  }

  /** co-contraction slows fast movements */
  get tensionSlow() {
    return (1 + 0.6 * Math.max(0, this.skill.tension - 0.45)) * this.gearSlow;
  }

  /**
   * Plans one submovement of the crosshair by (dyaw, dpitch) degrees over T ms,
   * split between the segments, with signal-dependent noise. Returns the
   * noise-free displacement in degrees it intends (for the efference copy).
   */
  plan(t: number, dyaw: number, dpitch: number, T: number, kind: Kind): { deg: V2; T: number; t0: number } {
    const b = this.body;
    const s = this.skill;
    // planning error of the direction
    const dir = (gauss(this.rnd) * s.dirNoiseDeg * Math.PI) / 180;
    const want = rot([dyaw / this.degPerCm, dpitch / this.degPerCm], dir); // mouse-frame cm (y forward)
    const ax = Math.abs(want[0]);
    const ay = Math.abs(want[1]);
    const free = this.fingerFreedom;
    // horizontal: fingers → wrist → arm by amplitude
    const fShareX = 1 / (1 + (ax / (b.fingerCrossCm * free + 1e-6)) ** 3);
    let fx = want[0] * fShareX;
    fx = clamp(this.F[0] + fx, -b.fingerRangeCm[0], b.fingerRangeCm[0]) - this.F[0];
    const rx = want[0] - fx;
    const wShare = 1 / (1 + (ax / b.wristCrossCm) ** 3);
    let wx = rx * wShare;
    const lever = b.wristToSensorCm + this.F[1];
    let dphi = -wx / lever;
    dphi = clamp(this.phi + dphi, -b.wristRangeRad, b.wristRangeRad) - this.phi;
    wx = -dphi * lever;
    const armx = rx - wx;
    // vertical: fingers → arm
    const fShareY = 1 / (1 + (ay / (b.fingerCrossYCm * free + 1e-6)) ** 3);
    let fy = want[1] * fShareY;
    fy = clamp(this.F[1] + fy, -b.fingerRangeCm[1], b.fingerRangeCm[1]) - this.F[1];
    const army = want[1] - fy;

    const Tref = 200;
    const speed = (Tref / Math.max(40, T)) ** 0.7;
    const noisy = (seg: Seg, v: V2): V2 => {
      const a = Math.hypot(v[0], v[1]);
      if (a < 1e-9) return v;
      const kindMul = kind === "primary" ? s.primaryNoiseMul : kind === "correction" ? s.corrNoiseMul : 1;
      // the floor belongs to a segment that actually moves: it fades for tiny shares
      const floor = s.noiseFloorCm[seg] * this.adapt * (a / (a + 0.05 * this.adapt));
      const along = (s.noiseRel[seg] * a * speed + floor) * this.impedanceNoise * this.gearNoise * kindMul;
      const perp = 0.5 * along;
      const u: V2 = [v[0] / a, v[1] / a];
      const ea = gauss(this.rnd) * along;
      const ep = gauss(this.rnd) * perp;
      const e: V2 = [u[0] * ea - u[1] * ep, u[1] * ea + u[0] * ep];
      e[1] *= s.verticalMul;
      return [v[0] + e[0], v[1] + e[1]];
    };
    const finger = noisy("finger", [fx, fy]);
    const wristCm = noisy("wrist", [wx, 0]);
    const armM = noisy("arm", [armx, army]);
    // the arm moves in the pad frame; the brain maps it from the mouse frame with
    // an imperfect estimate of the mouse's rotation
    let arm = rot(armM, this.phi * b.rotationComp);
    // the pad has edges: an arm move that would leave the comfortable range stops
    // at it, and the rest waits for a lift (clutch)
    let lostDeg: V2 = [0, 0];
    {
      const pend: V2 = [0, 0];
      for (const c of this.comps)
        if (c.seg === "arm") {
          pend[0] += c.amp[0] * (1 - c.done);
          pend[1] += c.amp[1] * (1 - c.done);
        }
      let sc = 1;
      for (let i = 0; i < 2; i++) {
        const cur = this.A[i] + pend[i];
        const end = cur + arm[i];
        const lim = this.armRange[i];
        if (Math.abs(end) > lim && Math.abs(arm[i]) > 1e-9) sc = Math.min(sc, Math.max(0, (Math.sign(arm[i]) * lim - cur) / arm[i]));
      }
      if (sc < 1) {
        lostDeg = [armM[0] * (1 - sc) * this.degPerCm, armM[1] * (1 - sc) * this.degPerCm];
        arm = [arm[0] * sc, arm[1] * sc];
        this.liftPending = true;
        this.liftWhy = "move hit the edge";
      }
      if (Math.hypot(arm[0], arm[1]) > 0.5) this.lastArmMove = [arm[0], arm[1]];
    }
    const wristRad = -wristCm[0] / lever;
    // one submovement, one duration: the slowest segment that takes a real share
    // sets it (neuromuscular lag ≈ 2 × 50 ms; Martín et al. 2021)
    const cm = { arm: Math.hypot(armx, army), wrist: Math.abs(wx), finger: Math.hypot(fx, fy) };
    const tot = cm.arm + cm.wrist + cm.finger || 1e-9;
    const MIN = { finger: 80, wrist: 100, arm: 140 };
    let Teff = T;
    for (const g of SEGS) if (cm[g] / tot > 0.1) Teff = Math.max(Teff, MIN[g]);
    // blending cost: changing the segment that leads the movement takes time
    const lead = SEGS.reduce((a, g) => (cm[g] > cm[a] ? g : a), "finger" as Seg);
    const t0 = this.lastLead && lead !== this.lastLead ? t + s.handoffMs : t;
    this.lastLead = lead;
    if (Math.hypot(finger[0], finger[1]) > 1e-6) this.comps.push({ seg: "finger", t0, T: Teff, amp: finger, done: 0, kind });
    if (Math.abs(wristRad) > 1e-7) this.comps.push({ seg: "wrist", t0, T: Teff, amp: [wristRad, 0], done: 0, kind });
    if (Math.hypot(arm[0], arm[1]) > 1e-6) this.comps.push({ seg: "arm", t0, T: Teff, amp: arm, done: 0, kind });
    // tension stop: the flick is braked by tensing, it rebounds and locks the micro out
    if (kind === "primary" && s.stopStyle > 0) {
      const a = Math.hypot(want[0], want[1]);
      const u: V2 = a > 1e-9 ? [want[0] / a, want[1] / a] : [1, 0];
      const k = s.stopStyle * 0.06 * Math.min(a, 6);
      this.comps.push({ seg: "finger", t0: t0 + Teff - 25, T: 45, amp: [u[0] * k, u[1] * k], done: 0, kind: "rebound" });
      this.comps.push({ seg: "finger", t0: t0 + Teff + 20, T: 70, amp: [-u[0] * k, -u[1] * k], done: 0, kind: "rebound" });
      this.lockoutUntil = Math.max(this.lockoutUntil, t0 + Teff + s.stopStyle * 90);
    }
    this.subs.push({ t0, T: Teff, kind, cm, deg: Math.hypot(dyaw, dpitch) });
    return { deg: [dyaw - lostDeg[0], dpitch - lostDeg[1]], T: Teff, t0 };
  }

  /** pursuit: sets the velocity the arm and wrist should reach (deg/s of crosshair) */
  pursue(vyaw: number, vpitch: number) {
    const v: V2 = [vyaw / this.degPerCm / 1000, vpitch / this.degPerCm / 1000]; // cm/ms, mouse frame
    // who follows depends on the hand speed it takes (cm/s on the pad): slow
    // pursuit fits in the fingers, medium in the wrist (horizontal, within its
    // range), fast or vertical-and-large in the arm
    const sp = Math.hypot(v[0], v[1]) * 1000;
    const fshare = 1 / (1 + (sp / (1.5 * this.fingerFreedom + 1e-6)) ** 2);
    const fingerRoomX = this.body.fingerRangeCm[0] * 0.85 - Math.abs(this.F[0]);
    const fingerRoomY = this.body.fingerRangeCm[1] * 0.85 - Math.abs(this.F[1]);
    const fx = fingerRoomX > 0 || Math.sign(v[0]) !== Math.sign(this.F[0]) ? v[0] * fshare : 0;
    const fy = fingerRoomY > 0 || Math.sign(v[1]) !== Math.sign(this.F[1]) ? v[1] * fshare : 0;
    this.fingerVelT = [fx, fy];
    const lever = this.body.wristToSensorCm + this.F[1];
    const nearLimit = Math.abs(this.phi) > this.body.wristRangeRad * 0.8 && Math.sign(-v[0]) === Math.sign(this.phi);
    const wshare = nearLimit ? 0.2 : 1 / (1 + (sp / 8) ** 2) * 0.8 + 0.1;
    const rx = v[0] - fx;
    this.wristVelT = (-rx * wshare) / lever;
    this.armVelT = rot([rx * (1 - wshare), v[1] - fy], this.phi * this.body.rotationComp);
  }

  /** a click pushes the mouse: less with a firmer grip */
  click(t: number) {
    const k = this.skill.tension;
    const f = this.skill.clickTensionSign < 0 ? 1.2 - k : 0.4 + k;
    // a lighter mouse is pushed further by the same click
    const sy = 0.018 * f * (REF_G / this.body.mouseG);
    const sx = 0.007 * f * (REF_G / this.body.mouseG);
    this.comps.push({ seg: "finger", t0: t, T: 35, amp: [gauss(this.rnd) * sx, gauss(this.rnd) * sy], done: 0, kind: "click" });
  }

  lifted(t: number) {
    return t < this.liftUntil;
  }

  /** advances 1 ms; returns the integer counts the sensor reports */
  step(t: number, pursuing: boolean): V2 {
    const s = this.skill;
    const b = this.body;
    // clutch: when the arm is at the edge and no arm move is running, lift the
    // mouse and bring the hand back toward the centre; the sensor reports nothing
    const nearEdge = Math.abs(this.A[0]) > 0.8 * this.armRange[0] || Math.abs(this.A[1]) > 0.8 * this.armRange[1];
    if (t >= this.liftUntil && (Math.abs(this.A[0]) > this.armRange[0] || Math.abs(this.A[1]) > this.armRange[1])) {
      if (!this.liftPending) this.liftWhy = "pursuit reached the edge";
      this.liftPending = true;
    }
    // only row when the hand really is near an edge (never right after a row, from the centre)
    if (this.liftPending && !nearEdge && t >= this.liftUntil) this.liftPending = false;
    if (this.liftPending && t >= this.liftUntil && !this.comps.some((c) => c.seg === "arm" && c.kind !== "lift")) {
      this.liftPending = false;
      this.lifts++;
      this.liftLog.push({ t, A: [this.A[0], this.A[1]], why: this.liftWhy, lastMove: this.lastArmMove });
      this.liftUntil = t + b.liftMs;
      this.comps.push({ seg: "arm", t0: t, T: b.liftMs, amp: [-this.A[0] * 0.9, -this.A[1] * 0.9], done: 0, kind: "lift" });
    }
    const up = this.lifted(t);
    const before = { A: [...this.A] as V2, phi: this.phi, F: [...this.F] as V2 };
    // submovements (superposed min-jerk profiles)
    const keep: Comp[] = [];
    for (const c of this.comps) {
      const u = minjerk((t - c.t0) / c.T);
      const d = u - c.done;
      c.done = u;
      if (c.seg === "arm") {
        this.A[0] += c.amp[0] * d;
        this.A[1] += c.amp[1] * d;
      } else if (c.seg === "wrist") this.phi += c.amp[0] * d;
      else {
        this.F[0] += c.amp[0] * d;
        this.F[1] += c.amp[1] * d;
      }
      if (u < 1) keep.push(c);
    }
    this.comps = keep;
    // pursuit velocity: a second-order approach to the target velocity, with
    // multiplicative noise (signal-dependent) that drifts (OU, 80 ms)
    const wn = 2 * Math.PI * 3.5 / 1000; // rad/ms
    const lp = Math.min(1, wn * 1.2);
    this.armVel[0] += (this.armVelT[0] - this.armVel[0]) * lp;
    this.armVel[1] += (this.armVelT[1] - this.armVel[1]) * lp;
    this.wristVel += (this.wristVelT - this.wristVel) * lp;
    this.fingerVel[0] += (this.fingerVelT[0] - this.fingerVel[0]) * lp;
    this.fingerVel[1] += (this.fingerVelT[1] - this.fingerVel[1]) * lp;
    this.velNoise += -this.velNoise / 80 + gauss(this.rnd) * s.velNoiseRel * Math.sqrt(2 / 80);
    const m = 1 + this.velNoise;
    if (!up) {
      this.A[0] += this.armVel[0] * m;
      this.A[1] += this.armVel[1] * m;
      const fr = this.body.fingerRangeCm;
      this.F[0] = clamp(this.F[0] + this.fingerVel[0] * m, -fr[0], fr[0]);
      this.F[1] = clamp(this.F[1] + this.fingerVel[1] * m, -fr[1], fr[1]);
    }
    this.phi = clamp(this.phi + this.wristVel * m, -this.body.wristRangeRad, this.body.wristRangeRad);
    // tremor: a lightly damped oscillator driven by noise; a stiffer (tenser) hand
    // resonates faster (8 → 12 Hz, Joyce & Rack 1974) and with more drive
    const w = (2 * Math.PI * (s.tremorHzFixed || 8 + 4 * s.tension)) / 1000;
    const zeta = 0.15;
    // amplitude rises with force and flattens near the top (½–¾ of max, then falls)
    const rms = s.tremorCm * this.adapt * (0.5 + 2.2 * s.tension * (1 - 0.55 * s.tension));
    const drive = rms * Math.sqrt(4 * zeta * w * w * w); // white-noise drive for that RMS
    for (let i = 0; i < 2; i++) {
      this.trV[i] += -2 * zeta * w * this.trV[i] - w * w * this.tr[i] + drive * gauss(this.rnd);
      this.tr[i] += this.trV[i];
    }
    // ground truth: each segment's share of the sensor motion, in the mouse frame
    const L = this.body.wristToSensorCm;
    const dA = rot([this.A[0] - before.A[0], this.A[1] - before.A[1]], -this.phi);
    const wr = rot([before.F[0], before.F[1] + L], this.phi - before.phi);
    const dW: V2 = [wr[0] - before.F[0], wr[1] - before.F[1] - L];
    const dF: V2 = [this.F[0] - before.F[0], this.F[1] - before.F[1]];
    const mags: Record<Seg, number> = { arm: Math.hypot(dA[0], dA[1]), wrist: Math.hypot(dW[0], dW[1]), finger: Math.hypot(dF[0], dF[1]) };
    if (!up)
      for (const g of SEGS) {
        this.path[g] += mags[g];
        if (pursuing) this.pathPursuit[g] += mags[g];
      }
    // stick-slip: the mouse stays put until the hand pulls it past the breakaway
    const cmd = this.sensorCmd();
    if (up) {
      // in the air: the sensor sees nothing; it lands where the hand puts it
      this.Sexe = cmd;
      this.slipping = false;
      return [0, 0];
    }
    const gap: V2 = [cmd[0] - this.Sexe[0], cmd[1] - this.Sexe[1]];
    const g = Math.hypot(gap[0], gap[1]);
    const old: V2 = [...this.Sexe];
    if (!this.slipping && g > this.stiction) {
      this.slipping = true;
      this.slips++;
    }
    if (this.slipping) {
      this.Sexe[0] += gap[0] * 0.6;
      this.Sexe[1] += gap[1] * 0.6;
      if (g < this.stiction * 0.25) this.slipping = false;
    } else this.stuckMs++;
    // counts in the sensor's frame
    const dm = rot([this.Sexe[0] - old[0], this.Sexe[1] - old[1]], -this.phi);
    this.carry[0] += dm[0] * this.cpcm;
    this.carry[1] += -dm[1] * this.cpcm; // forward = negative dy (up on screen)
    const out: V2 = [Math.trunc(this.carry[0]), Math.trunc(this.carry[1])];
    this.carry[0] -= out[0];
    this.carry[1] -= out[1];
    return out;
  }

  busy(t: number) {
    return this.lifted(t) || this.comps.some((c) => c.kind !== "click" && c.kind !== "rebound" && t < c.t0 + c.T);
  }

  lastEnd() {
    return Math.max(-Infinity, ...this.comps.filter((c) => c.kind !== "click" && c.kind !== "rebound").map((c) => c.t0 + c.T));
  }
}
