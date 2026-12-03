// Technique deficits planted on top of a player, and a population of players.
//
// Every parameter a deficit touches also varies across the population (people
// differ), and each deficit moves it by about TWO population standard
// deviations. So detecting a deficit means telling it apart from the natural
// spread of people, not from a noise-free background.

import { BODY, SKILL, gauss, mulberry32, type Body, type Skill } from "./motor";

export interface Player {
  name: string;
  body: Body;
  skill: Skill;
}

type Patch = (p: Player) => Player;
const sk = (f: (s: Skill) => Partial<Skill>): Patch => (p) => ({ ...p, skill: { ...p.skill, ...f(p.skill) } });
const bd = (f: (b: Body) => Partial<Body>): Patch => (p) => ({ ...p, body: { ...p.body, ...f(p.body) } });
const clamp = (x: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, x));

/** population spread (log-SD for multiplicative parameters, SD for additive ones) */
export const SPREAD = {
  rtMs: 0.1, // log
  noise: 0.2, // log, every noise multiplier
  primaryGain: 0.03, // sd
  tension: 0.12, // sd
  predict: 0.13, // sd
  confirm: 0.4, // log
  aimTol: 0.07, // sd
  corrLatency: 0.1, // log
  rotationComp: 0.08, // sd
  stopStyle: 0.12, // sd (around 0.15, floored at 0)
  handoffMs: 8, // sd (around 8 ms)
  percept: 0.25, // log
};

export const DEFICITS: Record<string, { what: string; patch: Patch }> = {
  none: { what: "no deficit", patch: (p) => p },
  slow_reaction: { what: "reaction +45 ms", patch: sk((s) => ({ rtMs: s.rtMs + 45 })) },
  flick_noise: { what: "ballistic primary ×1.5 noisier (direction too)", patch: sk((s) => ({ primaryNoiseMul: s.primaryNoiseMul * 1.5, dirNoiseDeg: s.dirNoiseDeg * 1.5 })) },
  overflick: { what: "primary gain +0.07 (lands past)", patch: sk((s) => ({ primaryGain: s.primaryGain + 0.07 })) },
  heavy_underflick: { what: "primary gain −0.08 (lands well short)", patch: sk((s) => ({ primaryGain: s.primaryGain - 0.08 })) },
  micro_noise: { what: "corrections ×1.5 noisier", patch: sk((s) => ({ corrNoiseMul: s.corrNoiseMul * 1.5 })) },
  finger_noise: {
    what: "finger segment ×1.5 noisier",
    patch: sk((s) => ({ noiseRel: { ...s.noiseRel, finger: s.noiseRel.finger * 1.5 }, noiseFloorCm: { ...s.noiseFloorCm, finger: s.noiseFloorCm.finger * 1.5 } })),
  },
  arm_noise: {
    what: "arm segment ×1.5 noisier",
    patch: sk((s) => ({ noiseRel: { ...s.noiseRel, arm: s.noiseRel.arm * 1.5 }, noiseFloorCm: { ...s.noiseFloorCm, arm: s.noiseFloorCm.arm * 1.5 } })),
  },
  death_grip: { what: "grip tension +0.3", patch: sk((s) => ({ tension: clamp(s.tension + 0.3, 0, 1) })) },
  loose_grip: { what: "grip tension −0.25", patch: sk((s) => ({ tension: clamp(s.tension - 0.25, 0, 1) })) },
  vertical: { what: "forward/back axis ×1.5 noisier", patch: sk((s) => ({ verticalMul: s.verticalMul * 1.5 })) },
  no_predict: { what: "prediction −0.3 (chases the seen position)", patch: sk((s) => ({ predict: Math.max(0, s.predict - 0.3) })) },
  over_predict: { what: "prediction +0.3 (extrapolates too far)", patch: sk((s) => ({ predict: s.predict + 0.3 })) },
  jerky_pursuit: { what: "pursuit velocity ×1.5 noisier", patch: sk((s) => ({ velNoiseRel: s.velNoiseRel * 1.5 })) },
  shoot_through: { what: "fires while sliding (confirm speed ×2.2, wider tolerance)", patch: sk((s) => ({ confirmDegS: s.confirmDegS * 2.2, aimTol: Math.min(1, s.aimTol + 0.14) })) },
  over_confirm: { what: "waits to be still and centred (confirm speed ×0.45)", patch: sk((s) => ({ confirmDegS: s.confirmDegS * 0.45, aimTol: s.aimTol - 0.14 })) },
  slow_correction: { what: "correction loop +22% latency", patch: sk((s) => ({ corrLatencyMs: s.corrLatencyMs * 1.22, intermittentMs: s.intermittentMs * 1.22 })) },
  poor_blend: { what: "arm plan ignores more of the mouse's rotation (−0.16)", patch: bd((b) => ({ rotationComp: b.rotationComp - 0.16 })) },
  no_fingers: { what: "fingers barely move the mouse (crossover ×0.35)", patch: bd((b) => ({ fingerCrossCm: b.fingerCrossCm * 0.35, fingerCrossYCm: b.fingerCrossYCm * 0.35 })) },
  tension_stop: { what: "stops flicks by tensing: rebound + lockout (+0.25)", patch: sk((s) => ({ stopStyle: s.stopStyle + 0.25 })) },
  handoff_delay: { what: "changing the leading segment costs +16 ms", patch: sk((s) => ({ handoffMs: s.handoffMs + 16 })) },
  poor_reading: { what: "perception of the target ×1.65 noisier", patch: sk((s) => ({ perceptPos: s.perceptPos * 1.65, perceptVel: s.perceptVel * 1.65 })) },
};

