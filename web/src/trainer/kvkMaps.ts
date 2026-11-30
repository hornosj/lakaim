// The KovaaK's maps from the player's playlists (backend/lakaim/coach/kovaaks_maps.json)
// running on Lakaim's engine. KovaaK's .sce files are not public: what we have is
// each map's CLASSIFICATION (category, target size, motion and count,
// difficulty). The conversion starts from the closest Lakaim family, at the
// matching difficulty tier, and swaps in what the classification says. Each swap
// becomes a rule written into the scenario (origin.rules), like the match generator does.

import { buildSpec, families, type Interaction, type Motion, type ScenarioSpec, type Tier } from "./catalog";
import type { SceSummary } from "./sce";

export interface KvkMap {
  id: string; // "mapa:<slug>"
  name: string; // the exact KovaaK's name
  authors: string[];
  leaderboardId: number | null;
  plays: number;
  playlists: string[];
  kovaaks_tags: string[];
  category: string; // Clicking, Tracking, Switching, Movement, Other
  subcategory: string;
  skills: string[];
  target: { size: string; motion: string; count: string };
  difficulty: string; // Novice, Intermediate, Advanced, Expert
  valorant: string;
  weaknesses: string[];
  lakaim_family: string | null;
  summary: string;
  confidence: string;
  /** the map's real definition (.sce from the Steam Workshop), when the server has it */
  sce?: SceSummary;
}

// A map variant created by the coach (create_map_variant): the base map with
// the target size, speed, count or duration changed.
export interface KvkVariant {
  id: string;
  map_id: string;
  name: string;
  radius_scale: number;
  speed_scale: number;
  targets: number | null;
  duration_s: number;
  why: string;
  created_at: string;
}

export const DIFFICULTIES = ["Novice", "Intermediate", "Advanced", "Expert"] as const;

const TIER_OF: Record<string, Tier> = { Novice: "novato", Intermediate: "intermediario", Advanced: "avancado", Expert: "avancado" };

// benchmark subcategory -> Lakaim family (Movement and Other do not exist in the catalog)
const SUB_FAMILY: Record<string, string> = {
  "Dynamic Clicking": "faisca",
  "Static Clicking": "grade",
  "Linear Clicking": "trilho",
  "Precise Tracking": "fio",
  "Reactive Tracking": "vespa",
  "Control Tracking": "orbita",
  "Speed Switching": "relampago",
  "Evasive Switching": "esquiva",
  "Stability Switching": "ricochete",
  "Movement Aiming": "faisca",
  Other: "grade",
};

const INTERACTION_OF: Record<string, Interaction> = { Clicking: "click", Tracking: "track", Switching: "hold-kill" };

// Display names for the skill tags in kovaaks_maps.json. The data keeps its
// original (Portuguese) values, which filters and the coach compare against;
// this is only for showing them. Unknown or already-English values pass through.
const SKILL_LABELS: Record<string, string> = {
  "precisão": "precision",
  flick: "flick",
  "micro-ajuste": "micro-adjustment",
  suavidade: "smoothness",
  "leitura de strafe": "strafe reading",
  velocidade: "speed",
  "troca de alvo": "target switching",
  reatividade: "reactivity",
  timing: "timing",
  "reação": "reaction",
  headshot: "headshot",
  vertical: "vertical",
  estabilidade: "stability",
  "controle de braço": "arm control",
  "movimento do jogador": "player movement",
  "crosshair placement": "crosshair placement",
  "percepção": "perception",
};

/** English display label for a map skill tag (`KvkMap.skills`); the value itself is never changed. */
export function skillLabel(skill: string): string {
  return SKILL_LABELS[skill] ?? skill;
}

// target radius (degrees) by size, at Advanced; the difficulty scales it
const SIZE_RADIUS: Record<string, number> = { tiny: 0.6, small: 0.95, medium: 1.4, large: 2.2 };
const DIFF_RADIUS: Record<string, number> = { Novice: 1.3, Intermediate: 1.12, Advanced: 1, Expert: 0.85 };
const EXPERT_SPEED = 1.15;

