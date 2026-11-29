// Converts a KovaaK's settings pack (the folder extracted from the .zip, with
// sounds/, crosshairs/, Themes/ and PrimaryUserSettings.json) into what the site
// serves at /kvk: sounds and crosshairs copied, themes compiled into a compact
// themes.json, and a manifest.json with the lists and the author's settings.
//
//   node scripts/kvk-pack.mjs <extracted pack folder> [output=public/kvk] [pack name]
//
// Only reads data (json, ogg, wav, png); nothing from the pack is executed.

import fs from "node:fs";
import path from "node:path";

const [, , srcArg, outArg, nameArg] = process.argv;
if (!srcArg) {
  console.error("usage: node scripts/kvk-pack.mjs <pack folder> [output] [name]");
  process.exit(2);
}
const SRC = path.resolve(srcArg);
const OUT = path.resolve(outArg ?? path.join(path.dirname(new URL(import.meta.url).pathname.replace(/^\/(\w:)/, "$1")), "..", "public", "kvk"));
const SOUND_EXT = new Set([".ogg", ".wav"]);

// --------------------------------------------------------------- reading

/** KovaaK's JSON: UTF-8 (with or without BOM) or UTF-16 (LE/BE, with BOM). */
function readJson(file) {
  const b = fs.readFileSync(file);
  let text;
  if (b[0] === 0xff && b[1] === 0xfe) text = b.subarray(2).toString("utf16le");
  else if (b[0] === 0xfe && b[1] === 0xff) text = Buffer.from(b.subarray(2)).swap16().toString("utf16le");
  else text = b.toString("utf8").replace(/^﻿/, "");
  return JSON.parse(text);
}

/** Unreal linear color (0..1) to sRGB hex. */
function linToHex(v) {
  if (!v || typeof v.x !== "number") return null;
  const c = (x) => {
    const l = Math.min(1, Math.max(0, x));
    const s = l <= 0.0031308 ? 12.92 * l : 1.055 * Math.pow(l, 1 / 2.4) - 0.055;
    return Math.round(s * 255).toString(16).padStart(2, "0");
  };
  return `#${c(v.x)}${c(v.y)}${c(v.z)}`;
}

function rgbaToHex(v) {
  if (!v || typeof v.r !== "number") return null;
  const c = (x) => Math.round(Math.min(255, Math.max(0, x))).toString(16).padStart(2, "0");
  return `#${c(v.r)}${c(v.g)}${c(v.b)}`;
}

function surface(t, key) {
  return {
    material: t[`${key}Material`] ?? null,
    color: linToHex(t[`${key}Tint`]),
    fullBright: typeof t[`${key}FullBright`] === "number" ? Math.round(t[`${key}FullBright`] * 100) / 100 : null,
  };
}

function compileTheme(id, t) {
  return {
    id,
    name: t.themeName || id,
    wall: surface(t, "wall"),
    floor: surface(t, "floor"),
    ceiling: surface(t, "ceiling"),
    enemy: {
      body: linToHex(t.enemyBodyColor),
      head: linToHex(t.enemyHeadColor),
      hit: linToHex(t.enemyBodyColorOnHit),
      look: linToHex(t.enemyBodyColorOnLookAt),
      changeOnHit: !!t.changeEnemyColorOnHit,
      changeOnLook: !!t.changeEnemyColorOnLookAt,
    },
    sky: rgbaToHex(t.skyColor),
  };
}

const stem = (f) => f.slice(0, f.length - path.extname(f).length);

// --------------------------------------------------------------- output

fs.rmSync(OUT, { recursive: true, force: true });
for (const d of ["sounds", "crosshairs"]) fs.mkdirSync(path.join(OUT, d), { recursive: true });

const sounds = [];
for (const f of fs.readdirSync(path.join(SRC, "sounds")).sort((a, b) => a.localeCompare(b))) {
  if (!SOUND_EXT.has(path.extname(f).toLowerCase())) continue; // .sfk and the like: audio editor cache
  fs.copyFileSync(path.join(SRC, "sounds", f), path.join(OUT, "sounds", f));
  sounds.push({ name: stem(f), file: f });
}

const crosshairs = [];
for (const f of fs.readdirSync(path.join(SRC, "crosshairs")).sort((a, b) => a.localeCompare(b))) {
  if (path.extname(f).toLowerCase() !== ".png") continue; // "mycrosshair.png~" is a backup
  const b = fs.readFileSync(path.join(SRC, "crosshairs", f));
  if (b.readUInt32BE(0) !== 0x89504e47) continue;
  fs.copyFileSync(path.join(SRC, "crosshairs", f), path.join(OUT, "crosshairs", f));
  crosshairs.push({ name: stem(f), file: f, w: b.readUInt32BE(16), h: b.readUInt32BE(20) });
}

const themes = [];
const skipped = [];
for (const f of fs.readdirSync(path.join(SRC, "Themes")).sort((a, b) => a.localeCompare(b))) {
  if (path.extname(f).toLowerCase() !== ".json" || stem(f) === "") continue;
  try {
    themes.push(compileTheme(stem(f), readJson(path.join(SRC, "Themes", f))));
  } catch (e) {
    skipped.push(`${f}: ${e.message}`);
  }
}

// the pack author's settings (what they use in KovaaK's)
let author = null;
const pus = path.join(SRC, "PrimaryUserSettings.json");
if (fs.existsSync(pus)) {
  const s = readJson(pus);
  const str = s.stringSettings ?? {};
  const flt = s.floatSettings ?? {};
  const int = s.integerSettings ?? {};
  const none = (v) => (v && v !== "None" ? v : null);
  author = {
    theme: none(str["EStringSettingId::CurrentThemeName"]),
    killSound: none(str["EStringSettingId::KillConfirmedSound"]),
    spawnSound: none(str["EStringSettingId::SpawnSound"]),
    hitVolume: flt["EFloatSettingId::HitVolume"] ?? null,
    missVolume: flt["EFloatSettingId::MissVolume"] ?? null,
    fov: flt["EFloatSettingId::FOV"] ?? null,
    fovScale: str["EStringSettingId::FOVScaleString"] ?? null,
    sens: flt["EFloatSettingId::XSens"] ?? null,
    sensScale: str["EStringSettingId::SensScaleString"] ?? null,
    dpi: int["EIntegerSettingId::DPI"] ?? null,
  };
}

fs.writeFileSync(path.join(OUT, "themes.json"), JSON.stringify(themes));
fs.writeFileSync(
  path.join(OUT, "manifest.json"),
  JSON.stringify({ name: nameArg || path.basename(SRC), sounds, crosshairs, themes: themes.length, author }, null, 1),
);

console.log(`kvk: ${sounds.length} sounds, ${crosshairs.length} crosshairs, ${themes.length} themes -> ${OUT}`);
for (const s of skipped) console.log(`  skipped theme: ${s}`);
if (author) console.log(`  author settings: theme ${author.theme}, kill ${author.killSound}, spawn ${author.spawnSound}`);
