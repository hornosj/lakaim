// A KovaaK's map run from its own definition (.sce), not from a classification.
//
// backend/kvk_maps/sce.py compacts each Workshop .sce into JSON: the Reflex map
// (convex brushes and spawn points), the bot profiles (hitbox, health, speed,
// acceleration, gravity, jump, dodge patterns, self-destruct timer), the bot
// slots (with rotations and lives), the player's weapon and the scoring rules.
// This module simulates that in 3D: the player stands at their spawn (the
// player does not move: Lakaim has no WASD), the bots spawn on their spawn
// points and move as their dodge profiles say, shots are rays against the real
// hitboxes, occluded by the map's brushes.
//
// World frame: everything is moved once, at load, to the player's eye frame:
// eye at the origin, the spawn's facing direction on +z, y up (Lakaim's Camera).
// Units are KovaaK's (Unreal units, cm); the map coordinates already carry MapScale.

import { type Appearance, lighten, withAlpha } from "./appearance";
import type { Interaction, ScenarioSpec } from "./catalog";
import type { FrameEvents, LiveTarget, Scenario } from "./scenarios";
import { startStaircase, stepStaircase, type StaircaseState } from "./staircase";
import type { TargetRecord } from "./types";
import { type Camera, type Vec3, forward, project, projectPoly, projectSeg, radiusForAngle, wallPoint } from "./world";

// ------------------------------------------------------------------ data

// physics step for the bots (ms) and the longest stall a frame may simulate
const SUB_STEP_MS = 8;
const MAX_STALL_MS = 100;

export interface SceWeapon {
  name: string;
  type: string; // Hitscan | Projectile
  auto: boolean;
  category: string;
  shots: number;
  damage: number;
  between: number; // s
  delay: number;
  pierces: boolean;
  headshot: boolean;
  headMult: number;
  speed: number;
  gravity: number;
  projRadius: number;
  explosive: boolean;
  selfDamage: number;
  range: number;
  // Lakaim scenes (backend/lakaim/scenes.py): damage multipliers on a Humanoid's legs and body
  // (bodyMult 0 = only headshots count: a body hit is a miss)
  legMult?: number;
  bodyMult?: number;
}

export interface SceChar {
  name: string;
  health: number;
  regen: number;
  regenDelay?: number;
  shape: string; // Cylindrical | Spheroid | Cuboid | Humanoid (Lakaim scenes: head, torso, legs)
  crouchHeight?: number; // Lakaim scenes: the body height while crouching
  radius: number;
  height: number;
  head: boolean;
  headRadius: number;
  headOffset: number;
  speed: number;
  accel: number;
  airAccel: number;
  airControl: number;
  friction: number;
  braking: number;
  gravity: number;
  jump: number;
  strafeMult: number;
  backMult: number;
  respawn: [number, number];
  spawnOffset: number;
  camera: [number, number, number];
  invincible: boolean;
  spawnOffMin?: [number, number, number]; // Unreal axes, local to the spawn: X forward, Y right, Z up
  spawnOffMax?: [number, number, number];
  blockRadius?: number; // no other bot within this radius (inverted: one must be)
  blockFov?: number; // spawn points inside this cone of the player's view are blocked (inverted: required)
  blockDist?: number;
  blockInvert?: boolean;
  bodyColor: [number, number, number];
  headColor: [number, number, number];
  flyUD?: boolean; // IsFlyer + IsFlyUpOnJumpAndCrouch: "jump" flies up, "crouch" down
  flyUp?: number;
  flyDown?: number;
  life?: number | null; // self destruct after this many seconds
  moves?: SceMove[];
}

/** A movement ability (dash, jump, blink, launch) as the bot AI uses it. */
export interface SceMove {
  name: string;
  charges: number;
  onSpawn: number;
  recharge: number; // s per charge
  duration: number; // s (0 = an impulse)
  noGravity: boolean;
  main: number; // velocity: + toward the player, - away (or along the strafe with `keys`)
  vertical: boolean;
  keys: boolean;
  up: number;
  endFactor: number;
  reuse: number; // s between uses
  minDist: number;
  maxDist: number;
  ground: boolean;
  air: boolean;
  react: boolean; // used when hit
  reactIgnore: number;
  hp: number; // health change per use (negative: it hurts itself)
}

interface MoveState {
  charges: number;
  rechargeAt: number;
  nextUse: number;
  pending: number; // ms: a reaction to a hit
}

export interface SceDodge {
  name: string;
  weight: number;
  minDist: number;
  maxDist: number;
  lr: boolean;
  lrTime: [number, number];
  fb: boolean;
  fbTime: [number, number];
  jumpFreq: number;
  pause: [number, number];
  leftMult: number;
  rightMult: number;
  react: boolean;
  reactIgnore: number;
  reactDelay: [number, number];
  reactCooldown: number;
  reactThreshold: number;
  mimic: boolean;
  // Lakaim scenes: the first strafe goes this way (+1 = the player's right), e.g. out of cover;
  // and the chance of toggling a crouch at each strafe change
  firstDir?: number;
  crouchFreq?: number;
  // flyers: alternate up and down (AlterateJumpCrouchInput), each for udTime s, pausing udPause s
  ud?: boolean;
  udTime?: [number, number];
  udPause?: [number, number];
}

export interface SceProfile {
  name: string;
  char: SceChar;
  dodges: SceDodge[];
  dodgeChange: [number, number];
  // false: no aim profile (AimingProfileNames all "_"): the bot never turns to the player
  aims?: boolean;
}

export interface SceSlot {
  profiles: string[];
  random: boolean;
  lives: number; // 0 = unlimited
  team: number;
}

export interface SceMap {
  format: number;
  id: string;
  name: string;
  description: string;
  authors: string;
  timelimit: number; // s
  timescale: number;
  score: {
    perKill: number;
    perDamage: number;
    perTime: number;
    multAccuracy: boolean;
    multDamageEff: boolean;
    multKillEff: boolean;
    toWin: number;
    // since 2026-12-02 (older packed maps lack them: read as 0)
    perHit?: number;
    lossPerMiss?: number;
    lossPerReload?: number;
    lossPerDamageTaken?: number;
    perDistance?: number; // the player's own movement: Lakaim has none
    maxDistance?: number;
    mbs?: boolean;
    maxMbs?: number;
  };
  timeRefill?: number; // s added to the timer per kill
  invincibleBots: boolean;
  player: { char: SceChar | null; weapon: SceWeapon };
  profiles: Record<string, SceProfile>;
  slots: SceSlot[];
  map: {
    scale: number;
    // v: vertices; f: faces as [i0, i1, ..., color] (color -1 = theme, -2 = never drawn); s: stops shots
    // nc: no collision (bots pass through); tri: faces are triangles of a curved piece
    brushes: { v: number[][]; f: number[][]; s: number; nc?: number; tri?: number }[];
    playerSpawns: number[][]; // [x, y, z, yaw°]
    // [x, y, z, yaw°, {box?: [min, max] (a spawn volume), only?: profile names}]
    botSpawns: (number | { box?: number[][]; only?: string[] })[][];
  };
  notes: string[];
  // a Lakaim scene's adaptive scale (backend/lakaim/scenes.py): speed = clamp(a - b·(scale - c), d, a),
  // lifetime × (e + f·scale)
  adapt?: { speed: [number, number, number, number]; life: [number, number] };
  // a Lakaim scene (backend/lakaim/scenes.py), not a Workshop map: floors drawn first,
  // and the enemies' outline color (Valorant's highlight), if any
  lakaim?: boolean;
  outline?: string | null;
}

/** The summary that rides on each map of the library (kovaaks_maps.json + kovaaks_sce/index.json). */
export interface SceSummary {
  workshop_id: string;
  targets: number;
  radius_deg: number;
  distance: number;
  interaction: Interaction;
  moving: boolean;
  speed_deg: number;
  timelimit: number;
  weapon: string;
  projectile: boolean;
  player_moves: boolean;
  notes: string[];
}

const loaded = new Map<string, SceMap>();

export function registerSce(m: SceMap) {
  loaded.set(String(m.id), m);
}

export function getSce(id: string): SceMap | undefined {
  return loaded.get(String(id));
}

// ------------------------------------------------------------------ geometry

const D2R = Math.PI / 180;
const R2D = 180 / Math.PI;
const rand = (a: number, b: number) => a + Math.random() * (b - a);
const sub = (a: Vec3, b: Vec3): Vec3 => ({ x: a.x - b.x, y: a.y - b.y, z: a.z - b.z });
const dot = (a: Vec3, b: Vec3) => a.x * b.x + a.y * b.y + a.z * b.z;
const len = (a: Vec3) => Math.hypot(a.x, a.y, a.z);

interface Face {
  pts: Vec3[];
  n: Vec3; // outward normal
  d: number; // plane: dot(n, p) = d
  c: Vec3; // centroid
  color: number; // -1 = theme
  grid: [Vec3, Vec3][];
}

interface Brush {
  faces: Face[]; // visible faces
  planes: { n: Vec3; d: number }[]; // all faces (for rays and collisions)
  tris: Vec3[][] | null; // curved pieces: shots test the triangles themselves
  min: Vec3;
  max: Vec3;
  shots: boolean; // stops shots
  collide: boolean; // stops bots
}

/** Camera frame: eye at the origin, spawn facing on +z. */
function frame(eye: Vec3, yawDeg: number) {
  const s = Math.sin(yawDeg * D2R);
  const c = Math.cos(yawDeg * D2R);
  return (p: number[] | Vec3): Vec3 => {
    const x = (Array.isArray(p) ? p[0] : p.x) - eye.x;
    const y = (Array.isArray(p) ? p[1] : p.y) - eye.y;
    const z = (Array.isArray(p) ? p[2] : p.z) - eye.z;
    return { x: x * c - z * s, y, z: x * s + z * c };
  };
}

function newell(pts: Vec3[]): Vec3 {
  let x = 0;
  let y = 0;
  let z = 0;
  for (let i = 0; i < pts.length; i++) {
    const a = pts[i];
    const b = pts[(i + 1) % pts.length];
    x += (a.y - b.y) * (a.z + b.z);
    y += (a.z - b.z) * (a.x + b.x);
    z += (a.x - b.x) * (a.y + b.y);
  }
  const l = Math.hypot(x, y, z) || 1;
  return { x: x / l, y: y / l, z: z / l };
}

