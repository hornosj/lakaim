import { t } from "../i18n";
// The scenarios. The two diagnostic ones (Flick and Tracking) are Lakaim's
// originals; the rest come from the catalog (catalog.ts) through a parametric
// engine. Everything the analysis needs goes into the session record.

import type { Appearance } from "./appearance";
import { buildSpec, type Interaction, type ScenarioSpec, type Tier } from "./catalog";
import { getSce, sceScenario } from "./sce";
import { startStaircase, stepStaircase, type StaircaseState } from "./staircase";
import type { ScenarioId, TargetRecord, KovaaksScore } from "./types";
import { Camera, Vec3, WALL_Z, angularSep, isOnTarget, radiusForAngle, wallPoint } from "./world";

export interface LiveTarget {
  rec: TargetRecord;
  pos: Vec3;
  /** 0..1 of remaining health (hold-kill); undefined for the others */
  hp?: number;
}

/** what happened in a frame: kills and whether the crosshair is on a target */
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
  /** advances the scenario to t; `holding` = fire button held */
  update(t: number, cam: Camera, holding: boolean): FrameEvents;
  /** click: returns the id of the target hit or -1 */
  fire(t: number, cam: Camera): number;
  hud(): { score: string; detail: string };
  finish(t: number): void;
  records(): TargetRecord[];
  path(): [number, number, number, number][];
  /** adaptive mode: [t_ms, parameter value in the trial, 1 = success | 0 = failure] */
  trace(): [number, number, number][];
  /** draws the whole scene (room + targets) itself: a KovaaK's map in 3D (sce.ts) */
  draw?(ctx: CanvasRenderingContext2D, a: Appearance, cam: Camera, w: number, h: number, fov: number, dpr: number, live: boolean): void;
  /** ended before the time limit (every bot used up its lives) */
  over?(t: number): boolean;
  /** a KovaaK's map: the run scored with KovaaK's rules (sce.ts) */
  kovaaks?(): KovaaksScore;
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
    // The target spawns in a random DIRECTION from the crosshair, 8–30° away.
    // With a fixed rectangle, a player at the edge knows the next one comes from
    // the other side and moves before seeing it (in the 1st real session, 55 of
    // 80 flicks were guesses). The wall is wide (±55° × ±20°) so the edge barely
    // affects the draw.
    let yaw = 0;
    let pitch = 0;
    let ok = false;
    for (let i = 0; i < 60 && !ok; i++) {
      const dir = rand(0, Math.PI * 2);
      const dist = rand(8, 30);
      yaw = cam.yaw + dist * Math.cos(dir);
      pitch = cam.pitch + dist * Math.sin(dir) * 0.55; // FPS: more horizontal than vertical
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
      detail: shots ? t(`${Math.round((hits / shots) * 100)}% accuracy`, `${Math.round((hits / shots) * 100)}% de acerto`) : t("click the targets", "clique nos alvos"),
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
  let vel = 0; // wall units per second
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
      // time on target, measured before moving the target this frame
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
      detail: t("time on target", "tempo na mira"),
    }),
    finish(t) {
      rec.end_ms = t;
    },
    records: () => [rec],
    path: () => path,
    trace: () => [],
  };
}

// --------------------------------------------------- parametric engine

const PATH_EVERY_MS = 8; // path recorded at ~125 Hz per target

interface Mover {
  live: LiveTarget;
  yaw: number;
  pitch: number;
  vy: number; // degrees/s
  vp: number;
  heading: number; // rad (smooth, erratic, linear)
  omega: number; // rad/s (smooth)
  nextChange: number; // ms (strafe, erratic)
  hpMs: number;
  phase: number;
  lastPath: number;
  speed: number; // this target's degrees/s (in adaptive mode, the staircase value at spawn)
  radiusDeg: number; // this target's angular radius (in radius-adaptive mode, the staircase value)
  missed: boolean; // adaptive: a shot missed during this target's life
}

