// Um robÃ´ que joga os cenÃ¡rios do catÃ¡logo com o MESMO motor do navegador
// (scenarios.ts) e grava sessÃµes no formato real. Serve de prova de ponta a
// ponta: motor â†’ sessÃ£o â†’ anÃ¡lise Python.
//
//   npx esbuild scripts/bot.ts --bundle --platform=node --outfile=<saÃ­da>.mjs --format=esm
//   node <saÃ­da>.mjs <pasta de saÃ­da>

import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { families, TIERS } from "../src/trainer/catalog";
import { makeScenario } from "../src/trainer/scenarios";
import { angularSep, type Camera } from "../src/trainer/world";

const DPC = 0.028; // 800 DPI, 0,4 no Valorant
const FRAME_MS = 1000 / 144; // o motor avanÃ§a por quadro
const LAG_MS = Number(process.env.BOT_LAG_MS ?? 90); // o robÃ´ persegue a posiÃ§Ã£o de 90 ms atrÃ¡s
const GAIN = Number(process.env.BOT_GAIN ?? 9); // por segundo: quanto do erro ele corrige

function angles(p: { x: number; y: number; z: number }): [number, number] {
  const yaw = (Math.atan2(p.x, p.z) * 180) / Math.PI;
  const pitch = (Math.atan2(p.y, Math.hypot(p.x, p.z)) * 180) / Math.PI;
  return [yaw, pitch];
}

function play(id: string) {
  const sc = makeScenario(id);
  const cam: Camera = { yaw: 0, pitch: 0 };
  const mouse: [number, number, number][] = [];
  const clicks: [number, "down" | "up", number][] = [];
  const history: { t: number; aim: [number, number] | null }[] = [];
  const holdy = sc.interaction !== "click";
  let carryX = 0;
  let carryY = 0;
  let nextClick = 0;
  sc.start(0, cam);
  if (holdy) clicks.push([0, "down", -1]);
  for (let t = 0; t <= sc.durationMs; t += 1) {
    // a cada 1 ms o robÃ´ mexe o mouse rumo ao alvo de LAG_MS atrÃ¡s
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
  };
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
      `${id.padEnd(26)} alvos ${String(s.targets.length).padStart(3)}  abatidos ${String(s.targets.filter((t) => t.killed).length).padStart(3)}  trajetÃ³ria ${String(s.target_path.length).padStart(5)}  |yaw| mÃ¡x ${maxYaw.toFixed(1)}Â°`,
    );
  }
}
