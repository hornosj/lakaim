import type { SessionPayload } from "./trainer/types";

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
  scenario: "flick" | "tracking";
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
  tremor?: { band_power_ratio: number; peak_freq_hz: number; total_quiet_s: number } | null;
}

export async function fetchSession(id: string): Promise<Analysis> {
  const res = await fetch(`/api/sessions/${encodeURIComponent(id)}`);
  if (!res.ok) throw new Error(`sessão ${id} não encontrada`);
  return res.json();
}

export async function uploadSession(payload: SessionPayload): Promise<Analysis> {
  const res = await fetch("/api/sessions", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`o servidor recusou a sessão (${res.status}): ${await res.text()}`);
  return res.json();
}
