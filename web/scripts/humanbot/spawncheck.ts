// Engine audit over the catalog: does spawning keep up for the whole run, and which
// shape does each bot get? An oracle player (perfect aim, no delay) shoots the
// nearest visible bot, so every map runs at its maximum kill rate.
//
//   npx esbuild scripts/humanbot/spawncheck.ts --bundle --platform=node --format=esm --outfile=<x>.mjs
//   node <x>.mjs [name filter] [--out file.json]
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { KvkMap } from "../../src/trainer/kvkMaps";
import { makeScenario } from "../../src/trainer/scenarios";
import type { Camera } from "../../src/trainer/world";
import { getSce } from "../../src/trainer/sce";
import { loadMap } from "./maps";
import { mulberry32 } from "./motor";

const ROOT = process.env.LAKAIM_ROOT ?? join(process.cwd(), "..");
const COACH = join(ROOT, "backend", "lakaim", "coach");
const maps: KvkMap[] = JSON.parse(readFileSync(join(COACH, "kovaaks_maps.json"), "utf-8")).maps;
const index = JSON.parse(readFileSync(join(COACH, "kovaaks_sce", "index.json"), "utf-8"));
const args = process.argv.slice(2);
const oi = args.indexOf("--out");
const outFile = oi >= 0 ? args[oi + 1] : null;
const filter = args.find((a, i) => !a.startsWith("--") && (oi < 0 || i !== oi + 1))?.toLowerCase() ?? null;
const verbose = !!filter;
(globalThis as any).__ORBIT = process.env.ORBIT === "1";
// the oracle stands for a player who looks where the map faces: it shoots only what is
// within ±FOV_YAW° of the spawn's facing and ±FOV_PITCH° of the horizon (0 = anywhere)
const FOV_YAW = +(process.env.FOV_YAW ?? 0);
const FOV_PITCH = +(process.env.FOV_PITCH ?? 0);
// a slower player: one shot every FIRE_MS (the oracle default is 60 ms)
const FIRE_MS = +(process.env.FIRE_MS ?? 60);
const HITCH_MS = +(process.env.HITCH_MS ?? 0);

