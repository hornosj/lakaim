// Trainer appearance: ready-made themes and fine-tuning.

import { crosshairImage } from "./kvk";
import { drawValCrosshair, type ValCrosshair } from "./valcrosshair";

export type Background = "grade" | "liso" | "ceu" | "pontos";
export type TargetStyle = "esfera" | "plano" | "anel" | "contorno";
export type CrosshairStyle = "cruz" | "ponto" | "circulo" | "cruz-ponto" | "imagem" | "valorant";

export interface Appearance {
  preset: string;
  background: Background;
  bgColor: string;
  bgColor2: string; // second color (gradient, grid, dots)
  targetStyle: TargetStyle;
  targetColor: string;
  onTargetColor: string; // target color with the crosshair on it (tracking and switching)
  crosshair: CrosshairStyle;
  crosshairColor: string;
  crosshairSize: number; // px
  showHp: boolean; // health ring on switching targets
  room: boolean; // the room (floor, ceiling and walls) around the target area
  // KovaaK's theme (KovaaK's tab): solid floor, ceiling and side colors
  kvkTheme?: string;
  floorColor?: string;
  ceilColor?: string;
  sideColor?: string;
  // "imagem" crosshair: a PNG from the pack, drawn at native size × scale
  crosshairImage?: string;
  crosshairScale?: number;
  // "valorant" crosshair: the player's own, from a profile code or from the game's settings file
  valorant?: ValCrosshair;
}

export const PRESETS: Record<string, Omit<Appearance, "preset"> & { label: string; hint: string }> = {
  lakaim: {
    label: "Lakaim",
    hint: "the default: gridded wall and orange target",
    background: "grade",
    bgColor: "#0b0e14",
    bgColor2: "#78a0dc",
    targetStyle: "esfera",
    targetColor: "#f0a23c",
    onTargetColor: "#7dffb0",
    crosshair: "cruz",
    crosshairColor: "#e8f0ff",
    crosshairSize: 7,
    showHp: true,
    room: true,
  },
  estatico: {
    label: "Plain static",
    hint: "plain background and flat target, no distractions",
    background: "liso",
    bgColor: "#3a3f47",
    bgColor2: "#3a3f47",
    targetStyle: "plano",
    targetColor: "#ff4d4d",
    onTargetColor: "#ff9b9b",
    crosshair: "ponto",
    crosshairColor: "#ffffff",
    crosshairSize: 3,
    showHp: false,
    room: true,
  },
  tracking: {
    label: "Tracking focus",
    hint: "the target lights up when the crosshair is on it; continuous feedback",
    background: "pontos",
    bgColor: "#05070c",
    bgColor2: "#2a3550",
    targetStyle: "anel",
    targetColor: "#3cc8f0",
    onTargetColor: "#f8ff6b",
    crosshair: "ponto",
    crosshairColor: "#ffffff",
    crosshairSize: 3,
    showHp: true,
    room: true,
  },
  contraste: {
    label: "High contrast",
    hint: "black, yellow and green: maximum readability",
    background: "liso",
    bgColor: "#000000",
    bgColor2: "#000000",
    targetStyle: "plano",
    targetColor: "#ffe600",
    onTargetColor: "#00ff6a",
    crosshair: "cruz-ponto",
    crosshairColor: "#00ff6a",
    crosshairSize: 8,
    showHp: true,
    room: true,
  },
  ceu: {
    label: "Sky",
    hint: "bright, like an open map",
    background: "ceu",
    bgColor: "#9fc7ee",
    bgColor2: "#e9f2fb",
    targetStyle: "esfera",
    targetColor: "#d6283c",
    onTargetColor: "#ff8a1f",
    crosshair: "cruz",
    crosshairColor: "#101010",
    crosshairSize: 7,
    showHp: true,
    room: true,
  },
};

export function preset(id: string): Appearance {
  const { label: _l, hint: _h, ...p } = PRESETS[id] ?? PRESETS.lakaim;
  return { preset: id, ...p };
}

export const DEFAULT_APPEARANCE = preset("lakaim");

// -------------------------------------------------------------- drawing

export function drawBackground(
  ctx: CanvasRenderingContext2D,
  a: Appearance,
  w: number,
  h: number,
  gridLines: (draw: (x1: number, y1: number, x2: number, y2: number) => void) => void,
  wallDots: (draw: (x: number, y: number) => void) => void,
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
  if (a.background === "grade") {
    ctx.strokeStyle = withAlpha(a.bgColor2, 0.14);
    ctx.lineWidth = 1;
    ctx.beginPath();
    gridLines((x1, y1, x2, y2) => {
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
    });
    ctx.stroke();
  } else if (a.background === "pontos") {
    ctx.fillStyle = withAlpha(a.bgColor2, 0.9);
    wallDots((x, y) => ctx.fillRect(x - 1, y - 1, 2, 2));
  }
}

