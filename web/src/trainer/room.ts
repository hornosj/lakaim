// A sala: uma caixa em volta da área dos alvos (parede da frente, chão, teto e
// laterais), para o jogador saber onde estão as paredes ao girar a câmera.
// O tamanho sai da área de spawn do cenário (spec.box), com uma folga.

import { type Appearance, withAlpha } from "./appearance";
import { type Camera, type Vec3, WALL_Z, projectPoly, projectSeg, wallPoint } from "./world";

export interface Room {
  x: number; // meia largura da parede da frente
  floor: number; // y do chão (negativo)
  ceil: number; // y do teto
  back: number; // z da parede de trás (atrás da câmera)
}

const MARGIN = 4; // folga em volta da área dos alvos (a parede fica a 20)

export function roomFor(box: { yaw: number; pitch: number } | null | undefined): Room {
  const b = box ?? { yaw: 55, pitch: 20 };
  const corner = wallPoint(b.yaw, b.pitch);
  const half = Math.max(12, corner.x + MARGIN);
  const tall = Math.max(8, corner.y + MARGIN);
  return { x: half, floor: -tall, ceil: tall, back: -WALL_Z * 0.6 };
}

type Seg = [Vec3, Vec3];
type Face = { pts: Vec3[]; fill: string | null; grid: Seg[] };

const STEP = 2;

/** A mesma cor um pouco mais escura (as laterais recebem menos luz que a frente). */
function shade(c: string, k: number): string {
  const m = /^#?([0-9a-f]{6})$/i.exec(c.trim());
  const n = m ? parseInt(m[1], 16) : 0xffffff;
  const f = (v: number) => Math.round(v * k);
  return `rgb(${f((n >> 16) & 255)},${f((n >> 8) & 255)},${f(n & 255)})`;
}

function range(lo: number, hi: number): number[] {
  const out: number[] = [];
  for (let v = Math.ceil(lo / STEP) * STEP; v <= hi + 1e-9; v += STEP) out.push(v);
  return out;
}

function faces(r: Room, a: Appearance): Face[] {
  const Z = WALL_Z;
  const B = r.back;
  const front: Face = {
    // a parede da frente usa a cor do fundo, já pintada
    pts: [
      { x: -r.x, y: r.floor, z: Z },
      { x: r.x, y: r.floor, z: Z },
      { x: r.x, y: r.ceil, z: Z },
      { x: -r.x, y: r.ceil, z: Z },
    ],
    fill: null,
    grid: [
      ...range(-r.x, r.x).map((x): Seg => [{ x, y: r.floor, z: Z }, { x, y: r.ceil, z: Z }]),
      ...range(r.floor, r.ceil).map((y): Seg => [{ x: -r.x, y, z: Z }, { x: r.x, y, z: Z }]),
    ],
  };
  const floor: Face = {
    pts: [
      { x: -r.x, y: r.floor, z: B },
      { x: r.x, y: r.floor, z: B },
      { x: r.x, y: r.floor, z: Z },
      { x: -r.x, y: r.floor, z: Z },
    ],
    fill: a.floorColor ?? withAlpha("#000000", 0.32),
    grid: [
      ...range(-r.x, r.x).map((x): Seg => [{ x, y: r.floor, z: B }, { x, y: r.floor, z: Z }]),
      ...range(B, Z).map((z): Seg => [{ x: -r.x, y: r.floor, z }, { x: r.x, y: r.floor, z }]),
    ],
  };
  const ceil: Face = {
    pts: [
      { x: -r.x, y: r.ceil, z: B },
      { x: r.x, y: r.ceil, z: B },
      { x: r.x, y: r.ceil, z: Z },
      { x: -r.x, y: r.ceil, z: Z },
    ],
    fill: a.ceilColor ?? withAlpha("#ffffff", 0.035),
    grid: range(B, Z).map((z): Seg => [{ x: -r.x, y: r.ceil, z }, { x: r.x, y: r.ceil, z }]),
  };
  const sides = [-1, 1].map(
    (s): Face => ({
      pts: [
        { x: s * r.x, y: r.floor, z: B },
        { x: s * r.x, y: r.floor, z: Z },
        { x: s * r.x, y: r.ceil, z: Z },
        { x: s * r.x, y: r.ceil, z: B },
      ],
      fill: a.sideColor ? shade(a.sideColor, 0.88) : withAlpha(a.bgColor2, 0.06),
      grid: [
        ...range(B, Z).map((z): Seg => [{ x: s * r.x, y: r.floor, z }, { x: s * r.x, y: r.ceil, z }]),
        ...range(r.floor, r.ceil).map((y): Seg => [{ x: s * r.x, y, z: B }, { x: s * r.x, y, z: Z }]),
      ],
    }),
  );
  return [front, floor, ceil, ...sides];
}

/** Fundo + sala (ou só a parede com grade, se a sala estiver desligada). */
export function drawScene(
  ctx: CanvasRenderingContext2D,
  a: Appearance,
  cam: Camera,
  w: number,
  h: number,
  fov: number,
  room: Room,
  dpr: number,
) {
  if (a.background === "ceu") {
    const g = ctx.createLinearGradient(0, 0, 0, h);
    g.addColorStop(0, a.bgColor);
    g.addColorStop(1, a.bgColor2);
    ctx.fillStyle = g;
  } else {
    ctx.fillStyle = a.bgColor;
  }
  ctx.fillRect(0, 0, w, h);

  const all = faces(room, a);
  const fs = a.room ? all : all.slice(0, 1);

  for (const f of fs) {
    if (!f.fill) continue;
    const pts = projectPoly(f.pts, cam, w, h, fov);
    if (pts.length < 3) continue;
    ctx.fillStyle = f.fill;
    ctx.beginPath();
    pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
    ctx.closePath();
    ctx.fill();
  }

  if (a.background === "grade") {
    ctx.strokeStyle = withAlpha(a.bgColor2, 0.14);
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (const f of fs) {
      for (const [p, q] of f.grid) {
        const s = projectSeg(p, q, cam, w, h, fov);
        if (s) {
          ctx.moveTo(s[0], s[1]);
          ctx.lineTo(s[2], s[3]);
        }
      }
    }
    ctx.stroke();
  } else if (a.background === "pontos") {
    ctx.fillStyle = withAlpha(a.bgColor2, 0.9);
    for (const x of range(-room.x, room.x)) {
      for (const y of range(room.floor, room.ceil)) {
        const s = projectSeg({ x, y, z: WALL_Z }, { x, y, z: WALL_Z }, cam, w, h, fov);
        if (s) ctx.fillRect(s[0] - 1, s[1] - 1, 2, 2);
      }
    }
  }

  if (a.room) {
    // as quinas da sala: é o que orienta
    ctx.strokeStyle = withAlpha(a.bgColor2, 0.55);
    ctx.lineWidth = 2 * dpr;
    ctx.beginPath();
    for (const f of fs) {
      for (let i = 0; i < f.pts.length; i++) {
        const s = projectSeg(f.pts[i], f.pts[(i + 1) % f.pts.length], cam, w, h, fov);
        if (s) {
          ctx.moveTo(s[0], s[1]);
          ctx.lineTo(s[2], s[3]);
        }
      }
    }
    ctx.stroke();
  }
}