type Row = {
  id: string;
  name: string;
  slots: number;
  dur: number;
  spawns: number;
  kills: number;
  aliveEarly: number;
  aliveLate: number;
  zeroMs: number; // time with no bot alive while some slot still has lives
  maxGapS: number; // longest stretch with no bot alive (s)
  respawnMaxS: number; // the longest respawn delay the .sce allows (s)
  spawnsHalf: [number, number]; // spawns in the first and second half of the run
  killsHalf: [number, number];
  inView: number; // mean share of the alive bots inside the view cone
  stalled: boolean;
  lastSpawnS: number;
  shapes: string[];
};
const rows: Row[] = [];
const FRAME = 7;
for (const m of maps) {
  if (!index[m.id]) continue;
  if (filter && !m.name.toLowerCase().includes(filter)) continue;
  const found = loadMap(m.name);
  if (!found) continue;
  const spec = found.spec;
  const sce = getSce(spec.origin!.sce!)!;
  const dur = Math.min(spec.durationMs, 120000);
  const realRandom = Math.random;
  Math.random = mulberry32(12345);
  try {
    const sc = makeScenario(spec.id, { ...spec, durationMs: dur }) as any;
    const cam: Camera = { yaw: 0, pitch: 0 };
    sc.start(0, cam);
    const hold = spec.interaction !== "click";
    const alive: number[] = [];
    let zeroMs = 0;
    let viewSum = 0;
    let viewN = 0;
    let gap = 0;
    let maxGap = 0;
    let lastFire = -1e9;
    // HITCH_MS: one long frame every 5 s (the browser stalls: alt-tab, a screenshot, a GC pause)
    for (let t = FRAME; t <= dur; t += HITCH_MS && t % 5000 < FRAME ? HITCH_MS : FRAME) {
      const inView = (a: any) => {
        if (!FOV_YAW) return true;
        const yaw = Math.abs((Math.atan2(a.pos.x, a.pos.z) * 180) / Math.PI);
        const pitch = Math.abs((Math.atan2(a.pos.y, Math.hypot(a.pos.x, a.pos.z)) * 180) / Math.PI);
        return yaw <= FOV_YAW && pitch <= FOV_PITCH;
      };
      const all = sc.aimPoints() as any[];
      const aims = all.filter((a) => !a.hidden && inView(a));
      viewSum += all.length ? all.filter((a) => inView(a)).length / all.length : 1;
      viewN++;
      if (aims.length) {
        aims.sort((a, b) => Math.hypot(a.pos.x, a.pos.y, a.pos.z) - Math.hypot(b.pos.x, b.pos.y, b.pos.z));
        const p = aims[0].pos;
        cam.yaw = (Math.atan2(p.x, p.z) * 180) / Math.PI;
        cam.pitch = (Math.atan2(p.y, Math.hypot(p.x, p.z)) * 180) / Math.PI;
      }
      sc.update(t, cam, hold && aims.length > 0);
      if (!hold && aims.length && t - lastFire >= FIRE_MS) {
        sc.fire(t, cam);
        lastFire = t;
      }
      const ins = sc.inspect(cam);
      const n = ins.bots.length;
      alive.push(n);
      if (verbose && t % 2002 < FRAME) {
        const ap = sc.aimPoints() as any[];
        console.log(`  ${(t / 1000).toFixed(1)}s`, ap.map((a) => `${Math.round((Math.atan2(a.pos.x, a.pos.z) * 180) / Math.PI)}°,${Math.round((Math.atan2(a.pos.y, Math.hypot(a.pos.x, a.pos.z)) * 180) / Math.PI)}°/${Math.round(Math.hypot(a.pos.x, a.pos.y, a.pos.z))}${a.hidden ? "H" : ""}`).join(" "), ins.bots.map((b: any) => b.hp.toFixed(0)).join(","));
      }
      if (n === 0 && ins.slots.some((s: any) => !s.done)) {
        zeroMs += FRAME;
        gap += FRAME;
        maxGap = Math.max(maxGap, gap);
      } else gap = 0;
      if (sc.over()) break;
    }
    const recs = sc.records() as any[];
    const q = Math.max(1, Math.floor(alive.length / 4));
    const avg = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / (xs.length || 1);
    const aliveEarly = avg(alive.slice(0, q));
    const aliveLate = avg(alive.slice(-q));
    const lastSpawn = Math.max(0, ...recs.map((r) => r.spawn_ms));
    const finite = sce.slots.every((s) => s.lives > 0);
    const ts = sce.timescale || 1;
    const respawnMax = Math.max(0, ...Object.values(sce.profiles).map((p) => Math.max(p.char.respawn[0], p.char.respawn[1]) / ts));
    const half = dur / 2;
    const spawnsHalf: [number, number] = [recs.filter((r) => r.spawn_ms < half).length, recs.filter((r) => r.spawn_ms >= half).length];
    const killsHalf: [number, number] = [recs.filter((r) => r.killed && r.end_ms < half).length, recs.filter((r) => r.killed && r.end_ms >= half).length];
    const shapes = [...new Set(Object.values(sce.profiles).map((p) => p.char.shape))];
    const row: Row = {
      id: m.id,
      name: m.name,
      slots: sce.slots.length,
      dur,
      spawns: recs.length,
      kills: recs.filter((r) => r.killed).length,
      aliveEarly: +aliveEarly.toFixed(2),
      aliveLate: +aliveLate.toFixed(2),
      zeroMs,
      maxGapS: +(maxGap / 1000).toFixed(2),
      respawnMaxS: +respawnMax.toFixed(2),
      spawnsHalf,
      killsHalf,
      inView: +(viewSum / (viewN || 1)).toFixed(3),
      // spawning stalls: the slots are not used up and either the second half spawns far less
      // than the first, or no bot is alive for much longer than the longest respawn delay
      stalled: !finite && !sc.over() && ((killsHalf[0] >= 3 && spawnsHalf[1] < spawnsHalf[0] * 0.5) || maxGap > respawnMax * 1000 + 2000),
      lastSpawnS: +(lastSpawn / 1000).toFixed(1),
      shapes,
    };
    rows.push(row);
    if (verbose) {
      console.log(JSON.stringify(row));
      console.log("  kovaaks", JSON.stringify(sc.kovaaks?.()), "durationMs", sc.durationMs);
      const per = Math.round(1000 / FRAME) * 5;
      const line: string[] = [];
      for (let i = 0; i < alive.length; i += per) line.push(`${Math.round((i * FRAME) / 1000)}s:${alive[i]}`);
      console.log("  alive", line.join(" "));
    }
  } catch (e) {
    console.log("ERR", m.name, (e as Error).message);
  } finally {
    Math.random = realRandom;
  }
}
const stalled = rows.filter((r) => r.stalled);
const shapeCount: Record<string, number> = {};
for (const r of rows) for (const s of r.shapes) shapeCount[s] = (shapeCount[s] ?? 0) + 1;
const iv = rows.map((r) => r.inView);
console.log(`in view: mean ${(iv.reduce((a, b) => a + b, 0) / (iv.length || 1)).toFixed(3)}; maps <50% in view ${iv.filter((x) => x < 0.5).length}`);
console.log(`${rows.length} maps; stalled ${stalled.length}; zero-alive>5s ${rows.filter((r) => r.zeroMs > 5000).length}; shapes ${JSON.stringify(shapeCount)}`);
if (!verbose) for (const r of stalled.slice(0, 60)) console.log("  stalled:", r.name, "alive", r.aliveEarly, "->", r.aliveLate, "spawns/half", r.spawnsHalf.join("/"), "gap", r.maxGapS, "respawn", r.respawnMaxS, "last", r.lastSpawnS);
if (outFile) writeFileSync(outFile, JSON.stringify(rows));