export function drawTarget(
  ctx: CanvasRenderingContext2D,
  a: Appearance,
  sx: number,
  sy: number,
  rad: number,
  on: boolean,
  hp: number | undefined,
  dpr: number,
) {
  const color = on ? a.onTargetColor : a.targetColor;
  if (a.targetStyle === "esfera") {
    const g = ctx.createRadialGradient(sx - rad * 0.35, sy - rad * 0.35, rad * 0.1, sx, sy, rad);
    g.addColorStop(0, lighten(color, 0.45));
    g.addColorStop(1, color);
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(sx, sy, rad, 0, Math.PI * 2);
    ctx.fill();
  } else if (a.targetStyle === "plano") {
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(sx, sy, rad, 0, Math.PI * 2);
    ctx.fill();
  } else if (a.targetStyle === "anel") {
    ctx.fillStyle = withAlpha(color, 0.35);
    ctx.beginPath();
    ctx.arc(sx, sy, rad, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = color;
    ctx.lineWidth = Math.max(2 * dpr, rad * 0.18);
    ctx.stroke();
  } else {
    ctx.strokeStyle = color;
    ctx.lineWidth = 2 * dpr;
    ctx.beginPath();
    ctx.arc(sx, sy, rad, 0, Math.PI * 2);
    ctx.stroke();
  }
  if (a.showHp && hp !== undefined && hp < 1) {
    ctx.strokeStyle = withAlpha("#ffffff", 0.85);
    ctx.lineWidth = 3 * dpr;
    ctx.beginPath();
    ctx.arc(sx, sy, rad + 5 * dpr, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * hp);
    ctx.stroke();
  }
}

export function drawCrosshair(ctx: CanvasRenderingContext2D, a: Appearance, cx: number, cy: number, dpr: number, flash: boolean) {
  if (a.crosshair === "valorant" && a.valorant) {
    // the game's pixels: device pixels, the crosshairScale on top (1 = as in Valorant)
    drawValCrosshair(ctx, a.valorant, cx, cy, a.crosshairScale ?? 1);
    return;
  }
  if (a.crosshair === "imagem" && a.crosshairImage) {
    // as in KovaaK's: the PNG in screen pixels, centered, without smoothing small crosshairs
    const img = crosshairImage(a.crosshairImage);
    if (img) {
      const k = a.crosshairScale ?? 1;
      const w = img.naturalWidth * k;
      const h = img.naturalHeight * k;
      const smooth = ctx.imageSmoothingEnabled;
      ctx.imageSmoothingEnabled = k !== 1 && Math.max(img.naturalWidth, img.naturalHeight) > 128;
      ctx.drawImage(img, Math.round(cx - w / 2), Math.round(cy - h / 2), Math.round(w), Math.round(h));
      ctx.imageSmoothingEnabled = smooth;
      return;
    }
    // still loading: a dot in its place, so there is never no crosshair
    a = { ...a, crosshair: "ponto", crosshairSize: 2 };
  }
  const c = flash ? a.onTargetColor : a.crosshairColor;
  const s = a.crosshairSize * dpr;
  ctx.strokeStyle = c;
  ctx.fillStyle = c;
  ctx.lineWidth = 2 * dpr;
  if (a.crosshair === "ponto" || a.crosshair === "cruz-ponto") {
    ctx.beginPath();
    ctx.arc(cx, cy, Math.max(1.5 * dpr, (a.crosshair === "ponto" ? s : 2 * dpr)), 0, Math.PI * 2);
    ctx.fill();
  }
  if (a.crosshair === "cruz" || a.crosshair === "cruz-ponto") {
    const gap = 3 * dpr;
    ctx.beginPath();
    ctx.moveTo(cx - s - gap, cy);
    ctx.lineTo(cx - gap, cy);
    ctx.moveTo(cx + gap, cy);
    ctx.lineTo(cx + s + gap, cy);
    ctx.moveTo(cx, cy - s - gap);
    ctx.lineTo(cx, cy - gap);
    ctx.moveTo(cx, cy + gap);
    ctx.lineTo(cx, cy + s + gap);
    ctx.stroke();
  }
  if (a.crosshair === "circulo") {
    ctx.beginPath();
    ctx.arc(cx, cy, s, 0, Math.PI * 2);
    ctx.stroke();
  }
}

// ------------------------------------------------------------- colors

function hex(c: string): [number, number, number] {
  const m = /^#?([0-9a-f]{6})$/i.exec(c.trim());
  const n = m ? parseInt(m[1], 16) : 0xffffff;
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

export function withAlpha(c: string, alpha: number): string {
  const [r, g, b] = hex(c);
  return `rgba(${r},${g},${b},${alpha})`;
}

export function lighten(c: string, k: number): string {
  const [r, g, b] = hex(c);
  const f = (v: number) => Math.round(v + (255 - v) * k);
  return `rgb(${f(r)},${f(g)},${f(b)})`;
}
