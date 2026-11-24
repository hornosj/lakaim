// O pacote de settings do KovaaK's servido em /kvk (gerado por
// scripts/kvk-pack.mjs): temas, miras e sons. Tudo carrega sob demanda e fica
// em cache: o manifesto e os temas na primeira vez que a aba abre, cada imagem
// e cada som quando é escolhido.

import type { Appearance } from "./appearance";

export const KVK_BASE = "/kvk";

export interface KvkSurface {
  material: string | null;
  color: string | null; // o tint, já em sRGB
  fullBright: number | null;
}

export interface KvkTheme {
  id: string;
  name: string;
  wall: KvkSurface;
  floor: KvkSurface;
  ceiling: KvkSurface;
  enemy: { body: string | null; head: string | null; hit: string | null; look: string | null; changeOnHit: boolean; changeOnLook: boolean };
  sky: string | null;
}

export interface KvkAuthor {
  theme: string | null;
  killSound: string | null;
  spawnSound: string | null;
  hitVolume: number | null;
  missVolume: number | null;
  fov: number | null;
  fovScale: string | null;
  sens: number | null;
  sensScale: string | null;
  dpi: number | null;
}

export interface KvkManifest {
  name: string;
  sounds: { name: string; file: string }[];
  crosshairs: { name: string; file: string; w: number; h: number }[];
  themes: number;
  author: KvkAuthor | null;
}

let manifestP: Promise<KvkManifest | null> | null = null;
let themesP: Promise<KvkTheme[]> | null = null;

export function loadManifest(): Promise<KvkManifest | null> {
  manifestP ??= fetch(`${KVK_BASE}/manifest.json`)
    .then((r) => (r.ok ? (r.json() as Promise<KvkManifest>) : null))
    .catch(() => null);
  return manifestP;
}

export function loadThemes(): Promise<KvkTheme[]> {
  themesP ??= fetch(`${KVK_BASE}/themes.json`)
    .then((r) => (r.ok ? (r.json() as Promise<KvkTheme[]>) : []))
    .catch(() => []);
  return themesP;
}

// ------------------------------------------------------------- temas

// Os temas do KovaaK's TINGEM materiais com textura (mármore, tijolo, madeira).
// Sem as texturas, cada material vira uma cor-base aproximada vezes o tint, e
// os materiais em placas (lajota, tijolo, tábua, grade) ganham linhas.
const MATERIAL: [RegExp, string, boolean][] = [
  [/PURE COLOR/, "#ffffff", false],
  [/GRID/, "#8c8c8c", true],
  [/BIANCA|CARRARA/, "#e6e6e3", true],
  [/MARBLE/, "#d6d6d4", false],
  [/BRICK DARK/, "#4c4646", true],
  [/BRICK GREY/, "#8e8e8c", true],
  [/BRICK/, "#a05e46", true],
  [/WHITE WOOD/, "#e4ded2", true],
  [/GREY WOOD/, "#8c8a86", true],
  [/WOOD|PLANK/, "#a8784f", true],
  [/CONCRETE TILES/, "#a9a9a4", true],
  [/CONCRETE/, "#9d9d99", false],
  [/DRYWALL/, "#e6e4df", false],
  [/SCIFI/, "#6e7581", true],
];

