// Os cenários. Os dois de diagnóstico (Flick e Tracking) são os originais do
// Lakaim; o resto sai do catálogo (catalog.ts) por um motor paramétrico. Tudo
// que a análise precisa sai no registro da sessão.

import { buildSpec, type Interaction, type ScenarioSpec, type Tier } from "./catalog";
import { startStaircase, stepStaircase, type StaircaseState } from "./staircase";
import type { ScenarioId, TargetRecord } from "./types";
import { Camera, Vec3, WALL_Z, angularSep, isOnTarget, radiusForAngle, wallPoint } from "./world";

export interface LiveTarget {
  rec: TargetRecord;
  pos: Vec3;
  /** 0..1 da vida que sobra (hold-kill); undefined nos outros */
  hp?: number;
}

/** o que aconteceu num quadro: abates e se a mira está num alvo */
export interface FrameEvents {
  kills: number[];
  onTarget: boolean;
}

export interface Scenario {
  id: ScenarioId;
  title: string;
  durationMs: number;
  interaction: Interaction;
  spec: ScenarioSpec | null;
  targets(): LiveTarget[];
  start(t: number, cam: Camera): void;
  /** avança o cenário até t; `holding` = botão esquerdo pressionado */
  update(t: number, cam: Camera, holding: boolean): FrameEvents;
  /** clique: devolve o id do alvo atingido ou -1 */
  fire(t: number, cam: Camera): number;
  hud(): { score: string; detail: string };
  finish(t: number): void;
  records(): TargetRecord[];
  path(): [number, number, number, number][];
  /** modo adaptativo: [t_ms, valor do parâmetro no teste, 1 = sucesso | 0 = fracasso] */
  trace(): [number, number, number][];
}

const NO_EVENTS: FrameEvents = { kills: [], onTarget: false };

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
    interaction: "click",
    spec: null,
    targets: () => (live ? [live] : []),
    start(t, cam) {
      spawn(t, cam);
    },
    update: (_t, cam) => ({ kills: [], onTarget: live ? isOnTarget(cam, live.pos, live.rec.r) : false }),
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
    trace: () => [],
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
    interaction: "track",
    spec: null,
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
      if (dt <= 0) return NO_EVENTS;
      // tempo na mira, medido antes de mover o alvo neste quadro
      totalMs += t - last;
      const on = isOnTarget(cam, pos, rec.r);
      if (on) onMs += t - last;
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
      return { kills: [], onTarget: on };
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
    trace: () => [],
  };
}

// --------------------------------------------------- motor paramétrico

const PATH_EVERY_MS = 8; // trajetória gravada a ~125 Hz por alvo

interface Mover {
  live: LiveTarget;
  yaw: number;
  pitch: number;
  vy: number; // graus/s
  vp: number;
  heading: number; // rad (smooth, erratic, linear)
  omega: number; // rad/s (smooth)
  nextChange: number; // ms (strafe, erratic)
  hpMs: number;
  phase: number;
  lastPath: number;
  speed: number; // graus/s deste alvo (no adaptativo, o valor da escada no nascimento)
  radiusDeg: number; // raio angular deste alvo (no adaptativo de raio, o valor da escada)
  missed: boolean; // adaptativo: houve tiro errado durante a vida deste alvo
}

