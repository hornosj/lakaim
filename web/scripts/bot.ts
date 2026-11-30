// A bot that plays the catalog scenarios with the SAME engine as the browser
// (scenarios.ts) and records sessions in the real format. It serves as an
// end-to-end check: engine → session → Python analysis.
//
//   npx esbuild scripts/bot.ts --bundle --platform=node --outfile=<output>.mjs --format=esm
//   node <output>.mjs <output folder>

import { existsSync, readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { gunzipSync } from "node:zlib";
import { families, TIERS, type ScenarioSpec } from "../src/trainer/catalog";
import { kvkSpec, type KvkMap } from "../src/trainer/kvkMaps";
import { makeScenario } from "../src/trainer/scenarios";
import { registerSce, type SceMap, type SceSummary } from "../src/trainer/sce";
import { angularSep, type Camera } from "../src/trainer/world";

const DPC = 0.028; // 800 DPI, 0.4 in Valorant
const FRAME_MS = 1000 / 144; // the engine advances per frame
const LAG_MS = Number(process.env.BOT_LAG_MS ?? 90); // the bot chases the position from 90 ms ago
const GAIN = Number(process.env.BOT_GAIN ?? 9); // per second: how much of the error it corrects

function angles(p: { x: number; y: number; z: number }): [number, number] {
  const yaw = (Math.atan2(p.x, p.z) * 180) / Math.PI;
  const pitch = (Math.atan2(p.y, Math.hypot(p.x, p.z)) * 180) / Math.PI;
  return [yaw, pitch];
}

function play(id: string, spec?: ScenarioSpec) {
  const sc = makeScenario(id, spec);
  const cam: Camera = { yaw: 0, pitch: 0 };
  const mouse: [number, number, number][] = [];
  const clicks: [number, "down" | "up", number][] = [];
  const history: { t: number; aim: [number, number] | null }[] = [];
  // a composed scenario changes interaction between phases: the bot follows it
  let holdy = sc.interaction !== "click";
  let carryX = 0;
  let carryY = 0;
  let nextClick = 0;
  sc.start(0, cam);
  if (holdy) clicks.push([0, "down", -1]);
  for (let t = 0; t <= sc.durationMs; t += 1) {
    // every 1 ms the bot moves the mouse toward the target from LAG_MS ago
    const live = sc.targets();
    let aim: [number, number] | null = null;
    let best = Infinity;
    for (const tg of live) {
      const sep = angularSep(cam, tg.pos);
      if (sep < best) {
        best = sep;
        aim = angles(tg.pos);
      }
    }
    history.push({ t, aim });
    const past = history[Math.max(0, history.length - 1 - LAG_MS)].aim;
    if (past) {
      const dyaw = (past[0] - cam.yaw) * GAIN * 0.001;
      const dpitch = (past[1] - cam.pitch) * GAIN * 0.001;
      carryX += dyaw / DPC;
      carryY += -dpitch / DPC;
      const dx = Math.trunc(carryX);
      const dy = Math.trunc(carryY);
      carryX -= dx;
      carryY -= dy;
      if (dx || dy) {
        cam.yaw += dx * DPC;
        cam.pitch -= dy * DPC;
        mouse.push([t, dx, dy]);
      }
    }
    if (t % Math.round(FRAME_MS) === 0) {
      sc.update(t, cam, holdy);
      const nowHoldy = sc.interaction !== "click";
      if (nowHoldy !== holdy) {
        clicks.push([t, nowHoldy ? "down" : "up", -1]);
        holdy = nowHoldy;
      }
      if (!holdy && t >= nextClick && sc.targets().some((tg) => angularSep(cam, tg.pos) <= (tg.rec.r / Math.hypot(tg.pos.x, tg.pos.y, tg.pos.z)) * 57.2958 * 0.8)) {
        const hit = sc.fire(t, cam);
        clicks.push([t, "down", hit], [t + 20, "up", -1]);
        nextClick = t + 60;
      }
    }
  }
  if (holdy) clicks.push([sc.durationMs, "up", -1]);
  sc.finish(sc.durationMs);
  return {
    schema: 1,
    trainer_version: 3,
    scenario: id,
    spec: sc.spec,
    started_at: "2026-11-24T00:00:00Z",
    duration_ms: sc.durationMs,
    settings: { dpi: 800, game: "valorant", sens: 0.4, deg_per_count: DPC, fov_h: 103, cm_per_360: 40.8 },
    client: {
      user_agent: "bot",
      input_event: "pointerrawupdate",
      unadjusted_movement: true,
      screen: [1920, 1080],
      device_pixel_ratio: 1,
      frames: 0,
    },
    mouse,
    clicks,
    targets: sc.records(),
    target_path: sc.path(),
    adaptive_trace: sc.trace(),
  };
}

// --spec <spec.json> <session.json>: plays one scenario spec (a composed one included)
// and prints kills per phase
function specFile(path: string, out: string) {
  const spec: ScenarioSpec = JSON.parse(readFileSync(path, "utf-8"));
  const sess = play(spec.id, spec);
  writeFileSync(out, JSON.stringify(sess));
  const phases = spec.phases ?? [{ name: spec.name, durationMs: spec.durationMs }];
  let t0 = 0;
  phases.forEach((ph, k) => {
    const t1 = t0 + ph.durationMs;
    const ts = sess.targets.filter((tg) => tg.spawn_ms >= t0 && tg.spawn_ms < t1);
    console.log(`phase ${k + 1} ${ph.name.padEnd(28)} ${String(ts.length).padStart(3)} targets ${String(ts.filter((x) => x.killed).length).padStart(3)} killed`);
    t0 = t1;
  });
}

// --kvk <kovaaks_maps.json> <folder> [per subcategory]: converts ALL the KovaaK's
// maps, checks the value ranges and plays a sample from each subcategory
function kvk(mapsPath: string, out: string, perSub: number) {
  const maps: KvkMap[] = JSON.parse(readFileSync(mapsPath, "utf-8")).maps;
  const problems: string[] = [];
  const bySub = new Map<string, ScenarioSpec[]>();
  for (const m of maps) {
    const s = kvkSpec(m);
    const speed = "speed" in s.motion ? s.motion.speed : 0;
    if (!(s.radiusDeg >= 0.3 && s.radiusDeg <= 3.5)) problems.push(`${m.name}: radius ${s.radiusDeg}`);
    if (speed > 140) problems.push(`${m.name}: speed ${speed}`);
    if (!(s.targets >= 1 && s.targets <= 6)) problems.push(`${m.name}: ${s.targets} targets`);
    if (s.interaction === "hold-kill" && !(s.hpMs > 0)) problems.push(`${m.name}: hold-kill with no health`);
    if (s.interaction === "track" && s.targets !== 1) problems.push(`${m.name}: tracking with ${s.targets} targets`);
    if (!s.origin?.rules.length) problems.push(`${m.name}: no rules`);
    bySub.set(m.subcategory, [...(bySub.get(m.subcategory) ?? []), s]);
  }
  console.log(`${maps.length} maps converted, ${problems.length} problems`);
  problems.slice(0, 20).forEach((p) => console.log("  " + p));
  mkdirSync(out, { recursive: true });
  for (const [sub, specs] of bySub) {
    const step = Math.max(1, Math.floor(specs.length / perSub));
    for (const s of specs.filter((_, i) => i % step === 0).slice(0, perSub)) {
      const sess = play(s.id, s);
      writeFileSync(join(out, `${s.id}.json`), JSON.stringify(sess));
      const killed = sess.targets.filter((t) => t.killed).length;
      console.log(`${sub.padEnd(20)} ${s.name.slice(0, 34).padEnd(34)} ${s.interaction.padEnd(9)} r ${s.radiusDeg.toFixed(2)}  ${s.motion.kind.padEnd(7)} targets ${String(sess.targets.length).padStart(3)} killed ${String(killed).padStart(3)}`);
    }
  }
  if (problems.length) process.exit(1);
}

// --sce <kovaaks_maps.json> <kovaaks_sce folder> <out folder> [how many]: the maps
// with a .sce run as the real map (sce.ts); checks the summaries of all of them
// and plays a sample, checking that the bot can hit and that nothing is NaN
function sce(mapsPath: string, dir: string, out: string, n: number) {
  const index: Record<string, SceSummary> = JSON.parse(readFileSync(join(dir, "index.json"), "utf-8"));
  const maps: KvkMap[] = JSON.parse(readFileSync(mapsPath, "utf-8")).maps.filter((m: KvkMap) => index[m.id]).map((m: KvkMap) => ({ ...m, sce: index[m.id] }));
  const problems: string[] = [];
  for (const m of maps) {
    const s = kvkSpec(m);
    if (!(s.radiusDeg > 0.03 && s.radiusDeg < 15)) problems.push(`${m.name}: radius ${s.radiusDeg}`);
    if (!(s.targets >= 1 && s.targets <= 40)) problems.push(`${m.name}: ${s.targets} bots`);
    if (!(s.durationMs > 0)) problems.push(`${m.name}: duration ${s.durationMs}`);
  }
  console.log(`${maps.length} maps with a .sce, ${problems.length} problems`);
  problems.slice(0, 30).forEach((p) => console.log("  " + p));
  mkdirSync(out, { recursive: true });
  const step = Math.max(1, Math.floor(maps.length / n));
  for (const m of maps.filter((_, i) => i % step === 0).slice(0, n)) {
    const file = join(dir, `${m.sce!.workshop_id}.json.gz`);
    if (!existsSync(file)) continue;
    registerSce(JSON.parse(gunzipSync(readFileSync(file)).toString("utf-8")) as SceMap);
    const spec = kvkSpec(m);
    const sess = play(spec.id, { ...spec, durationMs: Math.min(spec.durationMs, 30_000) });
    const bad = sess.target_path.some((r) => !r.every(Number.isFinite)) || sess.targets.some((t) => ![t.x, t.y, t.z, t.r].every(Number.isFinite));
    if (bad) problems.push(`${m.name}: NaN in the session`);
    const hits = sess.clicks.filter((c) => c[1] === "down" && c[2] >= 0).length;
    writeFileSync(join(out, `${spec.id}.json`), JSON.stringify(sess));
    const killed = sess.targets.filter((t) => t.killed).length;
    console.log(`${m.name.slice(0, 36).padEnd(36)} ${spec.interaction.padEnd(9)} r ${spec.radiusDeg.toFixed(2)} ${spec.motion.kind.padEnd(7)} bots ${String(spec.targets).padStart(2)} spawned ${String(sess.targets.length).padStart(4)} killed ${String(killed).padStart(4)} hits ${String(hits).padStart(4)} path ${String(sess.target_path.length).padStart(5)}`);
  }
  if (problems.length) process.exit(1);
}

const specAt = process.argv.indexOf("--spec");
if (specAt >= 0) {
  const [path, out] = process.argv.slice(specAt + 1);
  specFile(path, out);
  process.exit(0);
}
const sceAt = process.argv.indexOf("--sce");
if (sceAt > 0) {
  const [maps, dir, out, n] = process.argv.slice(sceAt + 1);
  sce(maps, dir, out ?? "bot-sce", Number(n ?? 12));
  process.exit(0);
}

// accepts `node bot.mjs --kvk ...` and `npm run bot -- --kvk ...` (npm puts the folder first)
const kvkAt = process.argv.indexOf("--kvk");
if (kvkAt > 0) {
  const [maps, out, per] = process.argv.slice(kvkAt + 1);
  kvk(maps, out ?? "bot-kvk", Number(per ?? 3));
  process.exit(0);
}

const out = process.argv[2] ?? "bot-sessions";
mkdirSync(out, { recursive: true });
for (const f of families()) {
  for (const tier of TIERS) {
    const id = `${f.family}-${tier.id}`;
    const s = play(id);
    writeFileSync(join(out, `${id}.json`), JSON.stringify(s));
    const yaws = s.target_path.map((r) => (Math.atan2(r[2], 20) * 180) / Math.PI);
    const maxYaw = yaws.length ? Math.max(...yaws.map(Math.abs)) : 0;
    console.log(
      `${id.padEnd(26)} targets ${String(s.targets.length).padStart(3)}  killed ${String(s.targets.filter((t) => t.killed).length).padStart(3)}  path ${String(s.target_path.length).padStart(5)}  max |yaw| ${maxYaw.toFixed(1)}°`,
    );
  }
}
