// Lakaim's scenario catalog: one per category of KovaaK's Voltaic S5 benchmark
// (Clicking, Tracking and Switching, each with three subcategories).
// The NAMES are KovaaK's exact names (e.g. "VT Pasu Novice S5"); the parameters
// belong to Lakaim's engine, which runs in the browser. The internal id
// (family-tier, e.g. "faisca-novato") never changes: sessions and the ruler key on it.

import type { SceMap } from "./sce";
import type { StaircaseConfig } from "./staircase";

export type Category = "clicking" | "tracking" | "switching" | "diagnostico";
export type Tier = "novato" | "intermediario" | "avancado";

// Adaptive mode: a staircase tunes ONE parameter, target by target. Each target is
// a trial: success = killed with no missed shot and within trialTimeoutMs.
export interface AdaptiveSpec extends StaircaseConfig {
  trialTimeoutMs: number;
}

// How the target moves (in angular space: degrees of yaw and pitch).
export type Motion =
  | { kind: "static" }
  // horizontal back-and-forth; flips every [minMs, maxMs] or at the edge; optional vertical bob
  | { kind: "strafe"; speed: number; minMs: number; maxMs: number; bob: number }
  // constant velocity in one direction, bouncing off the edges (predictable)
  | { kind: "linear"; speed: number }
  // direction that turns gradually: smooth curves
  | { kind: "smooth"; speed: number; turn: number }
  // direction that changes abruptly every [minMs, maxMs]
  | { kind: "erratic"; speed: number; minMs: number; maxMs: number };

// click kills; track measures time on target; hold-kill drains health while held until the target dies
export type Interaction = "click" | "track" | "hold-kill";

// Mechanics borrowed from KovaaK's maps (their .sce), so a composed scenario can
// isolate a technique the way those maps do (ADR 0016):
// - lifetimeMs: a target not killed within this time disappears (counts as missed)
//   and another spawns: reaction and committing to the flick;
// - spawnNear: targets spawn in a ring around the CROSSHAIR, [minDeg, maxDeg] away:
//   micro flicks, braking;
// - accuracyWeighted: the score is kills × accuracy, so firing on the way costs: shot timing.
export interface Mechanics {
  lifetimeMs?: number;
  spawnNear?: { minDeg: number; maxDeg: number };
  accuracyWeighted?: boolean;
}

// One phase of a composed scenario: its own interaction, targets, motion and mechanics,
// for `durationMs`. The phases run back to back; their durations add up to the scenario's.
export interface PhaseSpec extends Mechanics {
  name: string;
  technique: string; // the lakaim.techniques id this phase trains
  why: string; // the player's number that led to it, in one sentence
  block?: string; // the composer block it was built from (backend/lakaim/composer.py)
  inspired_by?: string; // the KovaaK's map whose mechanic it borrows
  durationMs: number;
  interaction: Interaction;
  targets: number;
  radiusDeg: number;
  hpMs: number;
  box: { yaw: number; pitch: number };
  minSpawnSepDeg: number;
  motion: Motion;
  spawn?: { kind: "offsets"; offsets: [number, number][]; jitterDeg: number };
  adaptive?: AdaptiveSpec | null;
  // a SCENE phase (backend/lakaim/scenes.py): humanoid bots, walls and scenery, run by the
  // .sce engine (sce.ts); the fields above then describe it for the analysis (head size, motion)
  scene?: SceMap;
}

