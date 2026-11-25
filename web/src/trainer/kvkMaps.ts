// Os mapas do KovaaK's das playlists do jogador (backend/lakaim/coach/kovaaks_maps.json)
// rodando no motor do Lakaim. O .sce do KovaaK's não é público: o que temos é a
// CLASSIFICAÇÃO de cada mapa (categoria, tamanho, movimento e quantidade de
// alvos, dificuldade). A conversão parte da família do Lakaim mais parecida, no
// nível da dificuldade, e troca o que a classificação diz. Cada troca vira uma
// regra escrita no cenário (origin.rules), como no gerador das partidas.

import { buildSpec, families, type Interaction, type Motion, type ScenarioSpec, type Tier } from "./catalog";

export interface KvkMap {
  id: string; // "mapa:<slug>"
  name: string; // o nome exato no KovaaK's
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
}

// Uma variação de um mapa, criada pelo coach (create_map_variant): o mapa de
// base com o alvo, a velocidade, a quantidade ou a duração mudados.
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

// subcategoria do benchmark -> família do Lakaim (Movement e Other não existem no catálogo)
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

// raio do alvo (graus) pelo tamanho, no nível Advanced; o nível escala
const SIZE_RADIUS: Record<string, number> = { tiny: 0.6, small: 0.95, medium: 1.4, large: 2.2 };
const DIFF_RADIUS: Record<string, number> = { Novice: 1.3, Intermediate: 1.12, Advanced: 1, Expert: 0.85 };
const EXPERT_SPEED = 1.15;

const PT = (v: number, d = 2) => v.toFixed(d).replace(".", ",");

export function mapSlug(mapId: string): string {
  return mapId.replace(/^mapa:/, "");
}

export function kvkScenarioId(mapId: string): string {
  return `kvk-${mapSlug(mapId)}`;
}

/** O link que abre o cenário no KovaaK's pela Steam (formato das notas de versão do jogo). */
export function kvkSteamLink(name: string): string {
  return `steam://run/824270/?action=jump-to-scenario;name=${encodeURIComponent(name)}`;
}

function familyFor(m: KvkMap): string {
  const byCat = INTERACTION_OF[m.category];
  const fam = m.lakaim_family ? families().find((f) => f.family === m.lakaim_family) : undefined;
  // a família do classificador vale se a interação bate com a categoria do mapa
  if (fam && (!byCat || fam.interaction === byCat)) return fam.family;
  return SUB_FAMILY[m.subcategory] ?? (m.category === "Tracking" ? "fio" : m.category === "Switching" ? "relampago" : "grade");
}

function speedOf(mo: Motion): number {
  return "speed" in mo ? mo.speed : 0;
}

function withSpeed(mo: Motion, factor: number): Motion {
  return "speed" in mo ? { ...mo, speed: Math.round(mo.speed * factor * 10) / 10 } : mo;
}

/** O movimento que a classificação pede, emprestado da família do Lakaim que tem esse movimento. */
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
      if (want === "3d") rules.push("o movimento 3D vira zigue-zague na parede: o motor do Lakaim não tem profundidade");
      break;
    default:
      rules.push(`movimento "${want}": fica o da família (${base.name})`);
  }
  if (m.difficulty === "Expert") mo = withSpeed(mo, EXPERT_SPEED);
  if (mo.kind === "static") {
    if (want === "static") rules.push("alvos parados");
  } else {
    rules.push(
      `movimento ${mo.kind} a ${Math.round(speedOf(mo))}°/s (o do ${from}${m.difficulty === "Expert" ? ", +15% no Expert" : ""})`,
    );
  }
  return mo;
}

function targetsFor(m: KvkMap, base: ScenarioSpec, interaction: Interaction, rules: string[]): number {
  if (interaction === "track") {
    if (m.target.count !== "1" && m.target.count !== "unknown") rules.push("tracking com um alvo só: o motor mede um alvo por vez");
    return 1;
  }
  // o nome manda quando traz a contagem: "1w3ts", "1wall2targets", "6 targets"
  const named = /\b\d\s*w(?:all)?\s*(\d)\s*t(?:s|argets?)\b/i.exec(m.name) ?? /\b(\d)\s*targets?\b/i.exec(m.name);
  if (named && +named[1] >= 1) {
    const n = Math.min(6, +named[1]);
    rules.push(`${n} alvo(s) ao mesmo tempo (pelo nome do mapa)`);
    return n;
  }
  const c = m.target.count;
  let n = base.targets;
  if (c === "1") n = 1;
  else if (c === "2-3") n = interaction === "hold-kill" || m.target.motion === "static" ? 3 : 2;
  else if (c === "4+") n = interaction === "click" && m.target.motion === "static" ? 5 : 4;
  rules.push(c === "unknown" ? `${n} alvo(s), como na família` : `${n} alvo(s) ao mesmo tempo (o mapa tem ${c})`);
  return n;
}

/** O mapa do KovaaK's como cenário do Lakaim (e, com `variant`, a variação do coach). */
export function kvkSpec(m: KvkMap, variant?: KvkVariant | null): ScenarioSpec {
  const rules: string[] = [];
  const family = familyFor(m);
  const tier = TIER_OF[m.difficulty] ?? "intermediario";
  const base = buildSpec(family, tier);
  const interaction = INTERACTION_OF[m.category] ?? base.interaction;
  rules.push(`base: ${base.name} (${base.subcategory}), no nível ${m.difficulty}`);
  if (!INTERACTION_OF[m.category]) rules.push(`${m.category}: o Lakaim não move o jogador; vira ${base.subcategory}`);

  let radius = base.radiusDeg * (m.difficulty === "Expert" ? DIFF_RADIUS.Expert : 1);
  const size = SIZE_RADIUS[m.target.size];
  if (size) {
    radius = size * (DIFF_RADIUS[m.difficulty] ?? 1);
    rules.push(`alvo ${m.target.size}: ${PT(radius)}° de raio`);
  } else {
    rules.push(`tamanho "${m.target.size}": fica o da família, ${PT(radius)}°`);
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
      vr.push(`alvo ×${PT(variant.radius_scale)} (${PT(spec.radiusDeg)}°)`);
    }
    if (variant.speed_scale !== 1 && "speed" in spec.motion) {
      spec.motion = withSpeed(spec.motion, variant.speed_scale);
      vr.push(`velocidade ×${PT(variant.speed_scale)} (${Math.round(speedOf(spec.motion))}°/s)`);
    }
    if (variant.targets && interaction !== "track") {
      targets = variant.targets;
      spec.targets = targets;
      vr.push(`${targets} alvo(s)`);
    }
    if (variant.duration_s && variant.duration_s * 1000 !== durationMs) {
      durationMs = variant.duration_s * 1000;
      vr.push(`${variant.duration_s} s`);
    }
    spec = { ...spec, id: `${spec.id}--${variant.id}`, name: variant.name, durationMs };
    rules.push(`variação do coach: ${vr.join(", ") || "sem mudança"}${variant.why ? ` — ${variant.why}` : ""}`);
  }

  // muitos alvos pedem área maior e um mínimo de distância entre eles
  if (spec.targets >= 4) {
    box = { yaw: Math.max(box.yaw, 30), pitch: Math.max(box.pitch, 12) };
    spec.minSpawnSepDeg = Math.max(spec.minSpawnSepDeg, 6);
  }
  spec.box = box;
  spec.origin = { kind: "kovaaks", map: m.name, mapId: m.id, rules, variant: variant?.id };
  return spec;
}