const GRID = 256; // grid spacing on the walls (units)

function faceGrid(pts: Vec3[], n: Vec3): [Vec3, Vec3][] {
  // only on axis-aligned rectangles (the boxes of almost every aim map)
  if (pts.length !== 4) return [];
  const ax = Math.abs(n.x) > 0.999 ? "x" : Math.abs(n.y) > 0.999 ? "y" : Math.abs(n.z) > 0.999 ? "z" : null;
  if (!ax) return [];
  const [u, v] = (ax === "x" ? ["y", "z"] : ax === "y" ? ["x", "z"] : ["x", "y"]) as ("x" | "y" | "z")[];
  const k = pts[0][ax];
  const lo = (a: "x" | "y" | "z") => Math.min(...pts.map((p) => p[a]));
  const hi = (a: "x" | "y" | "z") => Math.max(...pts.map((p) => p[a]));
  const u0 = lo(u), u1 = hi(u), v0 = lo(v), v1 = hi(v);
  const step = Math.max(GRID, Math.ceil(Math.max(u1 - u0, v1 - v0) / 60 / GRID) * GRID);
  const mk = (uu: number, vv: number): Vec3 => {
    const p = { x: 0, y: 0, z: 0 };
    p[ax] = k;
    p[u] = uu;
    p[v] = vv;
    return p;
  };
  const out: [Vec3, Vec3][] = [];
  for (let a = Math.ceil(u0 / step) * step; a < u1; a += step) if (a > u0) out.push([mk(a, v0), mk(a, v1)]);
  for (let b = Math.ceil(v0 / step) * step; b < v1; b += step) if (b > v0) out.push([mk(u0, b), mk(u1, b)]);
  return out;
}

function buildBrushes(m: SceMap, tf: (p: number[]) => Vec3): Brush[] {
  const out: Brush[] = [];
  for (const b of m.map.brushes) {
    const vs = b.v.map(tf);
    const center = vs.reduce((a, p) => ({ x: a.x + p.x / vs.length, y: a.y + p.y / vs.length, z: a.z + p.z / vs.length }), { x: 0, y: 0, z: 0 });
    const faces: Face[] = [];
    const planes: { n: Vec3; d: number }[] = [];
    for (const f of b.f) {
      const idx = f.slice(0, -1);
      const pts = idx.map((i) => vs[i]).filter(Boolean);
      if (pts.length < 3) continue;
      let n = newell(pts);
      const c = pts.reduce((a, p) => ({ x: a.x + p.x / pts.length, y: a.y + p.y / pts.length, z: a.z + p.z / pts.length }), { x: 0, y: 0, z: 0 });
      if (dot(n, sub(c, center)) < 0) n = { x: -n.x, y: -n.y, z: -n.z };
      planes.push({ n, d: dot(n, c) }); // every face, the hidden ones included
      const color = f[f.length - 1];
      if (color !== -2) faces.push({ pts, n, d: dot(n, c), c, color, grid: faceGrid(pts, n) });
    }
    const min = { x: Math.min(...vs.map((p) => p.x)), y: Math.min(...vs.map((p) => p.y)), z: Math.min(...vs.map((p) => p.z)) };
    const max = { x: Math.max(...vs.map((p) => p.x)), y: Math.max(...vs.map((p) => p.y)), z: Math.max(...vs.map((p) => p.z)) };
    if (planes.length < 4) planes.length = 0; // degenerate: the box is enough
    const tris = b.tri ? b.f.map((f) => f.slice(0, -1).map((i) => vs[i])).filter((t) => t.length === 3 && t.every(Boolean)) : null;
    out.push({ faces, planes, tris, min, max, shots: b.s === 1 && faces.length > 0, collide: !b.nc });
  }
  return out;
}

function rayTri(o: Vec3, d: Vec3, t: Vec3[]): number | null {
  // Möller–Trumbore
  const e1 = sub(t[1], t[0]);
  const e2 = sub(t[2], t[0]);
  const p = { x: d.y * e2.z - d.z * e2.y, y: d.z * e2.x - d.x * e2.z, z: d.x * e2.y - d.y * e2.x };
  const det = dot(e1, p);
  if (Math.abs(det) < 1e-12) return null;
  const s = sub(o, t[0]);
  const u = dot(s, p) / det;
  if (u < 0 || u > 1) return null;
  const q = { x: s.y * e1.z - s.z * e1.y, y: s.z * e1.x - s.x * e1.z, z: s.x * e1.y - s.y * e1.x };
  const v = dot(d, q) / det;
  if (v < 0 || u + v > 1) return null;
  const tt = dot(e2, q) / det;
  return tt > 0 ? tt : null;
}

/** Ray (origin, unit dir) against a convex brush: entry distance or null. */
function rayBrush(o: Vec3, d: Vec3, b: Brush): number | null {
  if (b.tris) {
    let best: number | null = null;
    for (const t of b.tris) {
      const h = rayTri(o, d, t);
      if (h !== null && (best === null || h < best)) best = h;
    }
    return best;
  }
  if (b.planes.length >= 4) {
    let tin = 0;
    let tout = Infinity;
    for (const p of b.planes) {
      const denom = dot(p.n, d);
      const dist = p.d - dot(p.n, o);
      if (Math.abs(denom) < 1e-9) {
        if (dist < 0) return null;
        continue;
      }
      const t = dist / denom;
      if (denom < 0) tin = Math.max(tin, t);
      else tout = Math.min(tout, t);
      if (tin > tout) return null;
    }
    // the eye inside the brush (a volume around the player, a platform): it doesn't block
    return tin > 0 ? tin : null;
  }
  return rayBox(o, d, b.min, b.max);
}

function rayBox(o: Vec3, d: Vec3, min: Vec3, max: Vec3): number | null {
  let tin = 0;
  let tout = Infinity;
  for (const a of ["x", "y", "z"] as const) {
    if (Math.abs(d[a]) < 1e-12) {
      if (o[a] < min[a] || o[a] > max[a]) return null;
      continue;
    }
    let t1 = (min[a] - o[a]) / d[a];
    let t2 = (max[a] - o[a]) / d[a];
    if (t1 > t2) [t1, t2] = [t2, t1];
    tin = Math.max(tin, t1);
    tout = Math.min(tout, t2);
    if (tin > tout) return null;
  }
  return tin > 0 ? tin : null;
}

function rayEllipsoid(o: Vec3, d: Vec3, c: Vec3, rx: number, ry: number): number | null {
  const oc = { x: (o.x - c.x) / rx, y: (o.y - c.y) / ry, z: (o.z - c.z) / rx };
  const dd = { x: d.x / rx, y: d.y / ry, z: d.z / rx };
  const a = dot(dd, dd);
  const b = 2 * dot(oc, dd);
  const cc = dot(oc, oc) - 1;
  const disc = b * b - 4 * a * cc;
  if (disc < 0) return null;
  const t = (-b - Math.sqrt(disc)) / (2 * a);
  return t >= 0 ? t : null;
}

function rayCylinder(o: Vec3, d: Vec3, c: Vec3, r: number, half: number): number | null {
  const ox = o.x - c.x;
  const oz = o.z - c.z;
  const a = d.x * d.x + d.z * d.z;
  let best: number | null = null;
  if (a > 1e-12) {
    const b = 2 * (ox * d.x + oz * d.z);
    const cc = ox * ox + oz * oz - r * r;
    const disc = b * b - 4 * a * cc;
    if (disc >= 0) {
      const t = (-b - Math.sqrt(disc)) / (2 * a);
      const y = o.y + t * d.y - c.y;
      if (t >= 0 && Math.abs(y) <= half) best = t;
    }
  }
  // caps
  if (Math.abs(d.y) > 1e-12) {
    for (const s of [-1, 1]) {
      const t = (c.y + s * half - o.y) / d.y;
      if (t < 0) continue;
      const x = o.x + t * d.x - c.x;
      const z = o.z + t * d.z - c.z;
      if (x * x + z * z <= r * r && (best === null || t < best)) best = t;
    }
  }
  return best;
}

/**
 * KovaaK's "Cylindrical" body is a capsule (Unreal's character capsule: the height includes
 * the two hemispherical caps), drawn as a pill: a cylinder of half-height `half - r` between
 * two spheres of radius r.
 */
function rayCapsule(o: Vec3, d: Vec3, c: Vec3, r: number, half: number): number | null {
  const a = Math.max(0, half - r);
  let best: number | null = null;
  const ox = o.x - c.x;
  const oz = o.z - c.z;
  const A = d.x * d.x + d.z * d.z;
  if (a > 0 && A > 1e-12) {
    const B = 2 * (ox * d.x + oz * d.z);
    const C = ox * ox + oz * oz - r * r;
    const disc = B * B - 4 * A * C;
    if (disc >= 0) {
      const t = (-B - Math.sqrt(disc)) / (2 * A);
      const y = o.y + t * d.y - c.y;
      if (t >= 0 && Math.abs(y) <= a) best = t;
    }
  }
  for (const s of a > 0 ? [-1, 1] : [0]) {
    const t = rayEllipsoid(o, d, { x: c.x, y: c.y + s * a, z: c.z }, r, r);
    if (t !== null && (best === null || t < best)) best = t;
  }
  return best;
}

// --------------------------------------------------------------- bots

interface Bot {
  live: LiveTarget;
  slot: number;
  profile: SceProfile;
  pos: Vec3; // body center
  vel: Vec3;
  hp: number;
  ground: boolean;
  dodge: SceDodge | null;
  dodgeUntil: number;
  lr: number;
  lrPrev: number;
  lrUntil: number;
  fb: number;
  fbUntil: number;
  reactAt: number;
  reactReady: number;
  dieAt: number; // self destruct (ms), Infinity if none
  lastPath: number;
  dmgTaken: number;
  lastHit: number; // ms
  moves: MoveState[];
  active: { until: number; vel: Vec3; move: SceMove } | null;
  boosted: boolean; // a dash: MaxSpeed doesn't clamp until it slows down
  ghost: Set<Brush>; // brushes it spawned inside (skeet under the floor): ignored until it leaves them
  crouch: boolean;
  strafed: boolean; // has it strafed yet (firstDir applies to the first strafe only)
  // a bot with no aim profile never turns to the player: it strafes along the right of its
  // spawn rotation and walks along its forward (null = it faces the player: strafes orbit)
  side: { x: number; z: number } | null;
  trial: { value: number; spawn: number; missed: boolean; closed: boolean } | null; // adaptive scenes
  ud: number; // flyer: +1 up, -1 down, 0 paused
  udPrev: number;
  udUntil: number;
}