const num = (v: number, d = 2) => v.toFixed(d);

export function mapSlug(mapId: string): string {
  return mapId.replace(/^mapa:/, "");
}

export function kvkScenarioId(mapId: string): string {
  return `kvk-${mapSlug(mapId)}`;
}

/** The Steam link that opens the scenario in KovaaK's (format from the game's patch notes). */
export function kvkSteamLink(name: string): string {
  return `steam://run/824270/?action=jump-to-scenario;name=${encodeURIComponent(name)}`;
}

function familyFor(m: KvkMap): string {
  const byCat = INTERACTION_OF[m.category];
  const fam = m.lakaim_family ? families().find((f) => f.family === m.lakaim_family) : undefined;
  // the classifier's family wins if its interaction matches the map's category
  if (fam && (!byCat || fam.interaction === byCat)) return fam.family;
  return SUB_FAMILY[m.subcategory] ?? (m.category === "Tracking" ? "fio" : m.category === "Switching" ? "relampago" : "grade");
}

function speedOf(mo: Motion): number {
  return "speed" in mo ? mo.speed : 0;
}

function withSpeed(mo: Motion, factor: number): Motion {
  return "speed" in mo ? { ...mo, speed: Math.round(mo.speed * factor * 10) / 10 } : mo;
}

/** The motion the classification asks for, borrowed from the Lakaim family that has it. */
function motionFor(m: KvkMap, base: ScenarioSpec, tier: Tier, interaction: Interaction, rules: string[]): Motion {
  const want = m.target.motion;
  const donor = (family: string) => buildSpec(family, tier);
  let mo: Motion = base.motion;
  let from = base.name;
  const pick = (family: string) => {
    const d = donor(family);
    mo = d.motion;
    from = d.name;
  };
  switch (want) {
    case "static":
      mo = { kind: "static" };
      break;
    case "strafe":
      if (base.motion.kind !== "strafe") pick("faisca");
      break;
    case "linear":
    case "bounce":
      if (base.motion.kind !== "linear") pick(interaction === "hold-kill" ? "ricochete" : "trilho");
      break;
    case "smooth":
      if (base.motion.kind !== "smooth") pick(m.target.size === "large" ? "orbita" : "fio");
      break;
    case "erratic":
    case "3d":
      if (base.motion.kind !== "erratic") pick(interaction === "hold-kill" ? "esquiva" : "vespa");
      if (want === "3d") rules.push("3D motion becomes zigzag on the wall: Lakaim's engine has no depth");
      break;
    default:
      rules.push(`motion "${want}": keeps the family's (${base.name})`);
  }
  if (m.difficulty === "Expert") mo = withSpeed(mo, EXPERT_SPEED);
  if (mo.kind === "static") {
    if (want === "static") rules.push("static targets");
  } else {
    rules.push(
      `${mo.kind} motion at ${Math.round(speedOf(mo))}°/s (from ${from}${m.difficulty === "Expert" ? ", +15% for Expert" : ""})`,
    );
  }
  return mo;
}

function targetsFor(m: KvkMap, base: ScenarioSpec, interaction: Interaction, rules: string[]): number {
  if (interaction === "track") {
    if (m.target.count !== "1" && m.target.count !== "unknown") rules.push("tracking with a single target: the engine measures one target at a time");
    return 1;
  }
  // the name wins when it carries the count: "1w3ts", "1wall2targets", "6 targets"
  const named = /\b\d\s*w(?:all)?\s*(\d)\s*t(?:s|argets?)\b/i.exec(m.name) ?? /\b(\d)\s*targets?\b/i.exec(m.name);
  if (named && +named[1] >= 1) {
    const n = Math.min(6, +named[1]);
    rules.push(`${n} target(s) at once (from the map name)`);
    return n;
  }
  const c = m.target.count;
  let n = base.targets;
  if (c === "1") n = 1;
  else if (c === "2-3") n = interaction === "hold-kill" || m.target.motion === "static" ? 3 : 2;
  else if (c === "4+") n = interaction === "click" && m.target.motion === "static" ? 5 : 4;
  rules.push(c === "unknown" ? `${n} target(s), as in the family` : `${n} target(s) at once (the map has ${c})`);
  return n;
}

