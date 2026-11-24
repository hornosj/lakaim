// Geometria do mundo: câmera na origem, alvos numa parede em z = WALL_Z.
// yaw positivo = direita, pitch positivo = cima.

export const WALL_Z = 20;
const D2R = Math.PI / 180;
const R2D = 180 / Math.PI;

export interface Vec3 {
  x: number;
  y: number;
  z: number;
}

export interface Camera {
  yaw: number; // graus
  pitch: number; // graus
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

/** Ponto do mundo na tela. null se estiver atrás (ou rente) da câmera. */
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

/** Separação angular (graus) entre a mira e o centro do ponto. */
export function angularSep(c: Camera, p: Vec3): number {
  const f = forward(c);
  const n = Math.hypot(p.x, p.y, p.z);
  const cos = Math.min(1, Math.max(-1, dot(f, p) / n));
  return Math.acos(cos) * R2D;
}

/** Raio angular (graus) de uma esfera de raio r no ponto p. */
export function angularRadius(p: Vec3, r: number): number {
  return Math.asin(Math.min(1, r / Math.hypot(p.x, p.y, p.z))) * R2D;
}

export function isOnTarget(c: Camera, p: Vec3, r: number): boolean {
  return angularSep(c, p) <= angularRadius(p, r);
}

/** Ponto na parede que fica na direção (yaw, pitch). */
export function wallPoint(yaw: number, pitch: number): Vec3 {
  const x = WALL_Z * Math.tan(yaw * D2R);
  const y = Math.hypot(x, WALL_Z) * Math.tan(pitch * D2R);
  return { x, y, z: WALL_Z };
}

/** Raio de esfera que dá `deg` graus de raio angular na distância de p. */
export function radiusForAngle(p: Vec3, deg: number): number {
  return Math.hypot(p.x, p.y, p.z) * Math.sin(deg * D2R);
}
