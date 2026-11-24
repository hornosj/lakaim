import type { SessionPayload } from "./trainer/types";

// O código de acesso do site público fica no navegador e vai em toda chamada.
const CODE_KEY = "lakaim.code";

export function getCode(): string {
  try {
    return localStorage.getItem(CODE_KEY) ?? "";
  } catch {
    return "";
  }
}

export function setCode(code: string) {
  try {
    localStorage.setItem(CODE_KEY, code);
  } catch {
    /* sem storage: vale só nesta aba */
  }
  memoryCode = code;
}

let memoryCode = "";

export function apiFetch(url: string, init: RequestInit = {}): Promise<Response> {
  return api(url, init);
}

function api(url: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const code = getCode() || memoryCode;
  if (code) headers.set("x-lakaim-code", code);
  return fetch(url, { ...init, headers });
}

export interface Me {
  id: string;
  name: string;
  owner: boolean;
}

export async function checkAccess(): Promise<{ required: boolean; ok: boolean; player: Me | null }> {
  const res = await api("/api/access");
  return res.ok ? res.json() : { required: false, ok: true, player: null };
}

export function forgetCode() {
  try {
    localStorage.removeItem(CODE_KEY);
  } catch {
    /* ignora */
  }
  memoryCode = "";
}

export interface PlayerRow {
  id: string;
  name: string;
  owner: boolean;
  revoked: boolean;
  created: string;
  sessions: number;
}

export const admin = {
  async list(): Promise<PlayerRow[]> {
    const r = await api("/api/admin/players");
    if (!r.ok) throw new Error(`não consegui listar os jogadores (${r.status})`);
    return r.json();
  },
  async create(name: string): Promise<{ id: string; name: string; code: string }> {
    const r = await api("/api/admin/players", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ name }),
    });
    if (!r.ok) throw new Error(`não consegui criar o jogador (${r.status})`);
    return r.json();
  },
  async revoke(id: string): Promise<void> {
    const r = await api(`/api/admin/players/${encodeURIComponent(id)}/revoke`, { method: "POST" });
    if (!r.ok) throw new Error(`não consegui revogar (${r.status})`);
  },
};

export interface Summary {
  n: number;
  median?: number;
  p25?: number;
  p75?: number;
  mean?: number;
}

export interface FlickTrial {
  id: number;
  killed: boolean;
  distance_deg: number;
  target_radius_deg: number;
  reaction_ms: number | null;
  time_to_kill_ms: number | null;
  direction_error_deg: number | null;
  overshoot_deg: number | null;
  overshot_edge: boolean;
  primary_end_error_deg: number | null;
  corrections: number;
  misses: number;
  efficiency: number | null;
}

export interface Analysis {
  session_id: string;
  scenario: string;
  scenario_name?: string;
  category?: string;
  spec?: { name: string; tier: string; subcategory: string; voltaic: string[] } | null;
  quality: {
    input_event: string;
    unadjusted_movement: boolean;
    sample_rate_hz: number;
    warnings: string[];
  };
  score: Record<string, number | null>;
  summary: Record<string, Summary>;
  by_distance?: Record<string, Record<string, Summary>>;
  rates?: {
    overshoot_past_edge: number | null;
    undershoot: number | null;
    anticipated: number | null;
    wrong_direction: number | null;
  };
  trials?: FlickTrial[];
  adaptive?: {
    param: string;
    start: number;
    trials: number;
    reversals: number;
    equilibrium: number | null;
    converged: boolean;
    success_rate: number | null;
    success_rate_after_convergence: number | null;
    trace: [number, number, number][];
  };
  tremor?: { band_power_ratio: number; peak_freq_hz: number; total_quiet_s: number } | null;
}

export interface CoachReading {
  status: "pending" | "done" | "error" | "off" | "none" | "limit";
  text?: string | null;
  error?: string | null;
}

export async function fetchCoach(id: string): Promise<CoachReading> {
  const res = await api(`/api/sessions/${encodeURIComponent(id)}/coach`);
  if (!res.ok) throw new Error(`coach indisponível (${res.status})`);
  return res.json();
}

export async function retryCoach(id: string): Promise<CoachReading> {
  const res = await api(`/api/sessions/${encodeURIComponent(id)}/coach`, { method: "POST" });
  if (!res.ok) throw new Error(`coach indisponível (${res.status})`);
  return res.json();
}

export interface ChatLine {
  role: "player" | "coach";
  text: string;
  at?: string;
}

export async function fetchChat(): Promise<ChatLine[]> {
  const res = await api("/api/chat");
  return res.ok ? res.json() : [];
}

export async function sendChat(message: string, sessionId?: string): Promise<string> {
  const res = await api("/api/chat", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ message, session_id: sessionId }),
  });
  if (res.status === 429) throw new Error("o coach atingiu o limite de conversas de hoje para convidados; volte amanhã");
  if (!res.ok) throw new Error(res.status === 503 ? "o coach está desligado" : `o coach não respondeu (${res.status})`);
  return (await res.json()).reply as string;
}

export async function fetchSession(id: string): Promise<Analysis> {
  const res = await api(`/api/sessions/${encodeURIComponent(id)}`);
  if (!res.ok) throw new Error(`sessão ${id} não encontrada`);
  return res.json();
}

export async function uploadSession(payload: SessionPayload): Promise<Analysis> {
  const res = await api("/api/sessions", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`o servidor recusou a sessão (${res.status}): ${await res.text()}`);
  return res.json();
}
