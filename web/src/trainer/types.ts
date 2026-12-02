// The session contract between the browser and the Python analysis (schema 1).
// Times in ms, relative to the session start. Angles in degrees.
// World: camera at the origin, wall at z = WALL_Z, x to the right, y up.

import type { ScenarioSpec } from "./catalog";

// "flick" and "tracking" are Lakaim's diagnostic; everything else is "<family>-<tier>"
// from the catalog (catalog.ts), with the full specification in the session's `spec`.
export type ScenarioId = string;

export type GameSens = "valorant" | "cs2" | "overwatch" | "cm360";

export interface Settings {
  dpi: number;
  game: GameSens;
  sens: number; // in-game sens, or cm/360 when game = "cm360"
  degPerCount: number;
  fovH: number; // horizontal FOV in degrees
}

export interface TargetRecord {
  id: number;
  spawn_ms: number;
  end_ms: number | null;
  killed: boolean;
  x: number; // position on the wall (flick: fixed; tracking: position at spawn)
  y: number;
  z: number;
  r: number; // sphere radius
}

// Version of the trainer that recorded the session. 2 = flick with spawns drawn
// relative to the crosshair (before: a fixed, predictable rectangle). 3 = parametric catalog.
export const TRAINER_VERSION = 3;

export interface SessionPayload {
  schema: 1;
  // why the session was played (placement, lesson, path test ("prova"), free play ("livre"))
  context?: { kind: "placement" | "lesson" | "prova" | "livre"; unit?: string };
  trainer_version: number;
  scenario: ScenarioId;
  spec: ScenarioSpec | null;
  started_at: string;
  duration_ms: number;
  settings: {
    dpi: number;
    game: GameSens;
    sens: number;
    deg_per_count: number;
    fov_h: number;
    cm_per_360: number;
  };
  client: {
    user_agent: string;
    input_event: "pointerrawupdate" | "pointermove";
    unadjusted_movement: boolean;
    screen: [number, number];
    device_pixel_ratio: number;
    frames: number;
  };
  // [t_ms, dx, dy] in mouse counts
  mouse: [number, number, number][];
  // [t_ms, "down" | "up", id of the target hit or -1]
  clicks: [number, "down" | "up", number][];
  targets: TargetRecord[];
  // tracking: [t_ms, id, x, y] per frame
  target_path: [number, number, number, number][];
  // adaptive: one trial per target, [t_ms, parameter value, 1 success | 0 failure]
  adaptive_trace: [number, number, number][];
  // a KovaaK's map (.sce): the score this run would have had in KovaaK's (sce.ts kovaaks())
  kovaaks_score?: KovaaksScore;
}

/** A run scored with KovaaK's own rules for its scenario (the .sce's Score* fields). */
export interface KovaaksScore {
  score: number;
  // false when the .sce scores something Lakaim can't reproduce; `notes` says what:
  // "distance" / "mbs" (the player's own movement, worth up to `movementMax` more),
  // "kill-efficiency", "reload", "damage-taken", "variant" (a coach variant), "duration"
  exact: boolean;
  notes: string[];
  movementMax: number;
  kills: number;
  hits: number;
  shots: number;
  damage: number;
}

export const YAW_PER_COUNT: Record<Exclude<GameSens, "cm360">, number> = {
  valorant: 0.07,
  cs2: 0.022,
  overwatch: 0.0066,
};

export function degPerCount(game: GameSens, sens: number, dpi: number): number {
  if (game === "cm360") {
    const countsPer360 = (sens / 2.54) * dpi;
    return 360 / countsPer360;
  }
  return YAW_PER_COUNT[game] * sens;
}

export function cmPer360(dpc: number, dpi: number): number {
  return (360 / dpc / dpi) * 2.54;
}