interface SlotState {
  next: number; // next profile index (rotation)
  deaths: number;
  respawnAt: number | null;
  done: boolean;
}

const PATH_EVERY_MS = 8;
const BASE_GRAVITY = 980; // Unreal: cm/s² (Character Gravity is a multiplier)

function pickWeighted<T extends { weight: number }>(xs: T[]): T | null {
  if (!xs.length) return null;
  const total = xs.reduce((a, x) => a + Math.max(0, x.weight), 0);
  let r = Math.random() * (total || 1);
  for (const x of xs) {
    r -= Math.max(0, x.weight);
    if (r <= 0) return x;
  }
  return xs[xs.length - 1];
}

function rgb(c: number): string {
  return `#${c.toString(16).padStart(6, "0")}`;
}

/** Eye height above the spawn point: capsule center + eye + CameraOffset (as in sce.py). */
export function eyeHeight(pc: SceChar | null): number {
  const h = pc?.height ?? 230;
  return h / 2 + Math.min(64, h * 0.4) + (pc?.camera?.[2] ?? 0);
}

// --------------------------------------------------------------- scenario

/** A coach variant on the real map: bots scaled, faster or slower, more or fewer at once. */
function tweaked(m: SceMap, tw: { radius: number; speed: number; targets: number | null } | undefined): SceMap {
  if (!tw) return m;
  const profiles: Record<string, SceProfile> = {};
  for (const [k, p] of Object.entries(m.profiles)) {
    const c = p.char;
    profiles[k] = {
      ...p,
      char: {
        ...c,
        radius: c.radius * tw.radius,
        height: c.height * tw.radius,
        headRadius: c.headRadius * tw.radius,
        speed: c.speed * tw.speed,
        accel: c.accel * tw.speed,
      },
    };
  }
  let slots = m.slots;
  if (tw.targets && tw.targets !== slots.length && slots.length) {
    slots = Array.from({ length: tw.targets }, (_, i) => m.slots[i % m.slots.length]);
  }
  return { ...m, profiles, slots };
}

const MAX_RUN_MS = 300_000; // kvkMaps.ts MAX_SCE_MS: a run is at most 5 min