// `idBase`: target ids start above it (the phases of a composed scenario share one id space)
export function specScenario(spec: ScenarioSpec, idBase = 0): Scenario {
  const all: TargetRecord[] = [];
  const path: [number, number, number, number][] = [];
  let movers: Mover[] = [];
  let nextId = idBase + 1;
  let last = 0;
  let shots = 0;
  let hits = 0;
  let kills = 0;
  let holdMs = 0; // time holding the button
  let onHoldMs = 0; // time holding WITH the crosshair on a target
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

  // the staircase value this target tested (the adapted parameter)
  function tested(mv: Mover): number {
    return ad?.param === "radius" ? mv.radiusDeg : mv.speed;
  }

  // adaptive: closes this target's trial and steps the staircase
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
    const near = spec.spawnNear;
    if (near) {
      // micro flicks: a ring around the crosshair, kept inside the area
      let ok = false;
      for (let i = 0; i < 40 && !ok; i++) {
        const a = rand(0, Math.PI * 2);
        const d = rand(near.minDeg, near.maxDeg);
        yaw = cam.yaw + d * Math.cos(a);
        pitch = cam.pitch + d * Math.sin(a);
        ok = Math.abs(yaw) <= box.yaw && Math.abs(pitch) <= box.pitch &&
          movers.every((o) => Math.hypot(o.yaw - yaw, o.pitch - pitch) >= Math.max(spec.minSpawnSepDeg, 2 * baseRadius()));
      }
      if (!ok) {
        yaw = Math.max(-box.yaw, Math.min(box.yaw, yaw));
        pitch = Math.max(-box.pitch, Math.min(box.pitch, pitch));
      }
    } else if (offs && offs.length) {
      // generated scenario: spawns at one of the match duels' angles, relative to the CROSSHAIR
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
      // a single tracking target spawns near the center; the rest anywhere in the area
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

  // picks the next velocity according to the motion kind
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
        // new direction, pulled away from the nearest edge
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
    // edges: bounce (and in smooth, turn the direction inward)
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

  // adaptive: a target past the trial time disappears and counts as a failure;
  // lifetimeMs (a timed target): the same, with or without the staircase
  function expire(t: number, cam: Camera) {
    if (!ad && !spec.lifetimeMs) return;
    const limit = Math.min(ad ? ad.trialTimeoutMs : Infinity, spec.lifetimeMs ?? Infinity);
    for (const mv of [...movers]) {
      if (t - mv.live.rec.spawn_ms <= limit) continue;
      mv.live.rec.end_ms = t;
      record(mv, t, true);
      movers = movers.filter((o) => o !== mv);
      judge(mv, t, false);
      spawn(t, cam);
    }
  }

  function under(cam: Camera): Mover | null {
    // the target under the crosshair (the closest to center, if there is more than one)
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
        for (const mv of movers) mv.missed = true; // a missed shot fails the trial in progress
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
        const what = isRadius ? t("target size", "tamanho do alvo") : t("target speed", "velocidade do alvo");
        return {
          score: isRadius ? `${stair.value.toFixed(2)}°` : `${Math.round(stair.value)}°/s`,
          detail: n ? t(`${what} · ${Math.round((ok / n) * 100)}% success over ${n}`, `${what} · ${Math.round((ok / n) * 100)}% de acerto em ${n}`) : what,
        };
      }
      if (spec.interaction === "click") {
        if (spec.accuracyWeighted) {
          const acc = shots ? hits / shots : 1;
          return { score: `${Math.round(kills * acc)}`, detail: shots ? t(`${kills} kills × ${Math.round(acc * 100)}% accuracy`, `${kills} abates × ${Math.round(acc * 100)}% de acerto`) : t("misses cost: click on arrival", "errar custa: clique na chegada") };
        }
        return { score: `${kills}`, detail: shots ? t(`${Math.round((hits / shots) * 100)}% accuracy`, `${Math.round((hits / shots) * 100)}% de acerto`) : t("click the targets", "clique nos alvos") };
      }
      if (spec.interaction === "track") {
        return { score: totalMs ? `${Math.round((onHoldMs / totalMs) * 100)}%` : "0%", detail: t("held on target", "segurando na mira") };
      }
      return {
        score: `${kills}`,
        detail: holdMs ? t(`${Math.round((onHoldMs / holdMs) * 100)}% of firing on target`, `${Math.round((onHoldMs / holdMs) * 100)}% dos disparos no alvo`) : t("hold the click on the targets", "segure o clique nos alvos"),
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

// A composed scenario (ADR 0016): one child scenario per phase, back to back. Each
// phase keeps its own interaction, targets, motion, mechanics and staircase; target
// ids never collide (phase k numbers from k × 100000), and the session records the
// whole spec, so the analysis splits the session by the phase durations.
export function phasedScenario(spec: ScenarioSpec): Scenario {
  const phases = spec.phases ?? [];
  const children = phases.map((p, k) => {
    const sub = { ...spec, ...p, phases: undefined, adaptive: p.adaptive ?? null, id: `${spec.id}#${k + 1}` };
    // a scene phase runs on the 3D engine of the .sce maps (humanoids, walls); target ids
    // are renumbered into this phase's range below, like the other phases'
    return p.scene ? offsetIds(sceScenario({ ...sub, origin: undefined }, p.scene), k * 100000) : specScenario(sub, k * 100000);
  });
  const ends: number[] = [];
  phases.reduce((acc, p) => (ends.push(acc + p.durationMs), acc + p.durationMs), 0);
  let k = 0;
  const durationMs = ends.length ? ends[ends.length - 1] : spec.durationMs;
  return {
    id: spec.id,
    title: spec.name,
    durationMs,
    get interaction() {
      return children[k].interaction;
    },
    spec,
    targets: () => children[k].targets(),
    start(t, cam) {
      k = 0;
      children[0].start(t, cam);
    },
    update(t, cam, holding) {
      while (k < children.length - 1 && t >= ends[k]) {
        children[k].finish(ends[k]);
        k++;
        children[k].start(t, cam);
      }
      return children[k].update(t, cam, holding);
    },
    fire: (t, cam) => children[k].fire(t, cam),
    hud() {
      const h = children[k].hud();
      return { score: h.score, detail: `${k + 1}/${phases.length} ${phases[k].name} · ${h.detail}` };
    },
    finish(t) {
      children[k].finish(t);
    },
    records: () => children.flatMap((c) => c.records()),
    path: () => children.flatMap((c) => c.path()),
    trace: () => children.flatMap((c) => c.trace()),
    // a scene phase draws its own world; the others leave the room to the engine
    get draw() {
      return children[k].draw;
    },
  };
}

/** A scene's target ids moved into its phase's range (phase k numbers from k × 100000). */
function offsetIds(sc: Scenario, base: number): Scenario {
  if (!base) return sc;
  const seen = new WeakSet<object>();
  const shift = () => {
    for (const r of sc.records()) {
      if (seen.has(r)) continue;
      seen.add(r);
      r.id += base;
    }
  };
  return {
    ...sc,
    get interaction() {
      return sc.interaction;
    },
    start(t, cam) {
      sc.start(t, cam);
      shift();
    },
    update(t, cam, holding) {
      const ev = sc.update(t, cam, holding);
      shift();
      return { ...ev, kills: ev.kills.map((id) => (id < base ? id + base : id)) };
    },
    fire(t, cam) {
      const id = sc.fire(t, cam);
      shift();
      return id >= 0 && id < base ? id + base : id;
    },
    path: () => sc.path().map(([t, id, x, y]) => [t, id < base ? id + base : id, x, y] as [number, number, number, number]),
  };
}

export function makeScenario(id: ScenarioId, spec?: ScenarioSpec | null): Scenario {
  if (spec?.phases?.length) return phasedScenario(spec);
  if (spec?.origin?.sce) {
    // a KovaaK's map with its .sce loaded: the real map; otherwise the approximation in the spec
    const data = getSce(spec.origin.sce);
    if (data) return sceScenario(spec, data);
  }
  if (spec) return specScenario(spec); // generated scenario: the specification comes from the server
  if (id === "flick") return flickScenario();
  if (id === "tracking") return trackingScenario();
  const cut = id.lastIndexOf("-");
  return specScenario(buildSpec(id.slice(0, cut), id.slice(cut + 1) as Tier | "adaptativo"));
}
