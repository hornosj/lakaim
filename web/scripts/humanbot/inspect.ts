// Prints what the engine exposes of a research/catalog map over its first seconds.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { gunzipSync } from "node:zlib";
import { sceScenario, type SceMap } from "../../src/trainer/sce";
import type { ScenarioSpec } from "../../src/trainer/catalog";
const [file] = process.argv.slice(2);
const m = JSON.parse(gunzipSync(readFileSync(file)).toString("utf-8")) as SceMap;
const spec = { id: "x", name: m.name, interaction: "track", durationMs: 60000 } as unknown as ScenarioSpec;
const sc = sceScenario(spec, m) as any;
const cam = { yaw: 0, pitch: 0 };
sc.start(0, cam);
for (let t = 7; t < 3000; t += 7) {
  sc.update(t, cam, false);
  if (t % 700 === 0) console.log(t, JSON.stringify(sc.aimPoints().map((a: any) => ({ id: a.id, yaw: +(Math.atan2(a.pos.x, a.pos.z) * 57.3).toFixed(1), pitch: +(Math.atan2(a.pos.y, Math.hypot(a.pos.x, a.pos.z)) * 57.3).toFixed(1), d: Math.round(Math.hypot(a.pos.x, a.pos.y, a.pos.z)), r: a.r, hidden: a.hidden }))));
}
console.log("score", JSON.stringify((m as any).score), "weapon", JSON.stringify((m as any).player?.weapon));