export interface ScenarioSpec {
  id: string; // family-tier, e.g. "faisca-novato"
  family: string;
  name: string;
  category: Category;
  subcategory: string;
  tier: Tier | "adaptativo" | "gerado" | "kovaaks";
  adaptive: AdaptiveSpec | null;
  // scenario GENERATED from a match's duels: targets spawn at these angles
  // relative to the crosshair (degrees: +yaw right, +pitch up), with a bit of jitter
  spawn?: { kind: "offsets"; offsets: [number, number][]; jitterDeg: number };
  source?: { recordings: string[]; duels: number; focus: string; focus_duels: number; rules: string[]; created_at: string };
  // a KovaaK's map (from the player's playlists) running on Lakaim's engine: an
  // APPROXIMATION from the map's classification, with the rules written out (kvkMaps.ts)
  // `sce`: the map's Workshop id when its .sce is known: the engine runs the real map (sce.ts)
  // `tweak`: a coach variant's scales applied to the real map
  origin?: {
    kind: "kovaaks";
    map: string;
    mapId: string;
    rules: string[];
    variant?: string;
    sce?: string;
    tweak?: { radius: number; speed: number; targets: number | null };
  };
  durationMs: number;
  interaction: Interaction;
  targets: number; // how many at once
  radiusDeg: number; // angular radius of the target
  hpMs: number; // hold-kill: time on target while holding until the target dies
  // spawn area and edges, in degrees from the center of the wall
  box: { yaw: number; pitch: number };
  minSpawnSepDeg: number; // minimum spawn distance between targets (and from the crosshair)
  motion: Motion;
  voltaic: string[]; // benchmark scenarios that train the same skill
  blurb: string;
  // composed scenario (ADR 0016): the phases replace the single-phase fields above while
  // they run; `box` is then the largest of the phases' (the room is built from it)
  phases?: PhaseSpec[];
  lifetimeMs?: number;
  spawnNear?: { minDeg: number; maxDeg: number };
  accuracyWeighted?: boolean;
  // the generator agent's explanation, returned with a drill it just composed (not saved in the spec)
  explanation?: string;
}

interface Family {
  family: string;
  name: string; // the KovaaK's scenario without the tier (e.g. "VT Pasu")
  kvk: Record<Tier, string>; // the exact KovaaK's name at each tier
  category: Exclude<Category, "diagnostico">;
  subcategory: string;
  interaction: Interaction;
  targets: number;
  box: { yaw: number; pitch: number };
  minSpawnSepDeg: number;
  voltaic: string[];
  blurb: string;
  tiers: Record<Tier, { radiusDeg: number; hpMs?: number; motion: Motion }>;
  // adaptive mode starts from the intermediate tier and adapts `adaptive.param`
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
    blurb: "One target that strafes and switches sides. Click it while it moves.",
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
    blurb: "Three static targets on the wall. Click fast and precise; every kill spawns a new one.",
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
    blurb: "Two targets moving in straight lines, bouncing off the edges. Read the path and click ahead of it.",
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
    blurb: "One small target on smooth curves. Hold the click and stay on it.",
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
    blurb: "One target that changes direction abruptly. React and realign fast.",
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
    blurb: "One large target that sweeps the whole wall. Arm control without losing rhythm.",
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
    blurb: "Three static targets that die while you hold the crosshair on them. Keep switching without pause.",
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
    blurb: "Three targets zigzagging away. Catch one, hold until it dies and move to the next.",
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
    blurb: "Three targets bouncing in straight lines. Predictable paths: stay steady while holding and switching.",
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
  { id: "diagnostico", label: "Lakaim Diagnostic" },
  { id: "clicking", label: "Clicking" },
  { id: "tracking", label: "Tracking" },
  { id: "switching", label: "Switching" },
];

export const SCENARIO_DURATION_MS = 60000;

export function buildSpec(family: string, tier: Tier | "adaptativo"): ScenarioSpec {
  const f = FAMILIES.find((x) => x.family === family);
  if (!f) throw new Error(`unknown family: ${family}`);
  if (tier === "adaptativo" && !f.adaptive) throw new Error(`${family} has no adaptive mode`);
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

/** The KovaaK's name from the id ("grade-intermediario" -> "VT 1w3ts Intermediate S5"),
 *  also for sessions recorded before the new names (which stored "Grade Intermediário"). */
export function catalogName(id: string | null | undefined): string | null {
  const cut = (id ?? "").lastIndexOf("-");
  if (cut < 0) return null;
  const fam = FAMILIES.find((f) => f.family === id!.slice(0, cut));
  const tier = id!.slice(cut + 1);
  if (!fam) return null;
  if (tier === "adaptativo") return fam.adaptive ? `${fam.name} Adaptive` : null;
  return (fam.kvk as Record<string, string>)[tier] ?? null;
}
