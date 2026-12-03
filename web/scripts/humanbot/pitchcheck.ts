// Is the crosshair following the target's height, or drifting? (debug aid)
import { loadMap } from "./maps";
import { BODY, SKILL } from "./motor";
import { play } from "./play";
const [name, cm] = [process.argv[2], Number(process.argv[3] ?? 160)];
const r = play(loadMap(name)!.spec, { ...BODY, cm360: cm, dpi: 800 }, SKILL, 1, 40000);
const dpc = 360 / cm / (800 / 2.54);
let pitch = 0;
let yaw = 0;
const cam: Record<number, [number, number]> = {};
let k = 0;
const ms = r.session.mouse as [number, number, number][];
for (let t = 0; t <= 40000; t++) {
  while (k < ms.length && ms[k][0] <= t) {
    yaw += ms[k][1] * dpc;
    pitch -= ms[k][2] * dpc;
    k++;
  }
  if (t % 2000 === 0) cam[t] = [yaw, pitch];
}
const tp = r.session.tpath as number[][];
for (const t of Object.keys(cam).map(Number)) {
  const row = tp.filter((x) => Math.abs(x[0] - t) < 8)[0];
  console.log(`t ${String(t).padStart(5)}  crosshair yaw ${cam[t][0].toFixed(1).padStart(7)} pitch ${cam[t][1].toFixed(1).padStart(6)}   target yaw ${row ? row[2].toFixed(1).padStart(7) : "   -   "} pitch ${row ? row[3].toFixed(1).padStart(6) : "  -  "}`);
}
