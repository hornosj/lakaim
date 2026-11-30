// The player's own Valorant crosshair, drawn as the game draws it.
//
// Two ways in (docs/research/valorant-reference.md, "Crosshair"):
// - the profile CODE the player exports in Valorant (Settings → Crosshair → Export):
//   "0;P;c;5;h;0;0l;4;0o;2;0a;1;0f;0;1b;0" — only non-default values are written;
// - the active PROFILE that the recorder reads from Valorant's own settings file
//   (RiotUserSettings.ini, SavedCrosshairProfileData; a file read, nothing else).
// The sizes are screen pixels that do not scale with the resolution (bScaleToResolution
// is false), so they are drawn in device pixels: the same size as in the game.

export interface ValLines {
  show: boolean;
  thickness: number;
  length: number;
  vlength: number; // vertical length (when unlinked)
  unlinked: boolean;
  offset: number;
  opacity: number;
}

export interface ValCrosshair {
  name?: string;
  color: string; // #rrggbb
  outline: boolean;
  outlineThickness: number;
  outlineOpacity: number;
  outlineColor: string;
  dot: boolean;
  dotSize: number;
  dotOpacity: number;
  inner: ValLines;
  outer: ValLines;
}

// the presets in the game's order (community renderers; Riot's exact values are unverified)
export const PRESET_COLORS = ["#ffffff", "#00ff00", "#7fff00", "#dfff00", "#ffff00", "#00ffff", "#ff00ff", "#ff0000"];

export function defaultCrosshair(): ValCrosshair {
  return {
    color: "#ffffff",
    outline: true,
    outlineThickness: 1,
    outlineOpacity: 0.5,
    outlineColor: "#000000",
    dot: false,
    dotSize: 2,
    dotOpacity: 1,
    inner: { show: true, thickness: 2, length: 6, vlength: 6, unlinked: false, offset: 3, opacity: 0.8 },
    outer: { show: true, thickness: 2, length: 2, vlength: 2, unlinked: false, offset: 10, opacity: 0.35 },
  };
}

const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));

/** A profile code -> the crosshair (the primary section). Unknown keys are skipped; null if not a code. */
export function parseCode(code: string): ValCrosshair | null {
  const parts = code.trim().split(";").map((x) => x.trim());
  if (!parts.length || parts[0] !== "0") return null;
  const ch = defaultCrosshair();
  let section = "";
  let custom: string | null = null;
  let preset = 0;
  for (let i = 1; i < parts.length; i++) {
    const k = parts[i];
    if (k === "P" || k === "A" || k === "S") {
      section = k;
      continue;
    }
    const v = parts[i + 1];
    if (v === undefined) break;
    i++;
    if (section !== "P") continue; // general keys, ADS and sniper: not drawn here
    const n = Number(v);
    const lines = k[0] === "0" ? ch.inner : k[0] === "1" ? ch.outer : null;
    if (lines && k.length === 2) {
      const s = k[1];
      if (s === "b") lines.show = n === 1;
      else if (s === "t") lines.thickness = clamp(n, 0, 10);
      else if (s === "l") lines.length = clamp(n, 0, 20);
      else if (s === "v") lines.vlength = clamp(n, 0, 20);
      else if (s === "g") lines.unlinked = n === 1;
      else if (s === "o") lines.offset = clamp(n, 0, 40);
      else if (s === "a") lines.opacity = clamp(n, 0, 1);
      continue;
    }
    if (k === "c") preset = clamp(Math.round(n), 0, 8);
    else if (k === "u" && /^[0-9a-f]{6,8}$/i.test(v)) custom = `#${v.slice(0, 6).toLowerCase()}`;
    else if (k === "h") ch.outline = n === 1;
    else if (k === "t") ch.outlineThickness = clamp(n, 1, 6);
    else if (k === "o") ch.outlineOpacity = clamp(n, 0, 1);
    else if (k === "d") ch.dot = n === 1;
    else if (k === "z") ch.dotSize = clamp(n, 1, 6);
    else if (k === "a") ch.dotOpacity = clamp(n, 0, 1);
  }
  ch.color = preset === 8 && custom ? custom : PRESET_COLORS[Math.min(preset, 7)];
  if (!ch.inner.unlinked) ch.inner.vlength = ch.inner.length;
  if (!ch.outer.unlinked) ch.outer.vlength = ch.outer.length;
  return ch;
}

type RGBA = { r: number; g: number; b: number; a?: number };
const hex = (c: RGBA | undefined, fallback: string) =>
  c ? `#${[c.r, c.g, c.b].map((x) => clamp(Math.round(x), 0, 255).toString(16).padStart(2, "0")).join("")}` : fallback;

