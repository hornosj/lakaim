// O catálogo de cenários do Lakaim: um por categoria do benchmark Voltaic S5
// do KovaaK's (Clicking, Tracking e Switching, cada um com três categorias).
// Os NOMES são os exatos do KovaaK's (ex.: "VT Pasu Novice S5"); os parâmetros
// são do motor do Lakaim, que roda no navegador. O id interno (família-nível,
// ex.: "faisca-novato") não muda: as sessões e a régua guardam por ele.

import type { StaircaseConfig } from "./staircase";

export type Category = "clicking" | "tracking" | "switching" | "diagnostico";
export type Tier = "novato" | "intermediario" | "avancado";

// Modo adaptativo: uma escada ajusta UM parâmetro, alvo a alvo. Cada alvo é um
// teste: sucesso = abatido sem nenhum tiro errado e em até trialTimeoutMs.
export interface AdaptiveSpec extends StaircaseConfig {
  trialTimeoutMs: number;
}

// Como o alvo se move (no espaço angular: graus de yaw e pitch).
export type Motion =
  | { kind: "static" }
  // vaivém horizontal; inverte a cada [minMs, maxMs] ou na borda; bob vertical opcional
  | { kind: "strafe"; speed: number; minMs: number; maxMs: number; bob: number }
  // velocidade constante numa direção, quicando nas bordas (previsível)
  | { kind: "linear"; speed: number }
  // direção que gira aos poucos: curvas suaves
  | { kind: "smooth"; speed: number; turn: number }
  // direção que muda de repente a cada [minMs, maxMs]
  | { kind: "erratic"; speed: number; minMs: number; maxMs: number };

// clicar mata; segurar mede o tempo na mira; segurar tira vida até matar
export type Interaction = "click" | "track" | "hold-kill";

export interface ScenarioSpec {
  id: string; // família-nível, ex.: "faisca-novato"
  family: string;
  name: string;
  category: Category;
  subcategory: string;
  tier: Tier | "adaptativo" | "gerado" | "kovaaks";
  adaptive: AdaptiveSpec | null;
  // cenário GERADO dos duelos de uma partida: os alvos nascem nesses ângulos
  // relativos à mira (graus: +yaw direita, +pitch cima), com um pouco de variação
  spawn?: { kind: "offsets"; offsets: [number, number][]; jitterDeg: number };
  source?: { recordings: string[]; duels: number; focus: string; focus_duels: number; rules: string[]; created_at: string };
  // mapa do KovaaK's (das playlists do jogador) rodando no motor do Lakaim: uma
  // APROXIMAÇÃO pela classificação do mapa, com as regras escritas (kvkMaps.ts)
  origin?: { kind: "kovaaks"; map: string; mapId: string; rules: string[]; variant?: string };
  durationMs: number;
  interaction: Interaction;
  targets: number; // quantos ao mesmo tempo
  radiusDeg: number; // raio angular do alvo
  hpMs: number; // hold-kill: tempo na mira segurando até o alvo morrer
  // área do sorteio e das bordas, em graus a partir do centro da parede
  box: { yaw: number; pitch: number };
  minSpawnSepDeg: number; // distância mínima entre alvos (e da mira) no sorteio
  motion: Motion;
  voltaic: string[]; // cenários do benchmark que treinam a mesma habilidade
  blurb: string;
}

interface Family {
  family: string;
  name: string; // o cenário do KovaaK's, sem o nível (ex.: "VT Pasu")
  kvk: Record<Tier, string>; // o nome exato no KovaaK's em cada nível
  category: Exclude<Category, "diagnostico">;
  subcategory: string;
  interaction: Interaction;
  targets: number;
  box: { yaw: number; pitch: number };
  minSpawnSepDeg: number;
  voltaic: string[];
  blurb: string;
  tiers: Record<Tier, { radiusDeg: number; hpMs?: number; motion: Motion }>;
  // o modo adaptativo parte do nível intermediário e adapta `adaptive.param`
  adaptive?: AdaptiveSpec;
}