export function specScenario(spec: ScenarioSpec): Scenario {
  const all: TargetRecord[] = [];
  const path: [number, number, number, number][] = [];
  let movers: Mover[] = [];
  let nextId = 1;
  let last = 0;
  let shots = 0;
  let hits = 0;
  let kills = 0;
  let holdMs = 0; // tempo segurando o botão
  let onHoldMs = 0; // tempo segurando COM a mira num alvo
  let totalMs = 0;
  const m = spec.motion;
  const box = spec.box;
  const ad = spec.adaptive;
  let stair: StaircaseState | null = ad ? startStaircase(ad) : null;
  const trace: [number, number, number][] = [];

  function baseSpeed(): number {
    if (stair && ad?.param === "speed") return stair.value;
    return "speed" in m ? m.speed : 0;
  }

  function baseRadius(): number {
    if (stair && ad?.param === "radius") return stair.value;
    return spec.radiusDeg;
  }

  // o valor da escada que este alvo testou (o parâmetro adaptado)
  function tested(mv: Mover): number {
    return ad?.param === "radius" ? mv.radiusDeg : mv.speed;
  }

  // adaptativo: fecha o teste deste alvo e move a escada
  function judge(mv: Mover, t: number, killed: boolean) {
    if (!ad || !stair) return;
    const ok = killed && !mv.missed && t - mv.live.rec.spawn_ms <= ad.trialTimeoutMs;
    trace.push([Math.round(t * 1000) / 1000, Math.round(tested(mv) * 1000) / 1000, ok ? 1 : 0]);
    stair = stepStaircase(ad, stair, ok);
  }

  function farEnough(yaw: number, pitch: number, cam: Camera): boolean {
    if (spec.minSpawnSepDeg <= 0) return true;
    if (angularSep(cam, wallPoint(yaw, pitch)) < spec.minSpawnSepDeg) return false;
    return movers.every((o) => Math.hypot(o.yaw - yaw, o.pitch - pitch) >= spec.minSpawnSepDeg);
  }

  function spawn(t: number, cam: Camera) {
    let yaw = 0;
    let pitch = 0;
    const offs = spec.spawn?.kind === "offsets" ? spec.spawn.offsets : null;
    if (offs && offs.length) {
      // cenário gerado: nasce num dos ângulos dos duelos da partida, a partir da MIRA
      const j = spec.spawn!.jitterDeg;
      let ok = false;
      for (let i = 0; i < 40 && !ok; i++) {
        const o = offs[Math.floor(Math.random() * offs.length)];
        yaw = cam.yaw + o[0] + rand(-j, j);
        pitch = cam.pitch + o[1] + rand(-j, j) * 0.5;
        ok = Math.abs(yaw) <= box.yaw && Math.abs(pitch) <= box.pitch && farEnough(yaw, pitch, cam);
      }
      if (!ok) {
        yaw = rand(-box.yaw, box.yaw) * 0.5;
        pitch = rand(-box.pitch, box.pitch) * 0.5;
      }
    } else {
      // alvo único de tracking nasce perto do centro; o resto, em qualquer ponto da área
      const spread = spec.interaction === "track" ? 0.35 : 1;
      for (let i = 0; i < 80; i++) {
        yaw = rand(-box.yaw, box.yaw) * spread;
        pitch = rand(-box.pitch, box.pitch) * spread;
        if (farEnough(yaw, pitch, cam)) break;
      }
    }
    const pos = wallPoint(yaw, pitch);
    const radiusDeg = baseRadius();
    const rec: TargetRecord = {
      id: nextId++,
      spawn_ms: t,
      end_ms: null,
      killed: false,
      x: pos.x,
      y: pos.y,
      z: pos.z,
      r: radiusForAngle(pos, radiusDeg),
    };
    all.push(rec);
    const heading = rand(0, Math.PI * 2);
    const mv: Mover = {
      live: { rec, pos, hp: spec.interaction === "hold-kill" ? 1 : undefined },
      yaw,
      pitch,
      vy: 0,
      vp: 0,
      heading,
      omega: 0,
      nextChange: t,
      hpMs: spec.hpMs,
      phase: rand(0, Math.PI * 2),
      lastPath: -Infinity,
      speed: baseSpeed(),
      radiusDeg,
      missed: false,
    };
    retarget(mv, t);
    movers.push(mv);
    record(mv, t, true);
  }

  // escolhe a próxima velocidade conforme o tipo de movimento
  function retarget(mv: Mover, t: number) {
    switch (m.kind) {
      case "static":
        mv.vy = mv.vp = 0;
        mv.nextChange = Infinity;
        break;
      case "strafe": {
        const dir = mv.vy === 0 ? (Math.random() < 0.5 ? -1 : 1) : -Math.sign(mv.vy);
        mv.vy = dir * mv.speed;
        mv.vp = 0;
        mv.nextChange = t + rand(m.minMs, m.maxMs);
        break;
      }
      case "linear":
        mv.vy = mv.speed * Math.cos(mv.heading);
        mv.vp = mv.speed * Math.sin(mv.heading) * 0.6;
        mv.nextChange = Infinity;
        break;
      case "smooth":
        mv.omega = rand(-1, 1) * ((m.turn * Math.PI) / 180);
        mv.nextChange = t + rand(250, 700);
        break;
      case "erratic": {
        // direção nova, puxada para longe da borda mais próxima
        const toCenter = Math.atan2(-mv.pitch / box.pitch, -mv.yaw / box.yaw);
        const edge = Math.max(Math.abs(mv.yaw) / box.yaw, Math.abs(mv.pitch) / box.pitch);
        mv.heading = edge > 0.7 ? toCenter + rand(-0.9, 0.9) : rand(0, Math.PI * 2);
        mv.vy = mv.speed * Math.cos(mv.heading);
        mv.vp = mv.speed * Math.sin(mv.heading) * 0.6;
        mv.nextChange = t + rand(m.minMs, m.maxMs);
        break;
      }
    }
  }

  function step(mv: Mover, t: number, dt: number) {
    if (m.kind === "static") return;
    if (t >= mv.nextChange) retarget(mv, t);
    if (m.kind === "smooth") {
      mv.heading += mv.omega * dt;
      mv.vy = mv.speed * Math.cos(mv.heading);
      mv.vp = mv.speed * Math.sin(mv.heading) * 0.6;
    }
    mv.yaw += mv.vy * dt;
    mv.pitch += mv.vp * dt;
    if (m.kind === "strafe") mv.pitch += Math.cos(t / 1000 * 1.7 + mv.phase) * m.bob * 1.7 * dt;
    // bordas: rebate (e no smooth vira a direção para dentro)
    if (Math.abs(mv.yaw) > box.yaw) {
      mv.yaw = Math.sign(mv.yaw) * box.yaw;
      mv.vy = -mv.vy;
      mv.heading = Math.PI - mv.heading;
      if (m.kind === "strafe") mv.nextChange = t + rand(m.minMs, m.maxMs);
    }
    if (Math.abs(mv.pitch) > box.pitch) {
      mv.pitch = Math.sign(mv.pitch) * box.pitch;
      mv.vp = -mv.vp;
      mv.heading = -mv.heading;
    }
    const p = wallPoint(mv.yaw, mv.pitch);
    mv.live.pos.x = p.x;
    mv.live.pos.y = p.y;
    mv.live.pos.z = p.z;
    mv.live.rec.r = radiusForAngle(p, mv.radiusDeg);
    record(mv, t, false);
  }

  function record(mv: Mover, t: number, force: boolean) {
    if (m.kind === "static") return;
    if (!force && t - mv.lastPath < PATH_EVERY_MS) return;
    mv.lastPath = t;
    path.push([Math.round(t * 1000) / 1000, mv.live.rec.id, mv.live.pos.x, mv.live.pos.y]);
  }

  function kill(mv: Mover, t: number, cam: Camera) {
    mv.live.rec.killed = true;
    mv.live.rec.end_ms = t;
    record(mv, t, true);
    movers = movers.filter((o) => o !== mv);
    kills++;
    judge(mv, t, true);
    spawn(t, cam);
  }

  // adaptativo: alvo que passou do tempo do teste some e conta como fracasso
  function expire(t: number, cam: Camera) {
    if (!ad) return;
    for (const mv of [...movers]) {
      if (t - mv.live.rec.spawn_ms <= ad.trialTimeoutMs) continue;
      mv.live.rec.end_ms = t;
      record(mv, t, true);
      movers = movers.filter((o) => o !== mv);
      judge(mv, t, false);
      spawn(t, cam);
    }
  }

  function under(cam: Camera): Mover | null {
    // o alvo sob a mira (o mais próximo do centro, se houver mais de um)
    let best: Mover | null = null;
    let bestSep = Infinity;
    for (const mv of movers) {
      const sep = angularSep(cam, mv.live.pos);
      if (sep <= mv.radiusDeg && sep < bestSep) {
        best = mv;
        bestSep = sep;
      }
    }
    return best;
  }

  return {
    id: spec.id,
    title: spec.name,
    durationMs: spec.durationMs,
    interaction: spec.interaction,
    spec,
    targets: () => movers.map((mv) => mv.live),
    start(t, cam) {
      last = t;
      for (let i = 0; i < spec.targets; i++) spawn(t, cam);
    },
    update(t, cam, holding) {
      const dtMs = t - last;
      if (dtMs <= 0) return NO_EVENTS;
      last = t;
      const target = under(cam);
      const done: number[] = [];
      totalMs += dtMs;
      if (holding) holdMs += dtMs;
      if (target && holding) onHoldMs += dtMs;
      if (spec.interaction === "hold-kill" && target && holding) {
        target.hpMs -= dtMs;
        target.live.hp = Math.max(0, target.hpMs / spec.hpMs);
        if (target.hpMs <= 0) {
          done.push(target.live.rec.id);
          kill(target, t, cam);
        }
      }
      for (const mv of movers) step(mv, t, dtMs / 1000);
      expire(t, cam);
      return { kills: done, onTarget: target !== null };
    },
    fire(t, cam) {
      if (spec.interaction !== "click") return -1;
      shots++;
      const target = under(cam);
      if (!target) {
        for (const mv of movers) mv.missed = true; // tiro errado reprova o teste em curso
        return -1;
      }
      hits++;
      const id = target.live.rec.id;
      kill(target, t, cam);
      return id;
    },
    hud() {
      if (ad && stair) {
        const n = trace.length;
        const ok = trace.filter((x) => x[2] === 1).length;
        const isRadius = ad.param === "radius";
        const what = isRadius ? "tamanho do alvo" : "velocidade do alvo";
        return {
          score: isRadius ? `${stair.value.toFixed(2)}°` : `${Math.round(stair.value)}°/s`,
          detail: n ? `${what} · ${Math.round((ok / n) * 100)}% de sucesso em ${n}` : what,
        };
      }
      if (spec.interaction === "click") {
        return { score: `${kills}`, detail: shots ? `${Math.round((hits / shots) * 100)}% de acerto` : "clique nos alvos" };
      }
      if (spec.interaction === "track") {
        return { score: totalMs ? `${Math.round((onHoldMs / totalMs) * 100)}%` : "0%", detail: "segurando na mira" };
      }
      return {
        score: `${kills}`,
        detail: holdMs ? `${Math.round((onHoldMs / holdMs) * 100)}% do disparo no alvo` : "segure o clique nos alvos",
      };
    },
    finish(t) {
      for (const mv of movers) {
        if (mv.live.rec.end_ms === null) mv.live.rec.end_ms = t;
        record(mv, t, true);
      }
    },
    records: () => all,
    path: () => path,
    trace: () => trace,
  };
}

export function makeScenario(id: ScenarioId, spec?: ScenarioSpec | null): Scenario {
  if (spec) return specScenario(spec); // cenário gerado: a especificação vem do servidor
  if (id === "flick") return flickScenario();
  if (id === "tracking") return trackingScenario();
  const cut = id.lastIndexOf("-");
  return specScenario(buildSpec(id.slice(0, cut), id.slice(cut + 1) as Tier | "adaptativo"));
}