const MAX_SCE_MS = 300_000; // gauntlets have a 1000 s limit and end when the bots run out of lives

/**
 * The map from its .sce: the engine runs the real map (sce.ts) once the file is
 * loaded. The spec's own numbers (count, angular size, motion) are the summary
 * of the .sce, for the card, the analysis and the fallback if the file doesn't load.
 */
function sceSpec(m: KvkMap, s: SceSummary, variant?: KvkVariant | null): ScenarioSpec {
  const approx = approxSpec(m, null);
  const rules: string[] = [
    `the real map, read from its KovaaK's file (.sce, Workshop ${s.workshop_id}): room, spawns, bots and weapon`,
    `${s.targets} bot(s) at once, ${num(s.radius_deg)}° radius at ~${s.distance} units`,
    s.moving ? `moving bots (~${Math.round(s.speed_deg)}°/s at top speed)` : "static bots",
    `weapon: ${s.weapon || "default"}`,
  ];
  if (s.player_moves) rules.push("you stay at your spawn: in KovaaK's the player can walk here, Lakaim has no WASD");
  if (s.projectile) rules.push("projectile weapon: shots hit instantly (no travel time)");
  for (const n of s.notes) rules.push(n);
  let durationMs = Math.min(MAX_SCE_MS, Math.round(s.timelimit * 1000));
  let radius = s.radius_deg;
  let targets = s.targets;
  let speed = s.speed_deg;
  let name = m.name;
  let id = kvkScenarioId(m.id);
  let tweak: { radius: number; speed: number; targets: number | null } | undefined;
  if (variant) {
    const vr: string[] = [];
    tweak = { radius: variant.radius_scale, speed: variant.speed_scale, targets: variant.targets };
    if (variant.radius_scale !== 1) {
      radius *= variant.radius_scale;
      vr.push(`bots ×${num(variant.radius_scale)} (${num(radius)}°)`);
    }
    if (variant.speed_scale !== 1 && s.moving) {
      speed *= variant.speed_scale;
      vr.push(`speed ×${num(variant.speed_scale)}`);
    }
    if (variant.targets) {
      targets = variant.targets;
      vr.push(`${targets} bot(s)`);
    }
    if (variant.duration_s && variant.duration_s * 1000 !== durationMs) {
      durationMs = variant.duration_s * 1000;
      vr.push(`${variant.duration_s} s`);
    }
    name = variant.name;
    id = `${id}--${variant.id}`;
    rules.push(`coach variant: ${vr.join(", ") || "no change"}${variant.why ? ` — ${variant.why}` : ""}`);
  }
  const motion: Motion = s.moving ? { kind: "strafe", speed: Math.round(speed * 10) / 10, minMs: 300, maxMs: 900, bob: 0 } : { kind: "static" };
  return {
    ...approx,
    id,
    name,
    interaction: s.interaction,
    category: s.interaction === "click" ? "clicking" : s.interaction === "track" ? "tracking" : "switching",
    targets,
    radiusDeg: Math.round(radius * 1000) / 1000,
    hpMs: s.interaction === "hold-kill" ? approx.hpMs || 400 : 0,
    motion,
    durationMs,
    minSpawnSepDeg: Math.max(approx.minSpawnSepDeg, 2),
    origin: { kind: "kovaaks", map: m.name, mapId: m.id, rules, variant: variant?.id, sce: s.workshop_id, tweak },
  };
}