const FAMILIES: Family[] = [
  // ---------------------------------------------------------------- clicking
  {
    family: "faisca",
    name: "VT Pasu",
    kvk: { novato: "VT Pasu Novice S5", intermediario: "VT Pasu Intermediate S5", avancado: "VT Pasu Advanced S5" },
    category: "clicking",
    subcategory: "Dynamic Clicking",
    interaction: "click",
    targets: 1,
    box: { yaw: 30, pitch: 10 },
    minSpawnSepDeg: 8,
    voltaic: ["VT Pasu", "VT Popcorn"],
    blurb: "Um alvo que faz strafe e muda de lado. Clique enquanto ele se move.",
    tiers: {
      novato: { radiusDeg: 1.8, motion: { kind: "strafe", speed: 22, minMs: 500, maxMs: 1300, bob: 1.5 } },
      intermediario: { radiusDeg: 1.4, motion: { kind: "strafe", speed: 36, minMs: 400, maxMs: 1100, bob: 2 } },
      avancado: { radiusDeg: 1.05, motion: { kind: "strafe", speed: 55, minMs: 300, maxMs: 900, bob: 2.5 } },
    },
    adaptive: {
      param: "speed",
      start: 36,
      min: 8,
      max: 140,
      harderIs: "up",
      step: 1.15,
      fineStep: 1.06,
      fineAfter: 4,
      upAfter: 2,
      trialTimeoutMs: 2000,
    },
  },
  {
    family: "grade",
    name: "VT 1w4ts",
    kvk: { novato: "VT 1w4ts Novice S5", intermediario: "VT 1w3ts Intermediate S5", avancado: "VT 1w2ts Advanced S5" },
    category: "clicking",
    subcategory: "Static Clicking",
    interaction: "click",
    targets: 3,
    box: { yaw: 24, pitch: 12 },
    minSpawnSepDeg: 6,
    voltaic: ["VT 1w4ts", "VT ww5t"],
    blurb: "Três alvos parados na parede. Clique rápido e preciso; cada abate nasce outro.",
    tiers: {
      novato: { radiusDeg: 1.6, motion: { kind: "static" } },
      intermediario: { radiusDeg: 1.15, motion: { kind: "static" } },
      avancado: { radiusDeg: 0.8, motion: { kind: "static" } },
    },
  },
  {
    family: "trilho",
    name: "VT Frogtagon",
    kvk: { novato: "VT Frogtagon Novice S5", intermediario: "VT Frogtagon Intermediate S5", avancado: "VT Frogtagon Advanced S5" },
    category: "clicking",
    subcategory: "Linear Clicking",
    interaction: "click",
    targets: 2,
    box: { yaw: 32, pitch: 12 },
    minSpawnSepDeg: 8,
    voltaic: ["VT Frogtagon", "VT Floating Heads"],
    blurb: "Dois alvos em linha reta, quicando nas bordas. Leia a trajetória e clique na frente.",
    tiers: {
      novato: { radiusDeg: 1.6, motion: { kind: "linear", speed: 18 } },
      intermediario: { radiusDeg: 1.2, motion: { kind: "linear", speed: 30 } },
      avancado: { radiusDeg: 0.9, motion: { kind: "linear", speed: 44 } },
    },
  },
  // ---------------------------------------------------------------- tracking
  {
    family: "fio",
    name: "VT PGT",
    kvk: { novato: "VT PGT Novice S5", intermediario: "VT PGT Intermediate S5", avancado: "VT PGT Advanced S5" },
    category: "tracking",
    subcategory: "Precise Tracking",
    interaction: "track",
    targets: 1,
    box: { yaw: 22, pitch: 10 },
    minSpawnSepDeg: 0,
    voltaic: ["VT PGT", "VT Snake Track"],
    blurb: "Um alvo pequeno em curvas suaves. Segure o clique e não saia de cima dele.",
    tiers: {
      novato: { radiusDeg: 0.95, motion: { kind: "smooth", speed: 14, turn: 90 } },
      intermediario: { radiusDeg: 0.72, motion: { kind: "smooth", speed: 20, turn: 120 } },
      avancado: { radiusDeg: 0.52, motion: { kind: "smooth", speed: 27, turn: 150 } },
    },
  },
  {
    family: "vespa",
    name: "VT Aether",
    kvk: { novato: "VT Aether Novice S5", intermediario: "VT Aether Intermediate S5", avancado: "VT Aether Advanced S5" },
    category: "tracking",
    subcategory: "Reactive Tracking",
    interaction: "track",
    targets: 1,
    box: { yaw: 30, pitch: 12 },
    minSpawnSepDeg: 0,
    voltaic: ["VT Aether", "VT Ground"],
    blurb: "Um alvo que muda de direção de repente. Reaja e realinhe rápido.",
    tiers: {
      novato: { radiusDeg: 1.9, motion: { kind: "erratic", speed: 32, minMs: 450, maxMs: 1100 } },
      intermediario: { radiusDeg: 1.55, motion: { kind: "erratic", speed: 46, minMs: 300, maxMs: 850 } },
      avancado: { radiusDeg: 1.25, motion: { kind: "erratic", speed: 64, minMs: 200, maxMs: 650 } },
    },
  },
  {
    family: "orbita",
    name: "VT Raw Control",
    kvk: { novato: "VT Raw Control Novice S5", intermediario: "VT Raw Control Intermediate S5", avancado: "VT Raw Control Advanced S5" },
    category: "tracking",
    subcategory: "Control Tracking",
    interaction: "track",
    targets: 1,
    box: { yaw: 50, pitch: 18 },
    minSpawnSepDeg: 0,
    voltaic: ["VT Raw Control", "VT Controlsphere"],
    blurb: "Um alvo grande que percorre a parede inteira. Controle de braço, sem perder o ritmo.",
    tiers: {
      novato: { radiusDeg: 2.5, motion: { kind: "smooth", speed: 40, turn: 70 } },
      intermediario: { radiusDeg: 2.05, motion: { kind: "smooth", speed: 58, turn: 95 } },
      avancado: { radiusDeg: 1.7, motion: { kind: "smooth", speed: 80, turn: 120 } },
    },
  },
  // ---------------------------------------------------------------- switching
  {
    family: "relampago",
    name: "VT DotTS",
    kvk: { novato: "VT DotTS Novice S5", intermediario: "VT DotTS Intermediate S5", avancado: "VT DotTS Advanced S5" },
    category: "switching",
    subcategory: "Speed Switching",
    interaction: "hold-kill",
    targets: 3,
    box: { yaw: 34, pitch: 13 },
    minSpawnSepDeg: 8,
    voltaic: ["VT DotTS", "VT EddieTS"],
    blurb: "Três alvos parados que morrem com a mira em cima segurando. Troque de alvo sem parar.",
    tiers: {
      novato: { radiusDeg: 1.45, hpMs: 260, motion: { kind: "static" } },
      intermediario: { radiusDeg: 1.1, hpMs: 300, motion: { kind: "static" } },
      avancado: { radiusDeg: 0.82, hpMs: 340, motion: { kind: "static" } },
    },
  },
  {
    family: "esquiva",
    name: "VT FlyTS",
    kvk: { novato: "VT FlyTS Novice S5", intermediario: "VT FlyTS Intermediate S5", avancado: "VT FlyTS Advanced S5" },
    category: "switching",
    subcategory: "Evasive Switching",
    interaction: "hold-kill",
    targets: 3,
    box: { yaw: 32, pitch: 12 },
    minSpawnSepDeg: 8,
    voltaic: ["VT FlyTS", "VT DriftTS"],
    blurb: "Três alvos fugindo em zigue-zague. Pegue, segure até morrer e passe ao próximo.",
    tiers: {
      novato: { radiusDeg: 1.65, hpMs: 420, motion: { kind: "erratic", speed: 22, minMs: 450, maxMs: 1100 } },
      intermediario: { radiusDeg: 1.3, hpMs: 500, motion: { kind: "erratic", speed: 34, minMs: 320, maxMs: 900 } },
      avancado: { radiusDeg: 1.0, hpMs: 580, motion: { kind: "erratic", speed: 48, minMs: 220, maxMs: 700 } },
    },
  },
  {
    family: "ricochete",
    name: "VT Penta Bounce",
    kvk: { novato: "VT Penta Bounce Novice S5", intermediario: "VT Penta Bounce Intermediate S5", avancado: "VT Penta Bounce Advanced S5" },
    category: "switching",
    subcategory: "Stability Switching",
    interaction: "hold-kill",
    targets: 3,
    box: { yaw: 40, pitch: 15 },
    minSpawnSepDeg: 8,
    voltaic: ["VT Penta Bounce", "VT ControlTS"],
    blurb: "Três alvos quicando em linha reta. Trajetória previsível: estabilidade ao segurar e trocar.",
    tiers: {
      novato: { radiusDeg: 1.55, hpMs: 460, motion: { kind: "linear", speed: 20 } },
      intermediario: { radiusDeg: 1.25, hpMs: 540, motion: { kind: "linear", speed: 29 } },
      avancado: { radiusDeg: 1.0, hpMs: 620, motion: { kind: "linear", speed: 40 } },
    },
  },
];