function rgb(c: string): [number, number, number] {
  const m = /^#?([0-9a-f]{6})$/i.exec(c.trim());
  const n = m ? parseInt(m[1], 16) : 0xffffff;
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function toHex([r, g, b]: number[]): string {
  return "#" + [r, g, b].map((v) => Math.round(Math.min(255, Math.max(0, v))).toString(16).padStart(2, "0")).join("");
}

/** A cor que a superfície aparenta: cor-base do material × tint, com um pouco de luz. */
export function surfaceColor(s: KvkSurface): { color: string; panels: boolean } {
  const mat = (s.material ?? "PURE COLOR").toUpperCase();
  const [, base, panels] = MATERIAL.find(([re]) => re.test(mat)) ?? [null, "#bdbdbd", false];
  const b = rgb(base);
  const t = rgb(s.color ?? "#ffffff");
  const light = 0.78 + 0.22 * Math.min(1, Math.max(0, s.fullBright ?? 0.5));
  return { color: toHex(b.map((v, i) => (v * t[i] * light) / 255)), panels };
}

function luminance(c: string): number {
  const [r, g, b] = rgb(c);
  return 0.299 * r + 0.587 * g + 0.114 * b;
}

/** Uma cor de linha que aparece sobre a parede: mais escura na clara, mais clara na escura. */
function lineColor(wall: string): string {
  const k = luminance(wall) > 128 ? 0.55 : 1.9;
  return toHex(rgb(wall).map((v) => (k > 1 ? v + (255 - v) * 0.5 : v * k)));
}

/** O tema do KovaaK's como aparência do Lakaim (mantém a mira e o resto do que já estava). */
export function themeAppearance(t: KvkTheme, base: Appearance): Appearance {
  const wall = surfaceColor(t.wall);
  const floor = surfaceColor(t.floor);
  const ceil = surfaceColor(t.ceiling);
  const body = t.enemy.body ?? t.enemy.head ?? "#000000";
  const on = t.enemy.changeOnLook && t.enemy.look ? t.enemy.look : t.enemy.changeOnHit && t.enemy.hit ? t.enemy.hit : body;
  return {
    ...base,
    preset: `kvk:${t.id}`,
    kvkTheme: t.id,
    background: wall.panels ? "grade" : "liso",
    bgColor: wall.color,
    bgColor2: lineColor(wall.color),
    floorColor: floor.color,
    ceilColor: ceil.color,
    sideColor: wall.color,
    targetStyle: "esfera",
    targetColor: body,
    onTargetColor: on,
    room: true,
  };
}

// ------------------------------------------------------------- miras

const images = new Map<string, HTMLImageElement>();

/** A imagem da mira, se já carregou; na primeira chamada começa a carregar. */
export function crosshairImage(file: string): HTMLImageElement | null {
  let img = images.get(file);
  if (!img) {
    img = new Image();
    img.decoding = "async";
    img.src = `${KVK_BASE}/crosshairs/${encodeURIComponent(file)}`;
    images.set(file, img);
  }
  return img.complete && img.naturalWidth > 0 ? img : null;
}

export function preloadCrosshair(file: string): Promise<void> {
  const img = crosshairImage(file) ?? images.get(file)!;
  if (img.complete) return Promise.resolve();
  return new Promise((ok) => {
    img.onload = () => ok();
    img.onerror = () => ok();
  });
}

// ------------------------------------------------------------- sons

const buffers = new Map<string, Promise<AudioBuffer | null>>();

/** Decodifica o som do pacote uma vez (o AudioBuffer serve para qualquer contexto). */
export function soundBuffer(ctx: BaseAudioContext, file: string): Promise<AudioBuffer | null> {
  let p = buffers.get(file);
  if (!p) {
    p = fetch(`${KVK_BASE}/sounds/${encodeURIComponent(file)}`)
      .then((r) => (r.ok ? r.arrayBuffer() : Promise.reject(new Error(String(r.status)))))
      .then((data) => ctx.decodeAudioData(data))
      .catch(() => null); // ex.: navegador sem Ogg Vorbis: o som sintetizado assume
    buffers.set(file, p);
  }
  return p;
}

/** O buffer, se já decodificou (para tocar sem esperar no meio da sessão). */
const ready = new Map<string, AudioBuffer | null>();
export function readyBuffer(file: string): AudioBuffer | null | undefined {
  return ready.get(file);
}

export async function preloadSound(ctx: BaseAudioContext, file: string): Promise<AudioBuffer | null> {
  const b = await soundBuffer(ctx, file);
  ready.set(file, b);
  return b;
}
