// O catálogo de cenários do Lakaim. São cenários PRÓPRIOS, um por habilidade
// que os benchmarks da Voltaic (KovaaK's S5.5) medem: clicking, tracking e
// switching, cada um com três subcategorias. O campo `voltaic` diz qual cenário
// do benchmark treina a mesma habilidade (é referência, não cópia: os
// parâmetros daqui são do Lakaim).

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
  tier: Tier | "adaptativo" | "gerado";
  adaptive: AdaptiveSpec | null;
  // cenário GERADO dos duelos de uma partida: os alvos nascem nesses ângulos
  // relativos à mira (graus: +yaw direita, +pitch cima), com um pouco de variação
  spawn?: { kind: "offsets"; offsets: [number, number][]; jitterDeg: number };
  source?: { recordings: string[]; duels: number; focus: string; focus_duels: number; rules: string[]; created_at: string };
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
  name: string;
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
    name: "Faísca",
    category: "clicking",
    subcategory: "Dinâmico",
    interaction: "click",
    targets: 1,
    box: { yaw: 30, pitch: 10 },
    minSpawnSepDeg: 8,
    voltaic: ["Pasu", "Popcorn", "domiClick"],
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
    name: "Grade",
    category: "clicking",
    subcategory: "Estático",
    interaction: "click",
    targets: 3,
    box: { yaw: 24, pitch: 12 },
    minSpawnSepDeg: 6,
    voltaic: ["1w4ts", "ww5t"],
    blurb: "Três alvos parados na parede. Clique rápido e preciso; cada abate nasce outro.",
    tiers: {
      novato: { radiusDeg: 1.6, motion: { kind: "static" } },
      intermediario: { radiusDeg: 1.15, motion: { kind: "static" } },
      avancado: { radiusDeg: 0.8, motion: { kind: "static" } },
    },
  },
  {
    family: "trilho",
    name: "Trilho",
    category: "clicking",
    subcategory: "Linear",
    interaction: "click",
    targets: 2,
    box: { yaw: 32, pitch: 12 },
    minSpawnSepDeg: 8,
    voltaic: ["Frogtagon", "Floating Heads"],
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
    name: "Fio",
    category: "tracking",
    subcategory: "Preciso",
    interaction: "track",
    targets: 1,
    box: { yaw: 22, pitch: 10 },
    minSpawnSepDeg: 0,
    voltaic: ["PGT", "Snake Track"],
    blurb: "Um alvo pequeno em curvas suaves. Segure o clique e não saia de cima dele.",
    tiers: {
      novato: { radiusDeg: 0.95, motion: { kind: "smooth", speed: 14, turn: 90 } },
      intermediario: { radiusDeg: 0.72, motion: { kind: "smooth", speed: 20, turn: 120 } },
      avancado: { radiusDeg: 0.52, motion: { kind: "smooth", speed: 27, turn: 150 } },
    },
  },
  {
    family: "vespa",
    name: "Vespa",
    category: "tracking",
    subcategory: "Reativo",
    interaction: "track",
    targets: 1,
    box: { yaw: 30, pitch: 12 },
    minSpawnSepDeg: 0,
    voltaic: ["Aether", "Air Angelic", "Ground"],
    blurb: "Um alvo que muda de direção de repente. Reaja e realinhe rápido.",
    tiers: {
      novato: { radiusDeg: 1.9, motion: { kind: "erratic", speed: 32, minMs: 450, maxMs: 1100 } },
      intermediario: { radiusDeg: 1.55, motion: { kind: "erratic", speed: 46, minMs: 300, maxMs: 850 } },
      avancado: { radiusDeg: 1.25, motion: { kind: "erratic", speed: 64, minMs: 200, maxMs: 650 } },
    },
  },
  {
    family: "orbita",
    name: "Órbita",
    category: "tracking",
    subcategory: "Controle",
    interaction: "track",
    targets: 1,
    box: { yaw: 50, pitch: 18 },
    minSpawnSepDeg: 0,
    voltaic: ["Raw Control", "Controlsphere"],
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
    name: "Relâmpago",
    category: "switching",
    subcategory: "Velocidade",
    interaction: "hold-kill",
    targets: 3,
    box: { yaw: 34, pitch: 13 },
    minSpawnSepDeg: 8,
    voltaic: ["DotTS", "voxTS", "EddieTS"],
    blurb: "Três alvos parados que morrem com a mira em cima segurando. Troque de alvo sem parar.",
    tiers: {
      novato: { radiusDeg: 1.45, hpMs: 260, motion: { kind: "static" } },
      intermediario: { radiusDeg: 1.1, hpMs: 300, motion: { kind: "static" } },
      avancado: { radiusDeg: 0.82, hpMs: 340, motion: { kind: "static" } },
    },
  },
  {
    family: "esquiva",
    name: "Esquiva",
    category: "switching",
    subcategory: "Evasivo",
    interaction: "hold-kill",
    targets: 3,
    box: { yaw: 32, pitch: 12 },
    minSpawnSepDeg: 8,
    voltaic: ["AvasiveTS", "FlyTS"],
    blurb: "Três alvos fugindo em zigue-zague. Pegue, segure até morrer e passe ao próximo.",
    tiers: {
      novato: { radiusDeg: 1.65, hpMs: 420, motion: { kind: "erratic", speed: 22, minMs: 450, maxMs: 1100 } },
      intermediario: { radiusDeg: 1.3, hpMs: 500, motion: { kind: "erratic", speed: 34, minMs: 320, maxMs: 900 } },
      avancado: { radiusDeg: 1.0, hpMs: 580, motion: { kind: "erratic", speed: 48, minMs: 220, maxMs: 700 } },
    },
  },
  {
    family: "ricochete",
    name: "Ricochete",
    category: "switching",
    subcategory: "Estabilidade",
    interaction: "hold-kill",
    targets: 3,
    box: { yaw: 40, pitch: 15 },
    minSpawnSepDeg: 8,
    voltaic: ["ControlTS", "Penta Bounce"],
    blurb: "Três alvos quicando em linha reta. Trajetória previsível: estabilidade ao segurar e trocar.",
    tiers: {
      novato: { radiusDeg: 1.55, hpMs: 460, motion: { kind: "linear", speed: 20 } },
      intermediario: { radiusDeg: 1.25, hpMs: 540, motion: { kind: "linear", speed: 29 } },
      avancado: { radiusDeg: 1.0, hpMs: 620, motion: { kind: "linear", speed: 40 } },
    },
  },
];

export const TIERS: { id: Tier; label: string; voltaic: string }[] = [
  { id: "novato", label: "Novato", voltaic: "Novice" },
  { id: "intermediario", label: "Intermediário", voltaic: "Intermediate" },
  { id: "avancado", label: "Avançado", voltaic: "Advanced" },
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
    name: f.name,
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