export function sceScenario(spec: ScenarioSpec, original: SceMap): Scenario {
  const m = tweaked(original, spec.origin?.tweak);
  const ps = m.map.playerSpawns[Math.floor(Math.random() * m.map.playerSpawns.length)] ?? [0, 0, 0, 0];
  const eye: Vec3 = { x: ps[0], y: ps[1] + eyeHeight(m.player.char), z: ps[2] };
  const yaw0 = ps[3] ?? 0;
  const tf = frame(eye, yaw0);
  const brushes = buildBrushes(m, tf);
  const solid = brushes.filter((b) => b.collide); // clip brushes block bots too
  const shotBlockers = brushes.filter((b) => b.shots);
  const spawns = m.map.botSpawns.map((raw) => {
    const p = raw.slice(0, 4) as number[];
    const extra = (raw[4] ?? {}) as { box?: number[][]; only?: string[] };
    // a volume's box, as its corners in the eye frame (rotated: keep the transformed corners)
    const box = extra.box
      ? [0, 1].flatMap((a) => [0, 1].flatMap((b) => [0, 1].map((c) => tf([extra.box![a][0], extra.box![b][1], extra.box![c][2]]))))
      : null;
    return { p: tf(p), yaw: (p[3] ?? 0) - yaw0, box, only: extra.only ?? null };
  });
  // a world vector (the map's x, y, z) in the eye frame: the frame's rotation only
  const o0 = tf([0, 0, 0]);
  const offsetTf = (x: number, y: number, z: number): Vec3 => sub(tf([x, y, z]), o0);
  // the world's bounds: a bot that leaves them (fell through or out of the map) dies like
  // under Unreal's KillZ and its slot respawns, instead of falling forever
  const killBelow = brushes.length ? Math.min(...brushes.map((b) => b.min.y)) - 2000 : -Infinity;
  const far = brushes.length
    ? Math.max(...brushes.flatMap((b) => [Math.abs(b.min.x), Math.abs(b.max.x), Math.abs(b.min.z), Math.abs(b.max.z)])) * 2 + 10000
    : Infinity;
  // a closed room (walls on every side): a bot outside its box got out through a wall
  // (it can't come back), so it dies at once instead of at `far`
  const room = brushes.length
    ? {
        min: { x: Math.min(...brushes.map((b) => b.min.x)), y: Math.min(...brushes.map((b) => b.min.y)), z: Math.min(...brushes.map((b) => b.min.z)) },
        max: { x: Math.max(...brushes.map((b) => b.max.x)), y: Math.max(...brushes.map((b) => b.max.y)), z: Math.max(...brushes.map((b) => b.max.z)) },
      }
    : null;
  const closed = !!room && (["x", "z"] as const).every((a) =>
    [room.min[a], room.max[a]].every((edge) =>
      brushes.some((b) => Math.abs((edge === room.min[a] ? b.min[a] : b.max[a]) - edge) < 1 && b.max.y - b.min.y > 200),
    ),
  );
  const outside = (b: { pos: Vec3 }) =>
    closed && !!room && (b.pos.x < room.min.x - 50 || b.pos.x > room.max.x + 50 || b.pos.z < room.min.z - 50 || b.pos.z > room.max.z + 50);
  let viewCam: Camera = { yaw: 0, pitch: 0 }; // the player's view, for the spawn cone rules
  const ts = m.timescale || 1;
  const w = m.player.weapon;
  const sc = m.score;
  // Timelimit is GAME time: at Timescale 0.7 a 42 s timer lasts 60 s ("Leapcorn Pure 15%
  // Slower": the owner's last kill at 59.65 s), and the weapon fires in game time too (PGTI
  // Voltaic Easy 80%: 4795 shots of 0.01 s at 0.8 in its 48 s). The spec carries the .sce's
  // timelimit (kvkMaps.ts, capped at 5 min); a coach variant's own length stays as it is.
  const limMs = Math.round(m.timelimit * 1000);
  const fromSce = spec.durationMs === limMs || (spec.durationMs === MAX_RUN_MS && limMs > MAX_RUN_MS);
  const limReal = Math.round(limMs / ts);
  const durationMs = fromSce ? Math.min(MAX_RUN_MS, limReal) : spec.durationMs;

  const all: TargetRecord[] = [];
  const path: [number, number, number, number][] = [];
  let bots: Bot[] = [];
  const slots: SlotState[] = m.slots.map(() => ({ next: 0, deaths: 0, respawnAt: null, done: false }));
  let nextId = 1;
  // ----- adaptive scale (Lakaim scenes, ADR 0019): each new bot is the staircase value
  // wide (head, body) and proportionally slower and longer-lived; a bot is a trial: killed,
  // with no miss on it, within trialTimeoutMs = success (the same rule as the spheres)
  const ad = m.lakaim && spec.adaptive && spec.adaptive.param === "scale" ? spec.adaptive : null;
  let stair: StaircaseState | null = ad ? startStaircase(ad) : null;
  const adaptTrace: [number, number, number][] = [];
  const [sa, sb, sc0, sd] = m.adapt?.speed ?? [1.3, 0.4, 0.8, 0.6];
  const [le, lf] = m.adapt?.life ?? [0.7, 0.3];
  const speedMult = (k: number) => Math.max(sd, Math.min(sa, sa - sb * (k - sc0)));
  const lifeMult = (k: number) => le + lf * k;

  function scaled(p: SceProfile, k: number): SceProfile {
    const c = p.char;
    const hr = c.headRadius * k;
    const char: SceChar = {
      ...c,
      radius: c.shape === "Spheroid" ? c.radius * k : c.radius * k,
      height: c.shape === "Spheroid" ? c.height * k : c.height,
      headRadius: hr,
      // the head grows around its centre (it stays at head height, in its window)
      headOffset: c.headOffset - (hr - c.headRadius),
      speed: c.speed * speedMult(k),
      life: c.life ? c.life * lifeMult(k) : c.life,
    };
    const sm = speedMult(k);
    const dodges = p.dodges.map((d) => ({
      ...d,
      // the same strafe distance, a slower rhythm: an easier peek stays out longer
      lrTime: [d.lrTime[0] / sm, d.lrTime[1] / sm] as [number, number],
      pause: [d.pause[0] / sm, d.pause[1] / sm] as [number, number],
    }));
    return { ...p, char, dodges };
  }

  function closeTrial(b: Bot, t: number, killed: boolean) {
    if (!ad || !stair || !b.trial || b.trial.closed) return;
    b.trial.closed = true;
    const ok = killed && !b.trial.missed && t - b.trial.spawn <= ad.trialTimeoutMs;
    // the staircase's value at this step (with several bots at once, the bot itself may have
    // been born a step earlier): the analysis replays the staircase from these rows
    adaptTrace.push([Math.round(t * 1000) / 1000, stair.value, ok ? 1 : 0]);
    stair = stepStaircase(ad, stair, ok);
  }

  /** a shot that killed nothing: the bot nearest to the crosshair takes the miss */
  function blameMiss(cam: Camera) {
    if (!ad) return;
    const f = forward(cam);
    let best: Bot | null = null;
    let bestCos = -2;
    for (const b of bots) {
      const p = aimPoint(b);
      const c = dot(f, p) / (len(p) || 1);
      if (c > bestCos) {
        bestCos = c;
        best = b;
      }
    }
    if (best?.trial) best.trial.missed = true;
  }
  let last = 0;
  let shots = 0;
  let hits = 0;
  let kills = 0;
  let damage = 0;
  let nextShot = 0;
  let holdingNow = false;
  let ended = false;
  let elapsed = 0;

  // ----- records in the analysis' format: the bot's direction on the wall z = 20

  function wallRec(p: Vec3, r: number): { x: number; y: number; z: number; r: number } {
    const yaw = Math.max(-85, Math.min(85, Math.atan2(p.x, p.z) * R2D));
    const pitch = Math.max(-85, Math.min(85, Math.atan2(p.y, Math.hypot(p.x, p.z)) * R2D));
    const wp = wallPoint(yaw, pitch);
    const ang = Math.asin(Math.min(1, r / Math.max(len(p), r + 1e-6))) * R2D;
    return { ...wp, r: radiusForAngle(wp, ang) };
  }

  // head-only bots (a sliver of a body under a head): what counts is the head
  const headOnly = (c: SceChar) => c.head && c.headRadius > c.radius * 1.5;

  function visualRadius(b: Bot): number {
    const c = b.profile.char;
    if (headOnly(c) || c.shape === "Humanoid") return c.headRadius;
    return c.shape === "Spheroid" ? Math.max(c.radius, c.height / 2) : c.radius;
  }

  /** The point the records follow: the body center, or the head on head-only bots. */
  function aimPoint(b: Bot): Vec3 {
    return headOnly(b.profile.char) || b.profile.char.shape === "Humanoid" ? headCenter(b) : b.pos;
  }

  function record(b: Bot, t: number, force: boolean) {
    if (!force && t - b.lastPath < PATH_EVERY_MS) return;
    b.lastPath = t;
    const wr = wallRec(aimPoint(b), visualRadius(b));
    b.live.pos.x = wr.x;
    b.live.pos.y = wr.y;
    b.live.pos.z = wr.z;
    b.live.rec.r = wr.r;
    if (b.profile.char.speed > 0 || b.profile.char.gravity > 0) {
      path.push([Math.round(t * 1000) / 1000, b.live.rec.id, wr.x, wr.y]);
    }
  }

  // ----- spawning

  function overlaps(c: Vec3, ch: SceChar): boolean {
    const r = ch.radius;
    const h = ch.height / 2;
    for (const o of bots) {
      const oc = o.profile.char;
      if (Math.abs(o.pos.y - c.y) < h + oc.height / 2 && Math.hypot(o.pos.x - c.x, o.pos.z - c.z) < r + oc.radius) return true;
    }
    return false;
  }

  /** The character's spawn rules: radius around the other bots, cone of the player's view. */
  function spawnAllowed(c: Vec3, ch: SceChar): boolean {
    const inv = !!ch.blockInvert;
    const r = ch.blockRadius ?? 0;
    if (r > 0 && bots.length) {
      const near = bots.some((o) => len(sub(o.pos, c)) <= r);
      if (inv ? !near : near) return false;
    }
    const fov = ch.blockFov ?? 0;
    const dist = ch.blockDist ?? 0;
    if (fov > 0 || dist > 0) {
      const d = len(c);
      const within = dist <= 0 || d <= dist;
      let inCone = true;
      if (fov > 0) {
        const f = forward(viewCam);
        const ang = Math.acos(Math.max(-1, Math.min(1, dot(f, c) / (d || 1)))) * R2D;
        inCone = ang <= fov / 2;
      }
      const blocked = within && inCone;
      if (inv ? !blocked : blocked) return false;
    }
    return true;
  }

  /** Reflex spawns sit at, or a little inside, the floor: the game puts the body on it. */
  function settle(c: Vec3, ch: SceChar) {
    for (let pass = 0; pass < 4; pass++) {
      const under = solid.find((br) => overlap(c, ch, br) && br.max.y - (c.y - ch.height / 2) <= Math.max(64, ch.height * 0.5) && c.y > br.min.y);
      if (!under) break;
      c.y = under.max.y + ch.height / 2 + 0.5;
    }
  }

  const insideBox = (p: Vec3, br: Brush) =>
    p.x > br.min.x && p.x < br.max.x && p.y > br.min.y && p.y < br.max.y && p.z > br.min.z && p.z < br.max.z;

  /** The point is inside a solid, shot-stopping brush (its real convex shape when it has one). */
  function buried(p: Vec3): boolean {
    return solid.some((br) => {
      if (!br.shots || br.tris || !insideBox(p, br)) return false;
      return br.planes.length >= 4 ? br.planes.every((pl) => dot(pl.n, p) < pl.d - 0.5) : true;
    });
  }

  /** Moves the body out of a brush it overlaps, along the axis that needs the least. */
  function depenetrate(c: Vec3, ch: SceChar, br: Brush) {
    const r = ch.radius;
    const h = ch.height / 2;
    const opts: [number, "x" | "y" | "z"][] = [
      [br.max.x - (c.x - r), "x"],
      [-((c.x + r) - br.min.x), "x"],
      [br.max.y - (c.y - h), "y"],
      [-((c.y + h) - br.min.y), "y"],
      [br.max.z - (c.z - r), "z"],
      [-((c.z + r) - br.min.z), "z"],
    ];
    let best = opts[0];
    for (const o of opts) if (Math.abs(o[0]) < Math.abs(best[0])) best = o;
    c[best[1]] += best[0] + Math.sign(best[0]) * 0.5;
  }

  function spawn(slotIdx: number, t: number) {
    const slot = m.slots[slotIdx];
    const st = slots[slotIdx];
    const names = slot.profiles;
    const name = slot.random ? names[Math.floor(Math.random() * names.length)] : names[st.next % names.length];
    st.next++;
    const base = m.profiles[name];
    if (!base) return;
    const k = stair ? stair.value : 1;
    const profile = stair ? scaled(base, k) : base;
    const ch = profile.char;
    // PermittedCharacterProfiles names the CHARACTER profile (KovaaK's ignores case)
    const who = [name, ch.name].map((x) => x.trim().toLowerCase());
    const allowed = spawns.filter((s) => !s.only || s.only.some((o) => who.includes(o.trim().toLowerCase())));
    const pool = allowed.length ? allowed : spawns;
    let pos: Vec3 | null = null;
    let fallback: Vec3 | null = null;
    let yaw = 0;
    let fallbackYaw = 0;
    for (let i = 0; i < 120; i++) {
      const s = pool[Math.floor(Math.random() * pool.length)];
      let base = s.p;
      if (s.box) {
        // uniform point inside the volume (trilinear between its 8 corners)
        const [u, v, w] = [Math.random(), Math.random(), Math.random()];
        const k = s.box;
        const lerp = (a: Vec3, b: Vec3, f: number): Vec3 => ({ x: a.x + (b.x - a.x) * f, y: a.y + (b.y - a.y) * f, z: a.z + (b.z - a.z) * f });
        base = lerp(lerp(lerp(k[0], k[4], u), lerp(k[2], k[6], u), v), lerp(lerp(k[1], k[5], u), lerp(k[3], k[7], u), v), w);
      }
      const c = { x: base.x, y: base.y + ch.height / 2 + ch.spawnOffset + 0.5, z: base.z };
      const lo = ch.spawnOffMin ?? [0, 0, 0];
      const hi = ch.spawnOffMax ?? [0, 0, 0];
      const ox = rand(lo[0], hi[0]);
      const oy = rand(lo[1], hi[1]);
      const oz = rand(lo[2], hi[2]);
      if (ox || oy || oz) {
        // SpawnOffsetMin/Max are WORLD axes (Unreal X = the map's z, Y = x, Z = up), not
        // the spawn point's facing: "Avasphere", "Avomi SmoothinTrack", "waldoTS", the
        // "1w3ts Pasu Perfected" maps size the offset to the room on those axes (±3800 in
        // a room 7680 deep), and turned by the spawn's yaw it threw the bots through the
        // walls, where they fell forever and their slot never respawned.
        const v = offsetTf(oy, oz, ox);
        c.x += v.x;
        c.y += v.y;
        c.z += v.z;
      }
      settle(c, ch);
      fallback = c;
      fallbackYaw = s.yaw;
      // a point whose bot would sit inside a solid block (a spawn grid that runs into the
      // walls, "1w6t 180"): the game cannot place it there; another point is drawn
      if (overlaps(c, ch) || !spawnAllowed(c, ch) || buried(c)) continue;
      pos = c;
      yaw = s.yaw;
      break;
    }
    if (!pos) yaw = fallbackYaw;
    pos = pos ?? fallback;
    if (!pos) return;
    const rec: TargetRecord = { id: nextId++, spawn_ms: t, end_ms: null, killed: false, x: 0, y: 0, z: 0, r: 0 };
    all.push(rec);
    const b: Bot = {
      live: { rec, pos: { x: 0, y: 0, z: 0 }, hp: 1 },
      slot: slotIdx,
      profile,
      pos,
      vel: { x: 0, y: 0, z: 0 },
      hp: ch.health,
      ground: false,
      dodge: null,
      dodgeUntil: t,
      lr: 0,
      lrPrev: Math.random() < 0.5 ? -1 : 1,
      lrUntil: t,
      fb: 0,
      fbUntil: t,
      reactAt: Infinity,
      reactReady: t,
      dieAt: ch.life ? t + (ch.life * 1000) / ts : Infinity,
      lastPath: -Infinity,
      dmgTaken: 0,
      lastHit: -Infinity,
      moves: (ch.moves ?? []).map((mv) => ({
        charges: Math.min(mv.charges, mv.onSpawn),
        rechargeAt: t + (mv.recharge * 1000) / ts,
        nextUse: t,
        pending: Infinity,
      })),
      active: null,
      boosted: false,
      ghost: new Set(),
      crouch: false,
      strafed: false,
      ud: 0,
      // only flyers that alternate up/down draw a random first direction (others keep the stream)
      udPrev: profile.char.flyUD && profile.dodges.some((d) => d.ud) && Math.random() < 0.5 ? -1 : 1,
      // right = (cos yaw, 0, -sin yaw) of the spawn's rotation (forward = (sin yaw, 0, cos yaw))
      udUntil: t,
      side: profile.aims === false ? { x: Math.cos(yaw * D2R), z: -Math.sin(yaw * D2R) } : null,
      trial: stair ? { value: k, spawn: t, missed: false, closed: false } : null,
    };
    // a body that only touches a wall (a spawn volume flush with the back wall) is pushed
    // out of it, as Unreal does when it spawns a character; only a body whose centre is
    // inside the brush (skeet under the floor) ignores it until it leaves it. Before, any
    // touch made the wall a ghost: bots that back away from the player walked through it
    // and out of the map ("rx 1w4ts vbr", "WavyClick", "eth truste_vbr").
    for (let pass = 0; pass < 4; pass++) {
      const br = solid.find((x) => overlap(b.pos, ch, x) && !insideBox(b.pos, x));
      if (!br) break;
      depenetrate(b.pos, ch, br);
    }
    for (const br of solid) if (overlap(b.pos, ch, br)) b.ghost.add(br);
    bots.push(b);
    record(b, t, true);
    rec.x = b.live.pos.x; // the spawn position, on the wall
    rec.y = b.live.pos.y;
    rec.z = b.live.pos.z;
  }

  function remove(b: Bot, t: number, killed: boolean) {
    closeTrial(b, t, killed);
    b.live.rec.end_ms = t;
    b.live.rec.killed = killed;
    record(b, t, true);
    bots = bots.filter((o) => o !== b);
    const st = slots[b.slot];
    st.deaths++;
    const lives = m.slots[b.slot].lives;
    if (lives > 0 && st.deaths >= lives) {
      st.done = true;
      return;
    }
    const [lo, hi] = b.profile.char.respawn;
    const delay = (rand(Math.max(0, lo), Math.max(lo, hi)) * 1000) / ts;
    st.respawnAt = t + delay;
  }

  // ----- movement

  function overlap(c: Vec3, ch: SceChar, b: Brush): boolean {
    const r = ch.radius;
    const h = ch.height / 2;
    return !(
      c.x + r <= b.min.x || c.x - r >= b.max.x ||
      c.y + h <= b.min.y || c.y - h >= b.max.y ||
      c.z + r <= b.min.z || c.z - r >= b.max.z
    );
  }

  function blocked(c: Vec3, ch: SceChar, ghost?: Set<Brush>): Brush | null {
    for (const b of solid) {
      if (ghost?.has(b)) continue;
      if (overlap(c, ch, b)) return b;
    }
    return null;
  }

  /** The body height now (a crouching Humanoid is shorter; the feet stay on the ground). */
  function height(b: Bot): number {
    const ch = b.profile.char;
    return b.crouch && ch.crouchHeight ? ch.crouchHeight : ch.height;
  }

  function setCrouch(b: Bot, on: boolean) {
    const ch = b.profile.char;
    if (!ch.crouchHeight || b.crouch === on) return;
    const dh = ch.height - ch.crouchHeight;
    b.crouch = on;
    b.pos.y += on ? -dh / 2 : dh / 2;
  }

  function newLR(b: Bot, t: number, d: SceDodge) {
    if (b.lr !== 0 && (d.pause[1] > 0 || d.pause[0] > 0)) {
      // pause between strafes
      b.lrPrev = b.lr;
      b.lr = 0;
      b.lrUntil = t + (rand(d.pause[0], Math.max(d.pause[0], d.pause[1])) * 1000) / ts;
      return;
    }
    const prev = b.lr !== 0 ? b.lr : b.lrPrev;
    let dir = d.lr ? -prev : Math.random() < 0.5 ? -1 : 1;
    if (!b.strafed && d.firstDir) {
      // lr moves along the bot's right as it faces the player: x of that right is -z/dist
      const rx = -b.pos.z / (Math.hypot(b.pos.x, b.pos.z) || 1);
      dir = Math.sign(rx || -1) * Math.sign(d.firstDir) > 0 ? 1 : -1;
    }
    b.strafed = true;
    const ch0 = b.profile.char;
    if (d.crouchFreq && ch0.crouchHeight && Math.random() < d.crouchFreq) setCrouch(b, !b.crouch);
    b.lrPrev = prev;
    b.lr = dir;
    const mult = dir < 0 ? d.leftMult : d.rightMult;
    b.lrUntil = t + (rand(d.lrTime[0], Math.max(d.lrTime[0], d.lrTime[1])) * mult * 1000) / ts;
    const ch = b.profile.char;
    if (b.ground && d.jumpFreq > 0 && ch.jump > 0 && Math.random() < d.jumpFreq) {
      b.vel.y = ch.jump;
      b.ground = false;
    }
  }

  /** Movement abilities: recharge, decide, launch. Returns true if the bot died from it. */
  function abilities(b: Bot, t: number): boolean {
    const ch = b.profile.char;
    const list = ch.moves ?? [];
    if (b.active && t >= b.active.until) {
      const f = b.active.move.endFactor;
      b.vel = { x: b.vel.x * f, y: b.vel.y * f, z: b.vel.z * f };
      b.active = null;
    }
    const dist = Math.hypot(b.pos.x, b.pos.y, b.pos.z);
    for (let i = 0; i < list.length; i++) {
      const mv = list[i];
      const st = b.moves[i];
      while (st.charges < mv.charges && t >= st.rechargeAt) {
        st.charges++;
        st.rechargeAt += Math.max(1, (mv.recharge * 1000) / ts);
      }
      if (st.charges < 1 || t < st.nextUse || b.active) continue;
      const allowed = (b.ground && mv.ground) || (!b.ground && mv.air) || t >= st.pending;
      if (!allowed || dist < mv.minDist || dist > mv.maxDist) continue;
      st.pending = Infinity;
      if (st.charges >= mv.charges) st.rechargeAt = t + (mv.recharge * 1000) / ts;
      st.charges--;
      st.nextUse = t + (mv.reuse * 1000) / ts;
      // direction: toward the player (at the origin), or along the strafe keys
      let dir: Vec3;
      if (mv.keys) {
        const h = Math.hypot(b.pos.x, b.pos.z) || 1;
        const tx = -b.pos.x / h;
        const tz = -b.pos.z / h;
        const lr = b.lr !== 0 ? b.lr : Math.random() < 0.5 ? -1 : 1;
        dir = { x: tz * lr + tx * b.fb, y: 0, z: -tx * lr + tz * b.fb };
      } else {
        dir = { x: -b.pos.x, y: mv.vertical ? -b.pos.y : 0, z: -b.pos.z };
      }
      const l = len(dir) || 1;
      const vel = { x: (dir.x / l) * mv.main, y: (dir.y / l) * mv.main + mv.up, z: (dir.z / l) * mv.main };
      b.vel = { ...vel };
      b.boosted = true;
      b.ground = b.ground && vel.y <= 0;
      if (mv.duration > 0) b.active = { until: t + (mv.duration * 1000) / ts, vel, move: mv };
      if (mv.hp) {
        b.hp = Math.min(ch.health, b.hp + mv.hp);
        if (b.hp <= 1e-6) return true;
      }
    }
    return false;
  }

  function stepBot(b: Bot, t: number, dt: number) {
    const ch = b.profile.char;
    const prof = b.profile;
    if (prof.dodges.length && t >= b.dodgeUntil) {
      b.dodge = pickWeighted(prof.dodges);
      const [lo, hi] = prof.dodgeChange;
      b.dodgeUntil = t + (rand(lo, Math.max(lo, hi)) * 1000) / ts;
    }
    const d = b.dodge;
    const moves = ch.speed > 0 && d;
    if (moves && d) {
      if (t >= b.reactAt) {
        b.reactAt = Infinity;
        b.lrUntil = t; // a hit flips the strafe
      }
      if (t >= b.lrUntil) newLR(b, t, d);
      const dist = Math.hypot(b.pos.x, b.pos.z);
      if (dist > d.maxDist) b.fb = 1;
      else if (dist < d.minDist) b.fb = -1;
      else if (d.fb) {
        if (t >= b.fbUntil) {
          b.fb = b.fb === 0 ? (Math.random() < 0.5 ? -1 : 1) : -b.fb;
          b.fbUntil = t + (rand(d.fbTime[0], Math.max(d.fbTime[0], d.fbTime[1])) * 1000) / ts;
        }
      } else b.fb = 0;
    }
    // wish direction: strafe = perpendicular to the line to the player (who is at the origin)
    let wx = 0;
    let wz = 0;
    if (moves) {
      const dist = Math.hypot(b.pos.x, b.pos.z) || 1;
      // toward the player (or, for a bot that never turns, its own forward: (-right.z, right.x))
      const tx = b.side ? -b.side.z : -b.pos.x / dist;
      const tz = b.side ? b.side.x : -b.pos.z / dist;
      const rx = tz; // right of the bot as it faces that way
      const rz = -tx;
      wx = rx * b.lr * ch.strafeMult + tx * b.fb * (b.fb < 0 ? ch.backMult : 1);
      wz = rz * b.lr * ch.strafeMult + tz * b.fb * (b.fb < 0 ? ch.backMult : 1);
      const l = Math.hypot(wx, wz);
      if (l > 1e-9) {
        const sp = ch.speed * Math.min(1, l);
        wx = (wx / l) * sp;
        wz = (wz / l) * sp;
      }
    }
    // acceleration toward the wish velocity (air: AirControl of it); braking without input
    const accel = b.ground || ch.gravity <= 0 ? ch.accel : ch.accel * ch.airControl;
    const want = Math.hypot(wx, wz) > 0;
    const act = b.active;
    if (act) {
      // during the ability the velocity is the ability's
      b.vel.x = act.vel.x;
      b.vel.z = act.vel.z;
      if (act.move.noGravity) b.vel.y = act.vel.y;
    } else if (b.boosted && !b.ground && ch.gravity > 0) {
      // launched: ballistic until it lands
    } else if (want && accel > 0) {
      const ax = wx - b.vel.x;
      const az = wz - b.vel.z;
      const l = Math.hypot(ax, az);
      const k = Math.min(1, (accel * dt) / (l || 1));
      b.vel.x += ax * k;
      b.vel.z += az * k;
    } else if (want) {
      b.vel.x = wx;
      b.vel.z = wz;
    } else if (b.ground || ch.gravity <= 0) {
      const sp = Math.hypot(b.vel.x, b.vel.z);
      if (sp > 0) {
        const dec = Math.max(ch.braking, ch.friction * sp) * dt;
        const k = Math.max(0, sp - dec) / sp;
        b.vel.x *= k;
        b.vel.z *= k;
      }
    }
    const top = ch.speed * Math.max(1, ch.strafeMult);
    const hs = Math.hypot(b.vel.x, b.vel.z);
    if (b.boosted && !act && (b.ground || ch.gravity <= 0) && hs > top) {
      // a dash on the ground: friction brings it back to the normal speed
      const k = Math.max(0, hs - Math.max(ch.braking, ch.friction * hs) * dt) / (hs || 1);
      b.vel.x *= k;
      b.vel.z *= k;
    }
    if (b.boosted && !act && (b.ground || ch.gravity <= 0) && Math.hypot(b.vel.x, b.vel.z) <= top + 1e-6) b.boosted = false;
    if (!b.boosted && top > 0 && hs > top) {
      b.vel.x *= top / hs;
      b.vel.z *= top / hs;
    }
    const flying = !!(moves && d && d.ud && ch.flyUD);
    if (flying && d) {
      // a flyer alternating "jump" (up) and "crouch" (down): Eclipse Flick's UD targets come out
      // from behind the blocker this way; the vertical speed is the flight speed, at most MaxSpeed
      if (t >= b.udUntil) {
        const [p0, p1] = d.udPause ?? [0, 0];
        if (b.ud !== 0 && (p0 > 0 || p1 > 0)) {
          b.udPrev = b.ud;
          b.ud = 0;
          b.udUntil = t + (rand(p0, Math.max(p0, p1)) * 1000) / ts;
        } else {
          b.ud = -(b.ud || b.udPrev);
          const [u0, u1] = d.udTime ?? [0.5, 0.5];
          b.udUntil = t + (rand(u0, Math.max(u0, u1)) * 1000) / ts;
        }
      }
      const vmax = Math.min(ch.speed, b.ud > 0 ? (ch.flyUp ?? ch.speed) : (ch.flyDown ?? ch.speed));
      const dv = b.ud * vmax - b.vel.y;
      const step = (ch.accel || 1e9) * dt;
      b.vel.y += Math.abs(dv) <= step ? dv : Math.sign(dv) * step;
    } else if (ch.gravity > 0 && !(act && act.move.noGravity)) b.vel.y -= BASE_GRAVITY * ch.gravity * dt;
    // move axis by axis; a wall stops that axis (and flips the strafe)
    for (const a of ["x", "z", "y"] as const) {
      const v = b.vel[a];
      if (v === 0) continue;
      const old = b.pos[a];
      b.pos[a] += v * dt;
      const hit = blocked(b.pos, ch, b.ghost);
      if (hit) {
        b.pos[a] = old;
        b.vel[a] = 0;
        if (a === "y") {
          if (v < 0) b.ground = true;
          if (flying) b.udUntil = t; // a floor or a ceiling turns the flight back
        } else if (moves && b.dodge && b.lr !== 0) {
          // blocked: the strafe turns back along the same line (re-aimed from a corner it
          // would point into the walls again and the bot would stay stuck there)
          if (!b.side) {
            b.lrUntil = t; // a bot facing the player picks its next strafe
            continue;
          }
          b.lr = -b.lr;
          b.lrPrev = b.lr;
          const mult = b.lr < 0 ? b.dodge.leftMult : b.dodge.rightMult;
          b.lrUntil = t + (rand(b.dodge.lrTime[0], Math.max(b.dodge.lrTime[0], b.dodge.lrTime[1])) * mult * 1000) / ts;
        }
      } else if (a === "y") {
        b.ground = false;
      }
    }
    if (ch.gravity > 0 && !b.ground && b.vel.y === 0) {
      // standing on something?
      const probe = { ...b.pos, y: b.pos.y - 1 };
      b.ground = !!blocked(probe, ch, b.ghost);
    }
    // regeneration only once the hits stop ("Regenerating Pokeball": keep the beam on until it pops)
    const quiet = Math.max(ch.regenDelay ?? 0, 0.1) * 1000;
    if (b.ghost.size) for (const br of [...b.ghost]) if (!overlap(b.pos, ch, br)) b.ghost.delete(br);
    if (ch.regen > 0 && b.hp < ch.health && t - b.lastHit >= quiet) b.hp = Math.min(ch.health, b.hp + ch.regen * dt);
    b.live.hp = ch.health > 0 ? Math.max(0, b.hp / ch.health) : 1;
  }

  // ----- shooting

  /**
   * The head rests on top of the body (top + head radius) and MainBBHeadOffset moves it.
   * The maps confirm it: Pokeball (h 128, head 60, offset -124) puts the head exactly on
   * the body's center, like "TAF OwO" (64, 30, -64) and "Horizontalish" (11, 5.5, -10.5):
   * a single sphere whose hits all count as headshots.
   */
  function headCenter(b: Bot): Vec3 {
    const ch = b.profile.char;
    return { x: b.pos.x, y: b.pos.y + height(b) / 2 + ch.headRadius + ch.headOffset, z: b.pos.z };
  }

  /** The head lies inside the body (the Pokeball case): nothing extra to draw. */
  function headInsideBody(b: Bot): boolean {
    const ch = b.profile.char;
    const dy = Math.abs(headCenter(b).y - b.pos.y);
    return ch.headRadius <= ch.radius * 1.05 && dy + ch.headRadius <= (ch.height / 2) * 1.05;
  }

  /** The bot under the ray (and whether the head was hit), unless a brush is in front. */
  function trace(cam: Camera): { bot: Bot; head: boolean; legs: boolean; t: number } | null {
    const o = { x: 0, y: 0, z: 0 };
    const d = forward(cam);
    let best: { bot: Bot; head: boolean; legs: boolean; t: number } | null = null;
    for (const b of bots) {
      const ch = b.profile.char;
      let t: number | null;
      if (ch.shape === "Spheroid") t = rayEllipsoid(o, d, b.pos, ch.radius, ch.height / 2);
      else if (ch.shape === "Cuboid") {
        const e = { x: ch.radius, y: ch.height / 2, z: ch.radius };
        t = rayBox(o, d, sub(b.pos, e), { x: b.pos.x + e.x, y: b.pos.y + e.y, z: b.pos.z + e.z });
      } else if (ch.shape === "Humanoid") t = rayCylinder(o, d, b.pos, ch.radius, height(b) / 2);
      else t = rayCapsule(o, d, b.pos, ch.radius, height(b) / 2); // Cylindrical (and anything unknown): a capsule
      let head = false;
      let legs = false;
      if (ch.shape === "Humanoid" && t !== null) {
        // the lower 45% of the standing body are the legs
        const y = o.y + t * d.y - (b.pos.y - height(b) / 2);
        legs = y < ch.height * 0.45 - (ch.height - height(b));
      }
      if (ch.head && ch.headRadius > 0.5) {
        const hc = headCenter(b);
        const th = rayEllipsoid(o, d, hc, ch.headRadius, ch.headRadius);
        if (th !== null && (t === null || th < t)) {
          t = th;
          head = true;
          legs = false;
        }
      }
      if (t !== null && t <= w.range && (!best || t < best.t)) best = { bot: b, head, legs, t };
    }
    if (!best) return null;
    for (const br of shotBlockers) {
      const tb = rayBrush(o, d, br);
      if (tb !== null && tb < best.t) return null;
    }
    return best;
  }

  function shoot(t: number, cam: Camera): number {
    shots++;
    const hit = trace(cam);
    if (!hit) {
      if (!w.auto) blameMiss(cam); // a beam off target is not a miss: tracking trials count kills in time
      return -1;
    }
    const part = hit.head && w.headshot ? w.headMult : hit.legs ? (w.legMult ?? 1) * (w.bodyMult ?? 1) : (w.bodyMult ?? 1);
    if (part <= 0) {
      if (hit.bot.trial && !w.auto) hit.bot.trial.missed = true;
      return -1; // only headshots count: a body hit is a miss
    }
    hits++;
    const b = hit.bot;
    const ch = b.profile.char;
    const dmg = w.damage * w.shots * part;
    const invincible = m.invincibleBots || ch.invincible;
    const dealt = invincible ? dmg : Math.min(dmg, Math.max(0, b.hp));
    damage += dealt;
    b.dmgTaken += dmg;
    b.lastHit = t;
    (ch.moves ?? []).forEach((mv, i) => {
      if (mv.react && Math.random() >= mv.reactIgnore && b.moves[i].pending === Infinity) b.moves[i].pending = t + rand(125, 250) / ts;
    });
    const d = b.dodge;
    if (d && d.react && t >= b.reactReady && b.dmgTaken >= d.reactThreshold && Math.random() >= d.reactIgnore) {
      b.reactAt = t + (rand(d.reactDelay[0], Math.max(d.reactDelay[0], d.reactDelay[1])) * 1000) / ts;
      b.reactReady = t + (d.reactCooldown * 1000) / ts;
      b.dmgTaken = 0;
    }
    if (!invincible) {
      b.hp -= dmg;
      if (b.hp <= 1e-6) {
        kills++;
        remove(b, t, true);
      }
    }
    b.live.hp = ch.health > 0 ? Math.max(0, b.hp / ch.health) : 1;
    return b.live.rec.id;
  }

  const fireGap = (w.between * 1000) / ts;

  const refill = Math.max(0, m.timeRefill ?? 0); // s per kill
  const extraMs = () => (kills * refill * 1000) / ts; // game seconds on the timer

  /**
   * The run's score under KovaaK's rules for this scenario, as its .sce writes them, checked
   * against the owner's KovaaK's stats files (FPSAimTrainer/stats/*.csv):
   *   kills × ScorePerKill + hits × ScorePerHit + damage × ScorePerDamage
   *   + time left × ScorePerTime ("Flicker Plaza ... Dash Master": 1000 s − the time to clear)
   *   − misses × ScoreLossPerMiss, then × accuracy (ScoreMultAccuracy) and
   *   × damage done / damage possible (ScoreMultDamageEfficiency).
   * The player's own movement (ScorePerDistance up to MaxDistanceTraveledScore, the MBS
   * strafe bonus up to MaxMBSScore) can't happen in Lakaim: it is left out and reported.
   */
  function kovaaks(): { score: number; exact: boolean; notes: string[]; movementMax: number; kills: number; hits: number; shots: number; damage: number } {
    const notes: string[] = [];
    const sec = (elapsed / 1000) * ts; // game time
    const left = Math.max(0, m.timelimit + kills * refill - sec);
    let s = kills * sc.perKill + hits * (sc.perHit ?? 0) + damage * sc.perDamage + left * sc.perTime - (shots - hits) * (sc.lossPerMiss ?? 0);
    if (sc.multAccuracy) s *= shots ? hits / shots : 0;
    if (sc.multDamageEff) {
      const possible = shots * w.damage * w.shots;
      s *= possible > 0 ? Math.min(1, damage / possible) : 0;
    }
    let exact = true;
    let movementMax = 0;
    if ((sc.perDistance ?? 0) > 0) {
      movementMax += sc.maxDistance && sc.maxDistance > 0 ? sc.maxDistance : 0;
      notes.push("distance");
      exact = false;
    }
    if (sc.mbs) {
      movementMax += sc.maxMbs ?? 0;
      notes.push("mbs");
      exact = false;
    }
    if (sc.multKillEff) {
      notes.push("kill-efficiency");
      exact = false;
    }
    if ((sc.lossPerReload ?? 0) > 0) {
      notes.push("reload");
      exact = false;
    }
    if ((sc.lossPerDamageTaken ?? 0) > 0) {
      notes.push("damage-taken");
      exact = false;
    }
    if (spec.origin?.tweak) {
      notes.push("variant");
      exact = false;
    }
    // Lakaim caps a run at 5 min (or a coach variant changed it): comparable only if the run
    // ended the way KovaaK's would have (the bots ran out of lives) or the timers match
    if (durationMs > limReal || (durationMs < limReal && !ended)) {
      notes.push("duration");
      exact = false;
    }
    return { score: Math.round(s * 1000) / 1000, exact, notes, movementMax, kills, hits, shots, damage: Math.round(damage * 1000) / 1000 };
  }

  function score(): number {
    return kovaaks().score;
  }

  // ----- drawing

  function draw(ctx: CanvasRenderingContext2D, a: Appearance, cam: Camera, W: number, H: number, fov: number, dpr: number, live: boolean) {
    ctx.fillStyle = a.bgColor;
    ctx.fillRect(0, 0, W, H);
    type Item = { depth: number; draw: () => void };
    const items: Item[] = [];
    const light = { x: 0.3, y: 0.8, z: -0.5 };
    const ll = len(light);
    for (const br of brushes) {
      for (const f of br.faces) {
        if (dot(f.n, f.c) >= 0) continue; // facing away (the eye is at the origin)
        // a Lakaim scene's floors and platform tops are under everything that stands on them
        const depth = m.lakaim && f.n.y > 0.7 ? 1e9 + len(f.c) : len(f.c);
        items.push({
          depth,
          draw: () => {
            const pts = projectPoly(f.pts, cam, W, H, fov);
            if (pts.length < 3) return;
            const base =
              f.color >= 0
                ? rgb(f.color)
                : f.n.y > 0.7
                  ? a.floorColor ?? shade(a.bgColor2, 0.22)
                  : f.n.y < -0.7
                    ? a.ceilColor ?? shade(a.bgColor, 1.15)
                    : a.sideColor ?? a.bgColor;
            const k = 0.72 + 0.28 * Math.abs(dot(f.n, light) / ll);
            ctx.fillStyle = shade(base, k);
            ctx.beginPath();
            pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
            ctx.closePath();
            ctx.fill();
            if (f.grid.length && a.background !== "liso") {
              ctx.strokeStyle = withAlpha(a.bgColor2, 0.12);
              ctx.lineWidth = 1;
              ctx.beginPath();
              for (const [p, q] of f.grid) {
                const s = projectSeg(p, q, cam, W, H, fov);
                if (s) {
                  ctx.moveTo(s[0], s[1]);
                  ctx.lineTo(s[2], s[3]);
                }
              }
              ctx.stroke();
            }
            ctx.strokeStyle = withAlpha(a.bgColor2, 0.35);
            ctx.lineWidth = 1.5 * dpr;
            ctx.beginPath();
            pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
            ctx.closePath();
            ctx.stroke();
          },
        });
      }
    }
    if (live) {
      const under = trace(cam)?.bot ?? null;
      for (const b of bots) {
        items.push({ depth: len(b.pos) - visualRadius(b), draw: () => drawBot(ctx, a, b, cam, W, H, fov, dpr, b === under) });
      }
    }
    items.sort((p, q) => q.depth - p.depth);
    for (const it of items) it.draw();
  }

  /**
   * A Valorant-like agent seen from the front: legs, torso, arms with the rifle, neck and
   * head, as flat parts facing the player (a billboard), with the enemy highlight around
   * the silhouette when the scene has one. The hitbox stays simple (head sphere, body
   * cylinder, legs = its lower 45%): the drawing only has to sit on it.
   */
  function drawHumanoid(ctx: CanvasRenderingContext2D, a: Appearance, b: Bot, cam: Camera, W: number, H: number, fov: number, dpr: number, color: string) {
    const ch = b.profile.char;
    const Hs = ch.height; // standing body height
    const h = height(b);
    const R = ch.radius;
    const feet = b.pos.y - h / 2;
    const hl = Math.hypot(b.pos.x, b.pos.z) || 1;
    const rt = { x: b.pos.z / hl, z: -b.pos.x / hl }; // the player's right, across the bot
    const P = (u: number, v: number): Vec3 => ({ x: b.pos.x + rt.x * u, y: feet + v, z: b.pos.z + rt.z * u });
    // the crouch takes height out of the legs
    const hip = Math.max(0.16 * Hs, 0.47 * Hs - (Hs - h));
    const sh = h - 0.08 * Hs; // shoulders
    const quads: { pts: Vec3[]; k: number }[] = [
      { pts: [P(-0.85 * R, 0), P(-0.15 * R, 0), P(-0.05 * R, hip), P(-0.8 * R, hip)], k: 0.72 }, // left leg
      { pts: [P(0.15 * R, 0), P(0.85 * R, 0), P(0.8 * R, hip), P(0.05 * R, hip)], k: 0.72 },
      { pts: [P(-0.82 * R, hip - 4), P(0.82 * R, hip - 4), P(1.05 * R, sh), P(-1.05 * R, sh)], k: 1 }, // torso
      { pts: [P(-1.05 * R, sh), P(-0.78 * R, sh), P(-0.35 * R, sh - 0.33 * Hs), P(-0.62 * R, sh - 0.36 * Hs)], k: 0.85 },
      { pts: [P(0.78 * R, sh), P(1.05 * R, sh), P(0.62 * R, sh - 0.36 * Hs), P(0.35 * R, sh - 0.33 * Hs)], k: 0.85 },
      { pts: [P(-0.28 * R, sh - 2), P(0.28 * R, sh - 2), P(0.24 * R, h + 2), P(-0.24 * R, h + 2)], k: 0.9 }, // neck
    ];
    const gun = [P(-0.7 * R, sh - 0.36 * Hs), P(1.5 * R, sh - 0.31 * Hs), P(1.5 * R, sh - 0.36 * Hs), P(-0.7 * R, sh - 0.41 * Hs)];
    const polys = quads.map((q) => ({ pts: projectPoly(q.pts, cam, W, H, fov), k: q.k }));
    const hc = project(headCenter(b), cam, W, H, fov);
    const hr = hc ? Math.max((ch.headRadius * hc.focal) / hc.depth, 0.75) : 0;
    const path = (pts: number[][]) => {
      ctx.beginPath();
      pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
      ctx.closePath();
    };
    if (m.outline) {
      // the highlight: a stroke under the fill, so only its outer half shows
      ctx.strokeStyle = m.outline;
      ctx.lineWidth = 3 * dpr;
      ctx.lineJoin = "round";
      for (const q of polys) if (q.pts.length >= 3) (path(q.pts), ctx.stroke());
      if (hc) {
        ctx.beginPath();
        ctx.arc(hc.sx, hc.sy, hr, 0, Math.PI * 2);
        ctx.stroke();
      }
    }
    for (const q of polys) {
      if (q.pts.length < 3) continue;
      ctx.fillStyle = shade(color, q.k);
      path(q.pts);
      ctx.fill();
    }
    const g = projectPoly(gun, cam, W, H, fov);
    if (g.length >= 3) {
      ctx.fillStyle = shade(a.bgColor, 0.45);
      path(g);
      ctx.fill();
    }
    if (hc) {
      const base = lighten(color, 0.15);
      const gr = ctx.createRadialGradient(hc.sx - hr * 0.35, hc.sy - hr * 0.35, hr * 0.1, hc.sx, hc.sy, hr);
      gr.addColorStop(0, lighten(base, a.targetStyle === "plano" ? 0 : 0.4));
      gr.addColorStop(1, base);
      ctx.fillStyle = gr;
      ctx.beginPath();
      ctx.arc(hc.sx, hc.sy, hr, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  /** A pill (Cylindrical in the .sce, KovaaK's default bot): the outline of two end spheres
   *  joined by their tangents, shaded across like a cylinder. */
  function drawCapsule(ctx: CanvasRenderingContext2D, a: Appearance, b: Bot, cam: Camera, W: number, H: number, fov: number, color: string) {
    const ch = b.profile.char;
    const r = ch.radius;
    const k = Math.max(0, height(b) / 2 - r);
    const top = project({ ...b.pos, y: b.pos.y + k }, cam, W, H, fov);
    const bot = project({ ...b.pos, y: b.pos.y - k }, cam, W, H, fov);
    if (!top || !bot) return;
    const rt = Math.max((r * top.focal) / top.depth, 0.75);
    const rb = Math.max((r * bot.focal) / bot.depth, 0.75);
    let ax = top.sx - bot.sx;
    let ay = top.sy - bot.sy;
    const l = Math.hypot(ax, ay);
    if (l < 1e-6) {
      ax = 0;
      ay = -1;
    } else {
      ax /= l;
      ay /= l;
    }
    const px = -ay; // across the pill, on screen
    const py = ax;
    const ang = Math.atan2(py, px);
    const g = ctx.createLinearGradient(bot.sx - px * rb, bot.sy - py * rb, bot.sx + px * rb, bot.sy + py * rb);
    const flat = a.targetStyle === "plano";
    g.addColorStop(0, flat ? color : shade(color, 0.8));
    g.addColorStop(0.38, flat ? color : lighten(color, 0.35));
    g.addColorStop(1, flat ? color : shade(color, 0.7));
    ctx.fillStyle = g;
    ctx.beginPath();
    // the far (top) cap from one side to the other, then the near (bottom) cap back
    ctx.arc(top.sx, top.sy, rt, ang, ang + Math.PI, true);
    ctx.arc(bot.sx, bot.sy, rb, ang + Math.PI, ang, true);
    ctx.closePath();
    ctx.fill();
  }

  function drawBot(ctx: CanvasRenderingContext2D, a: Appearance, b: Bot, cam: Camera, W: number, H: number, fov: number, dpr: number, on: boolean) {
    const ch = b.profile.char;
    const pc = project(b.pos, cam, W, H, fov);
    if (!pc) return;
    const color = on && spec.interaction !== "click" ? a.onTargetColor : a.targetColor;
    const scale = pc.focal / pc.depth;
    const rx = ch.radius * scale;
    if (ch.shape === "Humanoid") {
      drawHumanoid(ctx, a, b, cam, W, H, fov, dpr, color);
    } else if (ch.shape === "Spheroid") {
      const ry = (ch.height / 2) * scale;
      const g = ctx.createRadialGradient(pc.sx - rx * 0.35, pc.sy - ry * 0.35, Math.min(rx, ry) * 0.1, pc.sx, pc.sy, Math.max(rx, ry));
      g.addColorStop(0, lighten(color, a.targetStyle === "plano" ? 0 : 0.45));
      g.addColorStop(1, color);
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.ellipse(pc.sx, pc.sy, Math.max(rx, 0.75), Math.max(ry, 0.75), 0, 0, Math.PI * 2);
      ctx.fill();
    } else if (ch.shape !== "Cuboid") {
      drawCapsule(ctx, a, b, cam, W, H, fov, color);
    } else {
      const top = project({ ...b.pos, y: b.pos.y + ch.height / 2 }, cam, W, H, fov);
      const bot = project({ ...b.pos, y: b.pos.y - ch.height / 2 }, cam, W, H, fov);
      if (top && bot) {
        const ax = top.sx - bot.sx;
        const ay = top.sy - bot.sy;
        const l = Math.hypot(ax, ay) || 1;
        const px = (-ay / l) * Math.max(rx, 0.75);
        const py = (ax / l) * Math.max(rx, 0.75);
        const g = ctx.createLinearGradient(pc.sx - px, pc.sy - py, pc.sx + px, pc.sy + py);
        g.addColorStop(0, lighten(color, 0.3));
        g.addColorStop(1, color);
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.moveTo(bot.sx - px, bot.sy - py);
        ctx.lineTo(top.sx - px, top.sy - py);
        ctx.lineTo(top.sx + px, top.sy + py);
        ctx.lineTo(bot.sx + px, bot.sy + py);
        ctx.closePath();
        ctx.fill();
      }
    }
    if (ch.head && ch.headRadius > 0.5 && !headInsideBody(b) && ch.shape !== "Humanoid") {
      const hc = project(headCenter(b), cam, W, H, fov);
      if (hc) {
        const hr = Math.max((ch.headRadius * hc.focal) / hc.depth, 0.75);
        // the head shaded like a sphere, slightly lighter than the body
        const base = lighten(color, 0.2);
        const g = ctx.createRadialGradient(hc.sx - hr * 0.35, hc.sy - hr * 0.35, hr * 0.1, hc.sx, hc.sy, hr);
        g.addColorStop(0, lighten(base, a.targetStyle === "plano" ? 0 : 0.45));
        g.addColorStop(1, base);
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(hc.sx, hc.sy, hr, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    const hp = b.live.hp ?? 1;
    if (a.showHp && hp < 1 && !m.invincibleBots && !ch.invincible) {
      const wbar = Math.max(24 * dpr, rx * 2);
      const y = pc.sy - Math.max(rx, (ch.height / 2) * scale) - 8 * dpr;
      ctx.fillStyle = withAlpha("#000000", 0.5);
      ctx.fillRect(pc.sx - wbar / 2, y, wbar, 4 * dpr);
      ctx.fillStyle = withAlpha("#ffffff", 0.9);
      ctx.fillRect(pc.sx - wbar / 2, y, wbar * hp, 4 * dpr);
    }
  }

  return {
    id: spec.id,
    title: spec.name,
    // TimeRefilledByKill: each kill adds to the timer
    get durationMs() {
      return durationMs + extraMs();
    },
    kovaaks,
    interaction: spec.interaction,
    spec,
    targets: () => bots.map((b) => b.live),
    start(t) {
      last = t;
      m.slots.forEach((_, i) => spawn(i, t));
    },
    update(t, cam, holding): FrameEvents {
      viewCam = { yaw: cam.yaw, pitch: cam.pitch };
      const dtMs = t - last;
      if (dtMs <= 0) return { kills: [], onTarget: false };
      last = t;
      elapsed = t;
      const done: number[] = [];
      // automatic weapon: shoots while the button is held, at its rate
      if (w.auto && holding) {
        if (!holdingNow) nextShot = Math.max(nextShot, t);
        while (nextShot <= t) {
          const before = kills;
          const id = shoot(nextShot, cam);
          if (kills > before && id >= 0) done.push(id);
          nextShot += fireGap;
        }
      }
      holdingNow = holding;
      // Bots move in small steps: one long frame (alt-tab, fullscreen, a screenshot, a GC
      // pause) moved them by speed x the whole stall in one go, straight through the walls,
      // and a bot outside the room is never seen again ("Floating Heads Timing 400%": after
      // a 1 s stall two of the six heads were out of the map for good). A stall longer than
      // MAX_STALL_MS freezes the bots for the rest of it, like a game that hitches.
      const simMs = Math.min(dtMs, MAX_STALL_MS);
      const steps = Math.max(1, Math.ceil(simMs / SUB_STEP_MS));
      const dt = (simMs / steps / 1000) * ts;
      for (let k = 1; k <= steps; k++) {
        const tk = t - simMs + (simMs * k) / steps;
        for (const b of [...bots]) {
          // too slow on this one: a failed trial (the bot stays)
          if (ad && b.trial && !b.trial.closed && tk - b.trial.spawn > ad.trialTimeoutMs) closeTrial(b, tk, false);
          if (tk >= b.dieAt) {
            remove(b, tk, false); // self destruct: gone without a kill
            continue;
          }
          if (abilities(b, tk)) {
            remove(b, tk, false); // its own ability used up its health
            continue;
          }
          stepBot(b, tk, dt);
          if (b.pos.y < killBelow || Math.abs(b.pos.x) > far || Math.abs(b.pos.z) > far || outside(b)) {
            remove(b, tk, false); // out of the world (Unreal's KillZ): gone, and its slot respawns
            continue;
          }
          record(b, tk, false);
        }
      }
      slots.forEach((st, i) => {
        if (st.respawnAt !== null && t >= st.respawnAt && !st.done) {
          st.respawnAt = null;
          spawn(i, t);
        }
      });
      if (slots.length && slots.every((s) => s.done) && !bots.length) ended = true;
      return { kills: done, onTarget: trace(cam) !== null };
    },
    fire(t, cam) {
      if (w.auto) {
        // the press starts the automatic fire (update keeps it going)
        if (nextShot <= t) {
          nextShot = t;
          const id = shoot(t, cam);
          nextShot = t + fireGap;
          holdingNow = true;
          return id;
        }
        return -1;
      }
      if (t < nextShot) return -1; // the weapon is not ready (fire rate)
      nextShot = t + fireGap;
      return shoot(t, cam);
    },
    hud() {
      const acc = shots ? Math.round((hits / shots) * 100) : 0;
      const parts = [`${acc}% accuracy`];
      if (sc.perKill || kills) parts.push(`${kills} kills`);
      if (sc.perDamage) parts.push(`${Math.round(damage)} dmg`);
      return { score: score().toFixed(score() >= 100 ? 0 : 1), detail: parts.join(" · ") };
    },
    finish(t) {
      for (const b of bots) {
        if (b.live.rec.end_ms === null) b.live.rec.end_ms = t;
        record(b, t, true);
      }
    },
    records: () => all,
    path: () => path,
    trace: () => adaptTrace,
    draw,
    over: () => ended,
    // for scripts/sce-debug.ts: what a ray at `cam` meets, walls ignored, and the wall in front
    /** research hook (scripts/humanbot): where a player should aim on each bot,
     *  the radius of that part, and whether a wall hides it from the camera */
    aimPoints() {
      const o = { x: 0, y: 0, z: 0 };
      // an invincible helper next to killable bots (Eclipse Flick's blocker) is not a target
      const killable = bots.filter((b) => m.invincibleBots || !b.profile.char.invincible);
      return (killable.length ? killable : bots).map((b) => {
        const ch = b.profile.char;
        const headPays = ch.head && ch.headRadius > 0.5 && w.headshot && (w.bodyMult === 0 || w.headMult > (w.bodyMult ?? 1));
        const p = headPays ? headCenter(b) : b.pos;
        const r = headPays ? ch.headRadius : Math.min(ch.radius, height(b) / 2);
        const dist = Math.hypot(p.x, p.y, p.z) || 1;
        const d = { x: p.x / dist, y: p.y / dist, z: p.z / dist };
        const hidden = shotBlockers.some((br) => {
          const t = rayBrush(o, d, br);
          return t !== null && t < dist - r;
        });
        return { id: b.live.rec.id, pos: { x: p.x, y: p.y, z: p.z }, r, hidden };
      });
    },
    inspect(cam: Camera) {
      const o = { x: 0, y: 0, z: 0 };
      const d = forward(cam);
      const saved = shotBlockers.splice(0);
      const raw = trace(cam);
      shotBlockers.push(...saved);
      const walls = shotBlockers.map((b) => rayBrush(o, d, b)).filter((t): t is number => t !== null);
      return {
        bots: bots.map((b) => ({ id: b.live.rec.id, hp: b.hp, pos: b.pos, char: b.profile.char.name, shape: b.profile.char.shape, r: b.profile.char.radius, h: b.profile.char.height })),
        rawHit: raw ? { t: raw.t, head: raw.head } : null,
        wall: walls.length ? Math.min(...walls) : null,
        slots: slots.map((s) => ({ ...s })),
      };
    },
  } as Scenario;
}

function shade(c: string, k: number): string {
  const m = /^#?([0-9a-f]{6})$/i.exec(c.trim());
  if (!m) return c;
  const n = parseInt(m[1], 16);
  const f = (v: number) => Math.max(0, Math.min(255, Math.round(v * k)));
  return `rgb(${f((n >> 16) & 255)},${f((n >> 8) & 255)},${f(n & 255)})`;
}