/** The KovaaK's map as a Lakaim scenario (and, with `variant`, the coach's variant). */
export function kvkSpec(m: KvkMap, variant?: KvkVariant | null): ScenarioSpec {
  return m.sce ? sceSpec(m, m.sce, variant) : approxSpec(m, variant);
}

/** Without the .sce: an approximation from the map's classification. */
function approxSpec(m: KvkMap, variant?: KvkVariant | null): ScenarioSpec {
  const rules: string[] = [];
  const family = familyFor(m);
  const tier = TIER_OF[m.difficulty] ?? "intermediario";
  const base = buildSpec(family, tier);
  const interaction = INTERACTION_OF[m.category] ?? base.interaction;
  rules.push(`base: ${base.name} (${base.subcategory}), at ${m.difficulty}`);
  if (!INTERACTION_OF[m.category]) rules.push(`${m.category}: Lakaim does not move the player; becomes ${base.subcategory}`);

  let radius = base.radiusDeg * (m.difficulty === "Expert" ? DIFF_RADIUS.Expert : 1);
  const size = SIZE_RADIUS[m.target.size];
  if (size) {
    radius = size * (DIFF_RADIUS[m.difficulty] ?? 1);
    rules.push(`${m.target.size} target: ${num(radius)}° radius`);
  } else {
    rules.push(`size "${m.target.size}": keeps the family's, ${num(radius)}°`);
  }

  const motion = motionFor(m, base, tier, interaction, rules);
  let targets = targetsFor(m, base, interaction, rules);

  let hpMs = base.hpMs;
  if (interaction === "hold-kill" && !hpMs) {
    hpMs = buildSpec(motion.kind === "static" ? "relampago" : "esquiva", tier).hpMs;
  }
  if (interaction !== "hold-kill") hpMs = 0;

  let box = base.box;
  let durationMs = base.durationMs;
  let spec: ScenarioSpec = {
    ...base,
    id: kvkScenarioId(m.id),
    name: m.name,
    category: (interaction === "click" ? "clicking" : interaction === "track" ? "tracking" : "switching"),
    subcategory: m.subcategory,
    tier: "kovaaks",
    adaptive: null,
    interaction,
    targets,
    radiusDeg: Math.round(radius * 1000) / 1000,
    hpMs,
    motion,
    blurb: m.summary,
  };

  if (variant) {
    const vr: string[] = [];
    if (variant.radius_scale !== 1) {
      spec.radiusDeg = Math.round(spec.radiusDeg * variant.radius_scale * 1000) / 1000;
      vr.push(`target ×${num(variant.radius_scale)} (${num(spec.radiusDeg)}°)`);
    }
    if (variant.speed_scale !== 1 && "speed" in spec.motion) {
      spec.motion = withSpeed(spec.motion, variant.speed_scale);
      vr.push(`speed ×${num(variant.speed_scale)} (${Math.round(speedOf(spec.motion))}°/s)`);
    }
    if (variant.targets && interaction !== "track") {
      targets = variant.targets;
      spec.targets = targets;
      vr.push(`${targets} target(s)`);
    }
    if (variant.duration_s && variant.duration_s * 1000 !== durationMs) {
      durationMs = variant.duration_s * 1000;
      vr.push(`${variant.duration_s} s`);
    }
    spec = { ...spec, id: `${spec.id}--${variant.id}`, name: variant.name, durationMs };
    rules.push(`coach variant: ${vr.join(", ") || "no change"}${variant.why ? ` — ${variant.why}` : ""}`);
  }

  // many targets need a larger area and a minimum distance between them
  if (spec.targets >= 4) {
    box = { yaw: Math.max(box.yaw, 30), pitch: Math.max(box.pitch, 12) };
    spec.minSpawnSepDeg = Math.max(spec.minSpawnSepDeg, 6);
  }
  spec.box = box;
  spec.origin = { kind: "kovaaks", map: m.name, mapId: m.id, rules, variant: variant?.id };
  return spec;
}
