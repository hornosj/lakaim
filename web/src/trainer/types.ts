// O contrato da sessão entre o navegador e a análise Python (schema 1).
// Tempos em ms, relativos ao início da sessão. Ângulos em graus.
// Mundo: câmera na origem, parede em z = WALL_Z, x à direita, y para cima.

import type { ScenarioSpec } from "./catalog";

// "flick" e "tracking" são o diagnóstico do Lakaim; o resto é "<família>-<nível>"
// do catálogo (catalog.ts), com a especificação inteira em `spec` na sessão.
export type ScenarioId = string;

export type GameSens = "valorant" | "cs2" | "overwatch" | "cm360";

export interface Settings {
  dpi: number;
  game: GameSens;
  sens: number; // sens do jogo, ou cm/360 quando game = "cm360"
  degPerCount: number;
  fovH: number; // FOV horizontal em graus
}

export interface TargetRecord {
  id: number;
  spawn_ms: number;
  end_ms: number | null;
  killed: boolean;
  x: number; // posição na parede (flick: fixa; tracking: posição no spawn)
  y: number;
  z: number;
  r: number; // raio da esfera
}

// Versão do trainer que gravou a sessão. 2 = flick com spawn sorteado a partir
// da mira (antes, num retângulo fixo, previsível). 3 = catálogo paramétrico.
export const TRAINER_VERSION = 3;

export interface SessionPayload {
  schema: 1;
  // por que a sessão foi jogada (avaliação, lição ou prova da trilha, livre)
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
  // [t_ms, dx, dy] em counts do mouse
  mouse: [number, number, number][];
  // [t_ms, "down" | "up", id do alvo atingido ou -1]
  clicks: [number, "down" | "up", number][];
  targets: TargetRecord[];
  // tracking: [t_ms, id, x, y] por quadro
  target_path: [number, number, number, number][];
  // adaptativo: um teste por alvo, [t_ms, valor do parâmetro, 1 sucesso | 0 fracasso]
  adaptive_trace: [number, number, number][];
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
