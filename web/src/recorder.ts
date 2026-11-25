// O gravador do Lakaim (recorder/, `lakaim-recorder.exe`) roda no PC do jogador
// e ouve em http://127.0.0.1:47800. O site conversa com ele direto: gravar,
// parar, listar e baixar a gravação. Depois o site sobe os arquivos para o
// servidor (que repassa ao Sprite), processa e gera o cenário.

import type { ScenarioSpec } from "./trainer/catalog";
import { apiFetch } from "./api";

export const RECORDER = "http://127.0.0.1:47800";
/** o .exe servido pelo próprio site (o Dockerfile compila do código; o repositório é privado) */
export const RECORDER_DOWNLOAD = "/download/lakaim-recorder.exe";
/** a partir desta versão o gravador reabre a captura de tela quando o Windows a derruba */
export const RECORDER_MIN_VERSION = "0.3.0";

export function olderThan(version: string | undefined, ref: string): boolean {
  const a = (version ?? "0").split(".").map((x) => parseInt(x, 10) || 0);
  const b = ref.split(".").map((x) => parseInt(x, 10) || 0);
  for (let i = 0; i < 3; i++) if ((a[i] ?? 0) !== (b[i] ?? 0)) return (a[i] ?? 0) < (b[i] ?? 0);
  return false;
}
const FILES = ["manifest.json", "mouse.parquet", "enemies.parquet", "screen.parquet", "screen_stats.json"];

export interface RecorderStatus {
  version: string;
  recording: boolean;
  game?: string;
  session?: string;
  elapsed_s?: number;
  mouse_events?: number;
  screen_frames?: number | null;
  screen_warning?: string | null;
  /** gravador 0.3.0+: a saúde da captura de tela, ao vivo */
  screen?: {
    capturing: boolean;
    frames: number;
    enemy_frames: number;
    enemy_boxes: number;
    reopens: number;
    since_last_frame_s: number | null;
    last_error: string | null;
  } | null;
  enemy_color?: string | null;
  /** gravador 0.3.0+: o modo de tela do Valorant, lido das configurações locais dele */
  valorant_window_mode?: "fullscreen" | "borderless" | "windowed" | null;
}

export interface LocalSession {
  name: string;
  game: string | null;
  created_unix_ns: number | null;
  enemy_color: string | null;
  files: { name: string; bytes: number }[];
}

async function local<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${RECORDER}${path}`, { ...init, headers: { "content-type": "application/json", ...(init?.headers ?? {}) } });
  if (!res.ok) throw new Error((await res.json().catch(() => ({ error: res.statusText }))).error ?? `gravador: ${res.status}`);
  return res.json();
}

export const recorder = {
  status: () => local<RecorderStatus>("/status"),
  start: (body: { game: string; dpi: number; sens: number; sens_scale: string; enemy_color: string; fov_h: number }) =>
    local<{ session: string; screen_warning: string | null }>("/record/start", { method: "POST", body: JSON.stringify(body) }),
  stop: () => local<{ session: string }>("/record/stop", { method: "POST" }),
  sessions: () => local<LocalSession[]>("/sessions"),
};

export interface DuelSummary {
  duels: number;
  flick_deg?: number | null;
  head_offset_pitch?: number | null;
  head_radius_deg?: number | null;
  enemy_speed_deg_s?: number | null;
  reaction_ms?: number | null;
  anticipated_rate?: number;
  reach_ms?: number | null;
  first_shot_ms?: number | null;
  first_shot_on_body_rate?: number | null;
  overshoot_deg?: number | null;
  likely_kill_rate?: number;
  side_right_rate?: number;
}

export interface Problem {
  code: string;
  message: string;
}

export interface ProcessResult {
  id: string;
  summary: DuelSummary;
  dropped_hud: number;
  dropped_short: number;
  candidates: number;
  boxes?: number;
  dropped_shape?: number;
  /** por que a partida deu poucos (ou nenhum) duelos, do mais grave para o menos */
  problems?: Problem[];
  quality?: { screen_s?: number; recording_s?: number; screen_coverage?: number };
}

/** baixa a gravação do gravador local e sobe para o servidor, arquivo a arquivo */
export async function uploadSession(s: LocalSession, onStep: (msg: string) => void): Promise<string> {
  const created = await apiFetch("/api/recordings", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ name: s.name, game: s.game, local_session: s.name }),
  });
  if (!created.ok) throw new Error(`o servidor recusou a gravação (${created.status})`);
  const { id } = await created.json();
  for (const f of FILES) {
    if (!s.files.some((x) => x.name === f)) continue;
    onStep(`enviando ${f}…`);
    const blob = await fetch(`${RECORDER}/sessions/${encodeURIComponent(s.name)}/${f}`).then((r) => {
      if (!r.ok) throw new Error(`o gravador não entregou ${f}`);
      return r.arrayBuffer();
    });
    const put = await apiFetch(`/api/recordings/${id}/files/${f}`, { method: "PUT", body: blob });
    if (!put.ok) throw new Error(`o servidor recusou ${f} (${put.status})`);
  }
  return id;
}

export async function processRecording(id: string): Promise<ProcessResult> {
  const r = await apiFetch(`/api/recordings/${id}/process`, { method: "POST" });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? `falha ao processar (${r.status})`);
  return r.json();
}

export async function generateScenario(id: string, focus: string): Promise<ScenarioSpec> {
  const r = await apiFetch(`/api/recordings/${id}/generate`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ focus }),
  });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? `falha ao gerar (${r.status})`);
  return r.json();
}

export async function generatedScenarios(): Promise<ScenarioSpec[]> {
  const r = await apiFetch("/api/scenarios/generated");
  return r.ok ? r.json() : [];
}
