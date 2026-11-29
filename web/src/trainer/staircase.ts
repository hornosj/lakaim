// Adaptive staircase from psychophysics, with no dependencies: the same code
// runs in the browser, in the bot and in the harness.
//
// "2-up, 1-down" rule: two wins in a row make it harder, one loss makes it
// easier. Converges to ~70.7% success (Levitt, 1971). The step is
// multiplicative and gets finer after a few reversals, so it settles
// without oscillating.

export interface StaircaseConfig {
  param: string; // what is being adapted (e.g. "speed")
  start: number;
  min: number;
  max: number;
  harderIs: "up" | "down"; // speed: higher is harder
  step: number; // multiplicative, > 1 (e.g. 1.12 = 12%)
  fineStep: number; // step after `fineAfter` reversals
  fineAfter: number;
  upAfter: number; // wins in a row before it gets harder (2)
}

export interface StaircaseState {
  value: number;
  streak: number; // wins in a row since the last change
  lastDir: 0 | 1 | -1; // last change direction: +1 harder, -1 easier
  reversals: number[]; // values where the direction reversed
  trials: number;
}

export function startStaircase(c: StaircaseConfig): StaircaseState {
  return { value: clamp(c.start, c.min, c.max), streak: 0, lastDir: 0, reversals: [], trials: 0 };
}

function clamp(v: number, lo: number, hi: number) {
  return Math.max(lo, Math.min(hi, v));
}

/** records a trial's result and returns the new state (does not mutate the previous one) */
export function stepStaircase(c: StaircaseConfig, s: StaircaseState, success: boolean): StaircaseState {
  const next: StaircaseState = { ...s, reversals: [...s.reversals], trials: s.trials + 1 };
  let dir: 0 | 1 | -1 = 0;
  if (success) {
    next.streak = s.streak + 1;
    if (next.streak >= c.upAfter) {
      dir = 1;
      next.streak = 0;
    }
  } else {
    next.streak = 0;
    dir = -1;
  }
  if (dir === 0) return next;
  if (s.lastDir !== 0 && dir !== s.lastDir) next.reversals.push(s.value);
  next.lastDir = dir;
  const f = next.reversals.length >= c.fineAfter ? c.fineStep : c.step;
  const harder = c.harderIs === "up" ? s.value * f : s.value / f;
  const easier = c.harderIs === "up" ? s.value / f : s.value * f;
  next.value = clamp(dir === 1 ? harder : easier, c.min, c.max);
  return next;
}

/** equilibrium estimate: geometric mean of the latest reversals, discarding the
 *  first ones (the approach phase). null if it has not converged. */
export function equilibrium(reversals: number[], discard = 2, minUsed = 4): number | null {
  const used = reversals.slice(discard);
  if (used.length < minUsed) return null;
  const last = used.slice(-8);
  return Math.exp(last.reduce((a, v) => a + Math.log(v), 0) / last.length);
}
