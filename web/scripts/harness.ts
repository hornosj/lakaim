// Harness dos cenários adaptativos: jogadores simulados com parâmetros humanos
// jogam um cenário com o MOTOR REAL do navegador (scenarios.ts), com sementes
// fixas, e gravam sessões no formato real. A análise Python lê essas sessões.
//
//   npx esbuild scripts/harness.ts --bundle --platform=node --format=esm --outfile=<x>.mjs
//   node <x>.mjs <pasta> [cenário] [sementes]
//
// Um jogador simulado:
//   reactionMs  quanto espera depois que o alvo nasce até começar a se mexer
//   lagMs       atraso de percepção: persegue onde o alvo ESTAVA há lagMs
//   gain        quanto do erro corrige por segundo (a agressividade da mão)
//   noiseDeg    ruído de mira no momento do clique (desvio padrão, graus)
//   aimTolerance clica quando acha que está dentro desta fração do raio

import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { families, TIERS, type ScenarioSpec } from "../src/trainer/catalog";
import { join } from "node:path";
import { makeScenario } from "../src/trainer/scenarios";
import { equilibrium, startStaircase, stepStaircase } from "../src/trainer/staircase";
import { angularSep, type Camera } from "../src/trainer/world";

export interface Player {
  name: string;
  reactionMs: number;
  lagMs: number;
  gain: number;
  noiseDeg: number;
  aimTolerance: number;
  /** quanto do próprio atraso ele compensa prevendo o movimento do alvo (0 a 1).
   *  Sem isso o jogador simulado só persegue o passado e nunca alcança alvo em
   *  movimento; gente de verdade prevê. */
  predict: number;
}

export const PLAYERS: Player[] = [
  { name: "iniciante", reactionMs: 260, lagMs: 110, gain: 7, noiseDeg: 0.55, aimTolerance: 0.9, predict: 0.45 },
  { name: "medio", reactionMs: 200, lagMs: 80, gain: 10, noiseDeg: 0.35, aimTolerance: 0.75, predict: 0.65 },
  { name: "bom", reactionMs: 170, lagMs: 55, gain: 14, noiseDeg: 0.22, aimTolerance: 0.6, predict: 0.8 },
  { name: "elite", reactionMs: 150, lagMs: 35, gain: 20, noiseDeg: 0.12, aimTolerance: 0.5, predict: 0.9 },
];

const VEL_WINDOW_MS = 30; // janela para estimar a velocidade percebida do alvo
const TREMOR_DEG_S = 90; // tremor de velocidade por grau de ruído do jogador (iniciante ≈ 50°/s de ruído)

const DPC = 0.028;

function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function gauss(rnd: () => number) {
  const u = Math.max(1e-12, rnd());
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * rnd());
}

function angles(p: { x: number; y: number; z: number }): [number, number] {
  return [(Math.atan2(p.x, p.z) * 180) / Math.PI, (Math.atan2(p.y, Math.hypot(p.x, p.z)) * 180) / Math.PI];
}