/** A population of plausible players around the reference: sensitivity (3–160
 *  cm/360), grip style and every technique parameter vary; nobody is the
 *  reference exactly. */
export function population(n: number, seed: number, gear = false): Player[] {
  const rnd = mulberry32(seed);
  const jit = (x: number, rel: number) => x * Math.exp(gauss(rnd) * rel);
  const add = (x: number, sd: number) => x + gauss(rnd) * sd;
  const out: Player[] = [];
  for (let i = 0; i < n; i++) {
    const cm360 = Math.round(Math.exp(Math.log(3) + rnd() * (Math.log(160) - Math.log(3))) * 10) / 10;
    const dpi = cm360 < 8 ? 3200 : cm360 < 20 ? 1600 : [800, 1600][Math.floor(rnd() * 2)];
    const finger = 0.2 + rnd() * 0.9; // grip: palm-ish .. fingertip
    const body: Body = {
      ...BODY,
      cm360,
      dpi,
      wristToSensorCm: jit(BODY.wristToSensorCm, 0.1),
      fingerCrossCm: finger,
      fingerCrossYCm: finger * 1.5,
      wristCrossCm: jit(BODY.wristCrossCm, 0.25),
      rotationComp: clamp(add(0.85, SPREAD.rotationComp), 0.55, 1),
    };
    if (gear) {
      body.pad = ["glass", "speed", "balanced", "control"][Math.floor(rnd() * 4)];
      body.mouseG = Math.round(40 + rnd() * 80); // 40–120 g
    }
    const noise = () => jit(1, SPREAD.noise);
    const skill: Skill = {
      ...SKILL,
      rtMs: jit(SKILL.rtMs, SPREAD.rtMs),
      visualDelayMs: Math.round(jit(SKILL.visualDelayMs, 0.08)),
      corrLatencyMs: jit(SKILL.corrLatencyMs, SPREAD.corrLatency),
      intermittentMs: jit(SKILL.intermittentMs, SPREAD.corrLatency),
      speedScale: jit(SKILL.speedScale, 0.1),
      primaryGain: clamp(add(SKILL.primaryGain, SPREAD.primaryGain), 0.86, 1.04),
      noiseRel: { arm: SKILL.noiseRel.arm * noise(), wrist: SKILL.noiseRel.wrist * noise(), finger: SKILL.noiseRel.finger * noise() },
      dirNoiseDeg: jit(SKILL.dirNoiseDeg, SPREAD.noise),
      primaryNoiseMul: noise(),
      corrNoiseMul: noise(),
      verticalMul: noise(),
      predict: clamp(add(SKILL.predict, SPREAD.predict), 0.3, 1.2),
      velNoiseRel: jit(SKILL.velNoiseRel, SPREAD.noise),
      confirmDegS: jit(SKILL.confirmDegS, SPREAD.confirm),
      aimTol: clamp(add(SKILL.aimTol, SPREAD.aimTol), 0.45, 0.95),
      tension: clamp(add(SKILL.tension, SPREAD.tension), 0.05, 0.75),
      tremorCm: jit(SKILL.tremorCm, 0.25),
      stictionScale: jit(1, 0.3), // mouse feet and pad differ
      stopStyle: clamp(add(0.15, SPREAD.stopStyle), 0, 0.6),
      handoffMs: clamp(add(8, SPREAD.handoffMs), 0, 30),
      perceptPos: jit(SKILL.perceptPos, SPREAD.percept),
      perceptVel: jit(SKILL.perceptVel, SPREAD.percept),
    };
    out.push({ name: `p${i + 1}`, body, skill });
  }
  return out;
}