export const TIERS: { id: Tier; label: string; voltaic: string }[] = [
  { id: "novato", label: "Novice", voltaic: "Novice" },
  { id: "intermediario", label: "Intermediate", voltaic: "Intermediate" },
  { id: "avancado", label: "Advanced", voltaic: "Advanced" },
];

export const CATEGORIES: { id: Category; label: string }[] = [
  { id: "diagnostico", label: "Diagnóstico do Lakaim" },
  { id: "clicking", label: "Clicking" },
  { id: "tracking", label: "Tracking" },
  { id: "switching", label: "Switching" },
];

export const SCENARIO_DURATION_MS = 60000;

export function buildSpec(family: string, tier: Tier | "adaptativo"): ScenarioSpec {
  const f = FAMILIES.find((x) => x.family === family);
  if (!f) throw new Error(`família desconhecida: ${family}`);
  if (tier === "adaptativo" && !f.adaptive) throw new Error(`${family} não tem modo adaptativo`);
  const t = f.tiers[tier === "adaptativo" ? "intermediario" : tier];
  return {
    id: `${f.family}-${tier}`,
    family: f.family,
    name: tier === "adaptativo" ? `${f.name} Adaptive` : f.kvk[tier],
    category: f.category,
    subcategory: f.subcategory,
    tier,
    adaptive: tier === "adaptativo" ? f.adaptive! : null,
    durationMs: SCENARIO_DURATION_MS,
    interaction: f.interaction,
    targets: f.targets,
    radiusDeg: t.radiusDeg,
    hpMs: t.hpMs ?? 0,
    box: f.box,
    minSpawnSepDeg: f.minSpawnSepDeg,
    motion: t.motion,
    voltaic: f.voltaic,
    blurb: f.blurb,
  };
}

export function families(): Family[] {
  return FAMILIES;
}

export function familiesOf(category: Category): Family[] {
  return FAMILIES.filter((f) => f.category === category);
}

/** O nome do KovaaK's pelo id ("grade-intermediario" -> "VT 1w3ts Intermediate S5"),
 *  também para sessões gravadas antes dos nomes novos (que guardaram "Grade Intermediário"). */
export function catalogName(id: string | null | undefined): string | null {
  const cut = (id ?? "").lastIndexOf("-");
  if (cut < 0) return null;
  const fam = FAMILIES.find((f) => f.family === id!.slice(0, cut));
  const tier = id!.slice(cut + 1);
  if (!fam) return null;
  if (tier === "adaptativo") return fam.adaptive ? `${fam.name} Adaptive` : null;
  return (fam.kvk as Record<string, string>)[tier] ?? null;
}
