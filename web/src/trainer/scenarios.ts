// Os dois cenários da demo. Cada um é determinístico dado o relógio e o
// gerador aleatório; o que a análise precisa sai no registro da sessão.

import type { ScenarioId, TargetRecord } from "./types";
import { Camera, Vec3, WALL_Z, angularSep, isOnTarget, radiusForAngle, wallPoint } from "./world";

export interface LiveTarget {
  rec: TargetRecord;
  pos: Vec3;
}

export interface Scenario {
  id: ScenarioId;
  title: string;
  durationMs: number;
  targets(): LiveTarget[];
  start(t: number, cam: Camera): void;
  /** avança o cenário até t; devolve amostras de trajetória (tracking) */
  update(t: number, cam: Camera): void;
  /** clique: devolve o id do alvo atingido ou -1 */
  fire(t: number, cam: Camera): number;
  hud(): { score: string; detail: string };
  finish(t: number): void;
  records(): TargetRecord[];
  path(): [number, number, number, number][];
}

const rand = (a: number, b: number) => a + Math.random() * (b - a);

// ------------------------------------------------------------------ flick

export function flickScenario(durationMs = 40000): Scenario {
  const all: TargetRecord[] = [];
  let live: LiveTarget | null = null;
  let nextId = 1;
  let shots = 0;
  let hits = 0;

  function spawn(t: number, cam: Camera) {
    // O alvo nasce numa DIREÇÃO sorteada a partir da mira, a 8–30°. Num
    // retângulo fixo, quem está na borda sabe que o próximo vem do outro lado
    // e sai antes de ver (na 1ª sessão real, 55 de 80 flicks foram aposta).
    // A parede é larga (±55° × ±20°) para a borda pesar pouco no sorteio.
    let yaw = 0;
    let pitch = 0;
    let ok = false;
    for (let i = 0; i < 60 && !ok; i++) {
      const dir = rand(0, Math.PI * 2);
      const dist = rand(8, 30);
      yaw = cam.yaw + dist * Math.cos(dir);
      pitch = cam.pitch + dist * Math.sin(dir) * 0.55; // FPS: mais horizontal que vertical
      ok = Math.abs(yaw) <= 55 && Math.abs(pitch) <= 20 && angularSep(cam, wallPoint(yaw, pitch)) >= 6;
    }
    if (!ok) {
      yaw = rand(-30, 30);
      pitch = rand(-10, 10);
    }
    const pos = wallPoint(yaw, pitch);
    const r = radiusForAngle(pos, rand(1.1, 2.0));
    const rec: TargetRecord = { id: nextId++, spawn_ms: t, end_ms: null, killed: false, x: pos.x, y: pos.y, z: pos.z, r };
    all.push(rec);
    live = { rec, pos };
  }

  return {
    id: "flick",
    title: "Flick",
    durationMs,
    targets: () => (live ? [live] : []),
    start(t, cam) {
      spawn(t, cam);
    },
    update() {},
    fire(t, cam) {
      shots++;
      if (live && isOnTarget(cam, live.pos, live.rec.r)) {
        hits++;
        const id = live.rec.id;
        live.rec.killed = true;
        live.rec.end_ms = t;
        spawn(t, cam);
        return id;
      }
      return -1;
    },
    hud: () => ({
      score: `${hits}`,
      detail: shots ? `${Math.round((hits / shots) * 100)}% de acerto` : "clique nos alvos",
    }),
    finish(t) {
      if (live && live.rec.end_ms === null) live.rec.end_ms = t;
    },
    records: () => all,
    path: () => [],
  };
}

// --------------------------------------------------------------- tracking

export function trackingScenario(durationMs = 40000): Scenario {
  const D2R = Math.PI / 180;
  const rec: TargetRecord = { id: 1, spawn_ms: 0, end_ms: null, killed: false, x: 0, y: 0, z: WALL_Z, r: 0 };
  const pos: Vec3 = { x: 0, y: 0, z: WALL_Z };
  const path: [number, number, number, number][] = [];
  let last = 0;
  let vel = 0; // unidades de parede por segundo
  let nextFlip = 0;
  let onMs = 0;
  let totalMs = 0;
  let t0 = 0;
  const limit = WALL_Z * Math.tan(30 * D2R);

  function newVelocity(t: number) {
    const speedDeg = rand(30, 60);
    const dir = vel === 0 ? (Math.random() < 0.5 ? -1 : 1) : -Math.sign(vel);
    vel = dir * WALL_Z * speedDeg * D2R;
    nextFlip = t + rand(350, 1300);
  }

  return {
    id: "tracking",
    title: "Tracking",
    durationMs,
    targets: () => [{ rec, pos }],
    start(t) {
      t0 = t;
      last = t;
      rec.spawn_ms = t;
      rec.r = radiusForAngle(pos, 2.2);
      newVelocity(t);
      path.push([t, rec.id, pos.x, pos.y]);
    },
    update(t, cam) {
      const dt = (t - last) / 1000;
      if (dt <= 0) return;
      // tempo na mira, medido antes de mover o alvo neste quadro
      totalMs += t - last;
      if (isOnTarget(cam, pos, rec.r)) onMs += t - last;
      last = t;
      pos.x += vel * dt;
      if (pos.x > limit || pos.x < -limit) {
        pos.x = Math.max(-limit, Math.min(limit, pos.x));
        newVelocity(t);
        vel = -Math.sign(pos.x) * Math.abs(vel);
      } else if (t >= nextFlip) {
        newVelocity(t);
      }
      pos.y = 1.6 * Math.sin(((t - t0) / 1000) * 1.3);
      path.push([t, rec.id, pos.x, pos.y]);
    },
    fire: (_t, cam) => (isOnTarget(cam, pos, rec.r) ? rec.id : -1),
    hud: () => ({
      score: totalMs ? `${Math.round((onMs / totalMs) * 100)}%` : "0%",
      detail: "do tempo na mira",
    }),
    finish(t) {
      rec.end_ms = t;
    },
    records: () => [rec],
    path: () => path,
  };
}

export function makeScenario(id: ScenarioId): Scenario {
  return id === "flick" ? flickScenario() : trackingScenario();
}