/** The active profile from SavedCrosshairProfileData (the recorder's /crosshair) -> the crosshair. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function fromProfile(p: any): ValCrosshair | null {
  const pr = p?.primary;
  if (!pr) return null;
  const d = defaultCrosshair();
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const lines = (l: any, def: ValLines): ValLines =>
    l
      ? {
          show: l.bShowLines ?? def.show,
          thickness: l.lineThickness ?? def.thickness,
          length: l.lineLength ?? def.length,
          vlength: l.bAllowVertScaling ? l.lineLengthVertical ?? def.vlength : l.lineLength ?? def.length,
          unlinked: !!l.bAllowVertScaling,
          offset: l.lineOffset ?? def.offset,
          opacity: l.opacity ?? def.opacity,
        }
      : def;
  return {
    name: p.profileName,
    color: pr.bUseCustomColor ? hex(pr.colorCustom, d.color) : hex(pr.color, d.color),
    outline: pr.bHasOutline ?? d.outline,
    outlineThickness: pr.outlineThickness ?? d.outlineThickness,
    outlineOpacity: pr.outlineOpacity ?? d.outlineOpacity,
    outlineColor: hex(pr.outlineColor, d.outlineColor),
    dot: pr.bDisplayCenterDot ?? d.dot,
    dotSize: pr.centerDotSize ?? d.dotSize,
    dotOpacity: pr.centerDotOpacity ?? d.dotOpacity,
    inner: lines(pr.innerLines, d.inner),
    outer: lines(pr.outerLines, d.outer),
  };
}

/** The crosshair -> its profile code (what the game exports; only non-default values). */
export function toCode(ch: ValCrosshair): string {
  const d = defaultCrosshair();
  const out: (string | number)[] = ["0", "P"];
  const preset = PRESET_COLORS.indexOf(ch.color.toLowerCase());
  if (preset > 0) out.push("c", preset);
  if (preset < 0) out.push("c", 8, "u", `${ch.color.slice(1).toUpperCase()}FF`);
  if (ch.outline !== d.outline) out.push("h", ch.outline ? 1 : 0);
  if (ch.outlineThickness !== d.outlineThickness) out.push("t", ch.outlineThickness);
  if (ch.outlineOpacity !== d.outlineOpacity) out.push("o", ch.outlineOpacity);
  if (ch.dot !== d.dot) out.push("d", ch.dot ? 1 : 0);
  if (ch.dotSize !== d.dotSize) out.push("z", ch.dotSize);
  if (ch.dotOpacity !== d.dotOpacity) out.push("a", ch.dotOpacity);
  for (const [pre, l, dl] of [["0", ch.inner, d.inner], ["1", ch.outer, d.outer]] as const) {
    if (l.show !== dl.show) out.push(`${pre}b`, l.show ? 1 : 0);
    if (!l.show) continue;
    if (l.thickness !== dl.thickness) out.push(`${pre}t`, l.thickness);
    if (l.length !== dl.length) out.push(`${pre}l`, l.length);
    if (l.unlinked) out.push(`${pre}v`, l.vlength, `${pre}g`, 1);
    if (l.offset !== dl.offset) out.push(`${pre}o`, l.offset);
    if (l.opacity !== dl.opacity) out.push(`${pre}a`, l.opacity);
  }
  return out.join(";");
}

/** Draws it centred on (cx, cy), in device pixels (the game's pixels), `scale` × (1 = as in the game). */
export function drawValCrosshair(ctx: CanvasRenderingContext2D, ch: ValCrosshair, cx: number, cy: number, scale = 1, color?: string) {
  const rects: { x: number; y: number; w: number; h: number; a: number }[] = [];
  const px = (v: number) => Math.max(0, Math.round(v * scale));
  const ox = Math.round(cx);
  const oy = Math.round(cy);
  for (const l of [ch.inner, ch.outer]) {
    if (!l.show || l.opacity <= 0 || l.thickness <= 0) continue;
    const t = px(l.thickness);
    const len = px(l.length);
    const vlen = px(l.unlinked ? l.vlength : l.length);
    const off = px(l.offset);
    const t0 = Math.floor(t / 2);
    if (len > 0) {
      rects.push({ x: ox - off - len, y: oy - t0, w: len, h: t, a: l.opacity });
      rects.push({ x: ox + off + (t % 2), y: oy - t0, w: len, h: t, a: l.opacity });
    }
    if (vlen > 0) {
      rects.push({ x: ox - t0, y: oy - off - vlen, w: t, h: vlen, a: l.opacity });
      rects.push({ x: ox - t0, y: oy + off + (t % 2), w: t, h: vlen, a: l.opacity });
    }
  }
  if (ch.dot && ch.dotOpacity > 0) {
    const z = Math.max(1, px(ch.dotSize));
    rects.push({ x: ox - Math.floor(z / 2), y: oy - Math.floor(z / 2), w: z, h: z, a: ch.dotOpacity });
  }
  const saved = ctx.globalAlpha;
  if (ch.outline && ch.outlineOpacity > 0) {
    const o = Math.max(1, px(ch.outlineThickness));
    ctx.fillStyle = ch.outlineColor;
    for (const r of rects) {
      ctx.globalAlpha = ch.outlineOpacity * Math.min(1, r.a + 0.2);
      ctx.fillRect(r.x - o, r.y - o, r.w + 2 * o, r.h + 2 * o);
    }
  }
  ctx.fillStyle = color ?? ch.color;
  for (const r of rects) {
    ctx.globalAlpha = r.a;
    ctx.fillRect(r.x, r.y, r.w, r.h);
  }
  ctx.globalAlpha = saved;
}
