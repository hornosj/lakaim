// World geometry: camera at the origin, targets on a wall at z = WALL_Z.
// positive yaw = right, positive pitch = up.

export const WALL_Z = 20;
const D2R = Math.PI / 180;
const R2D = 180 / Math.PI;

export interface Vec3 {
  x: number;
  y: number;
  z: number;
}

export interface Camera {
  yaw: number; // degrees
  pitch: number; // degrees
}

export function forward(c: Camera): Vec3 {
  const ps = c.yaw * D2R;
  const th = c.pitch * D2R;
  return { x: Math.sin(ps) * Math.cos(th), y: Math.sin(th), z: Math.cos(ps) * Math.cos(th) };
}

function basis(c: Camera) {
  const ps = c.yaw * D2R;
  const th = c.pitch * D2R;
  const f = forward(c);
  const r = { x: Math.cos(ps), y: 0, z: -Math.sin(ps) };
  const u = { x: -Math.sin(ps) * Math.sin(th), y: Math.cos(th), z: -Math.cos(ps) * Math.sin(th) };
  return { f, r, u };
}

const dot = (a: Vec3, b: Vec3) => a.x * b.x + a.y * b.y + a.z * b.z;

/** World point on screen. null if it is behind (or level with) the camera. */
export function project(
  p: Vec3,
  c: Camera,
  w: number,
  h: number,
  fovH: number,
): { sx: number; sy: number; depth: number; focal: number } | null {
  const { f, r, u } = basis(c);
  const cz = dot(p, f);
  if (cz <= 0.1) return null;
  const focal = w / 2 / Math.tan((fovH * D2R) / 2);
  return { sx: w / 2 + (focal * dot(p, r)) / cz, sy: h / 2 - (focal * dot(p, u)) / cz, depth: cz, focal };
}

/** Angular separation (degrees) between the crosshair and the point's center. */
export function angularSep(c: Camera, p: Vec3): number {
  const f = forward(c);
  const n = Math.hypot(p.x, p.y, p.z);
  const cos = Math.min(1, Math.max(-1, dot(f, p) / n));
  return Math.acos(cos) * R2D;
}

/** Angular radius (degrees) of a sphere of radius r at point p. */
export function angularRadius(p: Vec3, r: number): number {
  return Math.asin(Math.min(1, r / Math.hypot(p.x, p.y, p.z))) * R2D;
}

export function isOnTarget(c: Camera, p: Vec3, r: number): boolean {
  return angularSep(c, p) <= angularRadius(p, r);
}

/** Point on the wall in the direction (yaw, pitch). */
export function wallPoint(yaw: number, pitch: number): Vec3 {
  const x = WALL_Z * Math.tan(yaw * D2R);
  const y = Math.hypot(x, WALL_Z) * Math.tan(pitch * D2R);
  return { x, y, z: WALL_Z };
}

/** Sphere radius that gives `deg` degrees of angular radius at p's distance. */
export function radiusForAngle(p: Vec3, deg: number): number {
  return Math.hypot(p.x, p.y, p.z) * Math.sin(deg * D2R);
}

// -------------------------------------------------------------- the room
// To draw polygons (floor, ceiling, walls) that pass behind the camera, each
// point goes to camera space (x right, y up, z forward), gets clipped against
// the near plane and only then is projected.

const NEAR = 0.05;

export function toCam(p: Vec3, c: Camera): Vec3 {
  const { f, r, u } = basis(c);
  return { x: dot(p, r), y: dot(p, u), z: dot(p, f) };
}

export function camToScreen(q: Vec3, w: number, h: number, fovH: number): [number, number] {
  const focal = w / 2 / Math.tan((fovH * D2R) / 2);
  return [w / 2 + (focal * q.x) / q.z, h / 2 - (focal * q.y) / q.z];
}

function cut(a: Vec3, b: Vec3): Vec3 {
  const t = (NEAR - a.z) / (b.z - a.z);
  return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t, z: NEAR };
}

/** World polygon -> screen points (clipped against the near plane). */
export function projectPoly(pts: Vec3[], c: Camera, w: number, h: number, fovH: number): [number, number][] {
  const q = pts.map((p) => toCam(p, c));
  const out: Vec3[] = [];
  for (let i = 0; i < q.length; i++) {
    const a = q[i];
    const b = q[(i + 1) % q.length];
    const ain = a.z >= NEAR;
    const bin = b.z >= NEAR;
    if (ain) out.push(a);
    if (ain !== bin) out.push(cut(a, b));
  }
  return out.map((p) => camToScreen(p, w, h, fovH));
}

/** World segment -> screen segment, or null if entirely behind the camera. */
export function projectSeg(
  a: Vec3,
  b: Vec3,
  c: Camera,
  w: number,
  h: number,
  fovH: number,
): [number, number, number, number] | null {
  let p = toCam(a, c);
  let q = toCam(b, c);
  if (p.z < NEAR && q.z < NEAR) return null;
  if (p.z < NEAR) p = cut(q, p);
  if (q.z < NEAR) q = cut(p, q);
  const [x1, y1] = camToScreen(p, w, h, fovH);
  const [x2, y2] = camToScreen(q, w, h, fovH);
  return [x1, y1, x2, y2];
}
