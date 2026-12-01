// Checks the clutch (lifting and re-centring the mouse) at a very low sensitivity:
// every lift must happen at the edge, bring the hand back toward the centre, and
// the turn must go on in the same direction afterwards.
import { loadMap } from "./maps";
import { BODY, SKILL } from "./motor";
import { play } from "./play";

const [name, cm] = [process.argv[2], Number(process.argv[3] ?? 160)];
const found = loadMap(name)!;
const r = play(found.spec, { ...BODY, cm360: cm, dpi: 800 }, SKILL, 1, 40000);
const tr = r.truth as any;
const subs = tr.subs as number[][];
const dpc = 360 / cm / (800 / 2.54);
const mouse = r.session.mouse as [number, number, number][];
console.log(`${name} at ${cm} cm/360: ${tr.lifts} lifts, kills ${r.kills}, on target ${(r.onTargetFrac * 100).toFixed(0)}%`);
let ok = 0;
for (const L of tr.liftLog) {
  // counts in the 180 ms of the lift must be zero; the movement right before and right after
  const during = mouse.filter((m) => m[0] >= L.t && m[0] < L.t + 180);
  const before = mouse.filter((m) => m[0] >= L.t - 150 && m[0] < L.t).reduce((a, m) => a + m[1], 0) * dpc;
  const after = mouse.filter((m) => m[0] >= L.t + 180 && m[0] < L.t + 600).reduce((a, m) => a + m[1], 0) * dpc;
  const atEdge = Math.abs(L.A[0]) > 0.75 * Math.max(16, Math.min(45, cm * 0.3)) || Math.abs(L.A[1]) > 0.75 * Math.max(9, Math.min(20, cm * 0.12));
  const goodLift = atEdge && during.length === 0;
  if (goodLift) ok++;
  console.log(`  t ${String(L.t).padStart(5)} ms  arm at x ${L.A[0].toFixed(1).padStart(6)} cm y ${L.A[1].toFixed(1).padStart(5)} cm  (${L.why})  last arm move x ${L.lastMove[0].toFixed(1).padStart(5)} cm  counts while lifted: ${during.length}  yaw 150 ms before ${before.toFixed(1).padStart(6)}°, 420 ms after ${after.toFixed(1).padStart(6)}°`);
}
console.log(`${ok}/${tr.liftLog.length} lifts with the hand at the edge and the sensor silent while in the air`);
const prim = subs.filter((s) => s[2] === 0).length;
console.log(`primaries ${prim}, corrections ${subs.filter((s) => s[2] === 1).length}`);