export function play(id: string, player: Player, seed: number, spec: ScenarioSpec | null = null) {
  const rnd = mulberry32(seed);
  const realRandom = Math.random;
  Math.random = rnd; // o motor sorteia com a mesma semente
  try {
    const sc = makeScenario(id, spec);
    const cam: Camera = { yaw: 0, pitch: 0 };
    const mouse: [number, number, number][] = [];
    const clicks: [number, "down" | "up", number][] = [];
    const seen: { t: number; aim: [number, number] | null; id: number }[] = [];
    let carryX = 0;
    let carryY = 0;
    let nextClick = 0;
    let currentId = -1;
    let movingFrom = 0;
    const holding = sc.interaction !== "click"; // tracking e switching: segura o clique o tempo todo
    sc.start(0, cam);
    if (holding) clicks.push([0, "down", -1]);
    for (let t = 0; t <= sc.durationMs; t += 1) {
      const live = sc.targets();
      // fica no alvo atual enquanto ele vive; se não, vai ao mais próximo da mira
      const tg = live.find((x) => x.rec.id === currentId) ?? [...live].sort((a, b) => angularSep(cam, a.pos) - angularSep(cam, b.pos))[0];
      if (tg && tg.rec.id !== currentId) {
        currentId = tg.rec.id;
        movingFrom = t + player.reactionMs * (0.85 + 0.3 * rnd()); // reação com variação
      }
      seen.push({ t, aim: tg ? angles(tg.pos) : null, id: currentId });
      const iPast = Math.max(0, seen.length - 1 - player.lagMs);
      const past = seen[iPast];
      let perceived = past.id === currentId ? past.aim : null;
      // previsão: velocidade percebida (no passado dele) × o atraso, na fração que ele compensa
      const older = seen[Math.max(0, iPast - VEL_WINDOW_MS)];
      let vel: [number, number] = [0, 0]; // velocidade percebida do alvo (graus/s)
      if (perceived && older.id === currentId && older.aim && iPast - Math.max(0, iPast - VEL_WINDOW_MS) > 0) {
        const span = (iPast - Math.max(0, iPast - VEL_WINDOW_MS)) / 1000;
        vel = [(perceived[0] - older.aim[0]) / span, (perceived[1] - older.aim[1]) / span];
        const lead = (player.lagMs / 1000) * player.predict;
        perceived = [perceived[0] + vel[0] * lead, perceived[1] + vel[1] * lead];
      }
      if (perceived && t >= movingFrom) {
        // corrige a posição (ganho) e ACOMPANHA a velocidade do alvo (feedforward, na
        // fração que ele domina): só corrigir posição deixa um erro fixo de v/ganho
        // + tremor da mão: ruído de velocidade (graus/s) que o ganho tem de ficar corrigindo
        const shake = player.noiseDeg * TREMOR_DEG_S;
        carryX += (((perceived[0] - cam.yaw) * player.gain + vel[0] * player.predict + gauss(rnd) * shake) * 0.001) / DPC;
        carryY += (-((perceived[1] - cam.pitch) * player.gain + vel[1] * player.predict + gauss(rnd) * shake) * 0.001) / DPC;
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
      if (t % 7 === 0) sc.update(t, cam, holding);
      // clica quando ACHA que está em cima (pela posição percebida), com ruído de mira
      if (!holding && tg && perceived && t >= nextClick && t >= movingFrom) {
        const r = (tg.rec.r / Math.hypot(tg.pos.x, tg.pos.y, tg.pos.z)) * (180 / Math.PI);
        const off = Math.hypot((perceived[0] - cam.yaw) * Math.cos((cam.pitch * Math.PI) / 180), perceived[1] - cam.pitch);
        if (off <= r * player.aimTolerance) {
          const jitterYaw = gauss(rnd) * player.noiseDeg;
          const jitterPitch = gauss(rnd) * player.noiseDeg;
          const aimed: Camera = { yaw: cam.yaw + jitterYaw, pitch: cam.pitch + jitterPitch };
          const hit = sc.fire(t, aimed);
          clicks.push([t, "down", hit], [t + 25, "up", -1]);
          nextClick = t + 110;
        }
      }
    }
    if (holding) clicks.push([sc.durationMs, "up", -1]);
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
        user_agent: `harness:${player.name}:${seed}`,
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
  } finally {
    Math.random = realRandom;
  }
}

/** valida um cenário GERADO: os jogadores simulados jogam a especificação */
function playSpec(file: string) {
  const spec = JSON.parse(readFileSync(file, "utf-8")) as ScenarioSpec;
  console.log(`${spec.name} (${spec.id}) · raio ${spec.radiusDeg}° · ${spec.motion.kind}`);
  for (const p of PLAYERS) {
    const s = play(spec.id, p, 7919, spec);
    const kills = s.targets.filter((t) => t.killed).length;
    const shots = s.clicks.filter((c) => c[1] === "down").length;
    const off = s.targets.map((t) => Math.abs((Math.atan2(t.x, t.z) * 180) / Math.PI));
    let eq: number | null = null;
    if (spec.adaptive) {
      let st = startStaircase(spec.adaptive);
      for (const [, , ok] of s.adaptive_trace) st = stepStaircase(spec.adaptive, st, ok === 1);
      eq = equilibrium(st.reversals);
    }
    const n = s.adaptive_trace.length;
    const ok = n ? s.adaptive_trace.filter((x) => x[2] === 1).length / n : 0;
    console.log(
      `  ${p.name.padEnd(10)} abates ${String(kills).padStart(3)} · acerto ${shots ? Math.round((kills / shots) * 100) : 0}% · sucesso ${Math.round(ok * 100)}% · equilíbrio ${eq === null ? "—" : eq.toFixed(2)} · |yaw| máx ${Math.max(...off).toFixed(1)}° (área ±${spec.box.yaw.toFixed(0)}°)`,
    );
  }
}

/** a régua provisória: os 4 jogadores × as 9 famílias × os 3 níveis, 2 sementes cada */
function rulerSessions(out: string) {
  mkdirSync(out, { recursive: true });
  let n = 0;
  for (const f of families()) {
    for (const tier of TIERS) {
      for (const p of PLAYERS) {
        for (const seed of [11, 23]) {
          const s = play(`${f.family}-${tier.id}`, p, seed * 7919);
          writeFileSync(join(out, `${f.family}-${tier.id}-${p.name}-${seed}.json`), JSON.stringify(s));
          n++;
        }
      }
    }
  }
  console.log(`${n} sessões da régua em ${out}`);
}

function main() {
  if (process.argv[2] === "--spec") return playSpec(process.argv[3]);
  if (process.argv[2] === "--ruler") return rulerSessions(process.argv[3]);
  const out = process.argv[2] ?? "harness-sessions";
  const id = process.argv[3] ?? "faisca-adaptativo";
  const seeds = Number(process.argv[4] ?? 6);
  mkdirSync(out, { recursive: true });
  // fixture da regressão Python: só os traços e o equilíbrio calculado AQUI (em TypeScript)
  const fixture: { spec: unknown; runs: { player: string; seed: number; trace: number[][]; ts_equilibrium: number | null }[] } = {
    spec: null,
    runs: [],
  };
  console.log("jogador     semente  testes  sucesso  inversões  equilíbrio(°/s)");
  for (const p of PLAYERS) {
    const eqs: number[] = [];
    for (let seed = 1; seed <= seeds; seed++) {
      const s = play(id, p, seed * 7919);
      writeFileSync(join(out, `${p.name}-${seed}.json`), JSON.stringify(s));
      // refaz a escada a partir do traço só para imprimir (a análise oficial é a Python)
      const ad = s.spec!.adaptive!;
      let st = startStaircase(ad);
      for (const [, , ok] of s.adaptive_trace) st = stepStaircase(ad, st, ok === 1);
      const eq = equilibrium(st.reversals);
      if (eq !== null) eqs.push(eq);
      fixture.spec = s.spec;
      fixture.runs.push({ player: p.name, seed, trace: s.adaptive_trace, ts_equilibrium: eq });
      const n = s.adaptive_trace.length;
      const okRate = n ? s.adaptive_trace.filter((x) => x[2] === 1).length / n : 0;
      console.log(
        `${p.name.padEnd(11)} ${String(seed).padStart(7)}  ${String(n).padStart(6)}  ${(okRate * 100).toFixed(0).padStart(6)}%  ${String(st.reversals.length).padStart(9)}  ${eq === null ? "—" : eq.toFixed(1)}`,
      );
    }
    const med = [...eqs].sort((a, b) => a - b)[Math.floor(eqs.length / 2)];
    console.log(`  ${p.name}: mediana do equilíbrio ${med?.toFixed(1) ?? "—"} °/s em ${eqs.length} sementes convergidas`);
  }
  writeFileSync(join(out, "fixture.json"), JSON.stringify(fixture));
}

main();
