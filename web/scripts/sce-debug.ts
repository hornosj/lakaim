// Debug one map: aims straight at each bot and reports what the shot meets.
//   esbuild scripts/sce-debug.ts --bundle --platform=node --format=esm --outfile=<x>.mjs && node <x>.mjs <dir> <name>
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { gunzipSync } from "node:zlib";
import { sceScenario, type SceMap } from "../src/trainer/sce";
import type { ScenarioSpec } from "../src/trainer/catalog";

const [dir, name] = process.argv.slice(2);
let m: SceMap | null = null;
for (const f of readdirSync(dir)) {
  if (!f.endsWith(".json.gz")) continue;
  const d = JSON.parse(gunzipSync(readFileSync(join(dir, f))).toString("utf-8")) as SceMap;
  if (d.name === name) m = d;
}
if (!m) throw new Error("map not found");
const spec = { id: "x", name: m.name, interaction: "hold-kill", durationMs: 10000 } as unknown as ScenarioSpec;
const sc = sceScenario(spec, m) as ReturnType<typeof sceScenario> & { inspect(c: { yaw: number; pitch: number }): any };
const cam = { yaw: 0, pitch: 0 };
sc.start(0, cam);
for (let t = 1; t < 1500; t += 7) sc.update(t, cam, false);
const info0 = sc.inspect(cam);
console.log("slots", JSON.stringify(info0.slots), "bots", info0.bots.length);
for (const tg of sc.targets()) {
  const yaw = (Math.atan2(tg.pos.x, tg.pos.z) * 180) / Math.PI;
  const pitch = (Math.atan2(tg.pos.y, Math.hypot(tg.pos.x, tg.pos.z)) * 180) / Math.PI;
  const c = { yaw, pitch };
  const info = sc.inspect(c);
  console.log(`bot ${tg.rec.id} yaw ${yaw.toFixed(2)} pitch ${pitch.toFixed(2)} r ${tg.rec.r.toFixed(3)} rawHit ${JSON.stringify(info.rawHit)} wall ${info.wall}`);
}
console.log(JSON.stringify(info0.bots.slice(0, 3)));
// hold the trigger on bot 1 for 400 ms
const first = sc.targets()[0];
if (first) {
  const c = { yaw: (Math.atan2(first.pos.x, first.pos.z) * 180) / Math.PI, pitch: (Math.atan2(first.pos.y, Math.hypot(first.pos.x, first.pos.z)) * 180) / Math.PI };
  let kills = 0;
  for (let t = 1500; t < 1900; t += 7) kills += sc.update(t, c, true).kills.length;
  console.log("held 400 ms on bot 1: kills", kills, sc.hud());
}
if (first) {
  const c = { yaw: (Math.atan2(first.pos.x, first.pos.z) * 180) / Math.PI, pitch: (Math.atan2(first.pos.y, Math.hypot(first.pos.x, first.pos.z)) * 180) / Math.PI };
  for (let t = 2000; t < 2060; t += 7) {
    const ev = sc.update(t, c, true);
    const b = sc.inspect(c).bots.find((x: { id: number }) => x.id === first.rec.id);
    console.log(t, "kills", ev.kills, "hp", b?.hp, sc.hud().detail);
  }
}
