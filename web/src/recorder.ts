import { getLang } from "./i18n";
// The Lakaim recorder (recorder/, `lakaim-recorder.exe`) runs on the player's PC
// and listens on http://127.0.0.1:47800. The site talks to it directly: record,
// stop, list and download the recording. Then the site uploads the files to the
// server (which hands them to the Sprite), processes them and builds the scenario.

import type { ScenarioSpec } from "./trainer/catalog";
import { apiFetch, currentCode } from "./api";

export const RECORDER = "http://127.0.0.1:47800";
/** the .exe served by the site itself (the Dockerfile builds it from source; the repo is private) */
export const RECORDER_DOWNLOAD = "/download/lakaim-recorder.exe";
/** from this version on, the recorder reopens screen capture when Windows drops it */
/** 0.3.0 keeps the screen in fullscreen; 0.3.2 sees far enemies; 0.3.3 gets the mouse at full rate (no 125 Hz
 * background throttle); 0.3.4 deletes a recording from the site */
export const RECORDER_MIN_VERSION = "0.3.4";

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
  /** recorder 0.3.0+: live health of the screen capture */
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
  /** recorder 0.3.0+: Valorant's display mode, read from its local settings */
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
  if (!res.ok) throw new Error((await res.json().catch(() => ({ error: res.statusText }))).error ?? `recorder: ${res.status}`);
  return res.json();
}

export const recorder = {
  status: () => local<RecorderStatus>("/status"),
  /** recorder 0.3.4+: deletes a recording folder from this PC (never the one being recorded) */
  remove: (name: string) => local<{ deleted: string }>(`/sessions/${encodeURIComponent(name)}`, { method: "DELETE" }),
  start: (body: {
    game: string;
    dpi: number;
    sens: number;
    sens_scale: string;
    enemy_color: string;
    fov_h: number;
    /** recorder 0.3.1+: save what the detector saw in <session>\debug (stays on the PC) */
    debug_frames?: boolean;
    /** free text kept in the recording's manifest: "mode=deathmatch" */
    notes?: string;
  }) =>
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
  /** boxes on screen spots that were HUD in this match (kill feed, health, the weapon in hand) */
  dropped_static?: number;
  dropped_short: number;
  candidates: number;
  boxes?: number;
  dropped_shape?: number;
  /** why the match yielded few (or no) duels, most serious first */
  problems?: Problem[];
  quality?: { screen_s?: number; recording_s?: number; screen_coverage?: number };
  /** the body read of the match (backend/lakaim/body.py) */
  body?: import("./api").BodyRead | null;
  train_maps?: import("./api").TrainMaps | null;
}

/** PUT with upload progress (fetch can't report it) */
function putWithProgress(url: string, body: ArrayBuffer, onBytes: (sent: number) => void): Promise<number> {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open("PUT", url);
    const code = currentCode();
    if (code) x.setRequestHeader("x-lakaim-code", code);
    x.setRequestHeader("x-lakaim-lang", getLang());
    x.upload.onprogress = (e) => onBytes(e.loaded);
    x.onload = () => resolve(x.status);
    x.onerror = () => reject(new Error("the upload was interrupted (network)"));
    x.send(body);
  });
}

/** downloads the recording from the local recorder and uploads it to the server, file by file;
 * `onProgress` gets the fraction of the recording's bytes already sent */
export async function uploadSession(
  s: LocalSession,
  onStep: (msg: string) => void,
  onProgress: (frac: number) => void = () => {},
  mode?: GameMode | null,
): Promise<string> {
  const created = await apiFetch("/api/recordings", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ name: s.name, game: s.game, local_session: s.name, mode: mode ?? undefined, title: localTitles()[s.name] || undefined }),
  });
  if (!created.ok) throw new Error(`the server rejected the recording (${created.status})`);
  const { id } = await created.json();
  const total = s.files.filter((x) => FILES.includes(x.name)).reduce((a, x) => a + x.bytes, 0) || 1;
  let done = 0;
  for (const f of FILES) {
    if (!s.files.some((x) => x.name === f)) continue;
    onStep(`uploading ${f}…`);
    const blob = await fetch(`${RECORDER}/sessions/${encodeURIComponent(s.name)}/${f}`).then((r) => {
      if (!r.ok) throw new Error(`the recorder didn't return ${f}`);
      return r.arrayBuffer();
    });
    const status = await putWithProgress(`/api/recordings/${id}/files/${f}`, blob, (sent) =>
      onProgress(Math.min(1, (done + sent) / total)),
    );
    if (status < 200 || status >= 300) throw new Error(`the server rejected ${f} (${status})`);
    done += blob.byteLength;
    onProgress(Math.min(1, done / total));
  }
  return id;
}

/** Finds the duels. The server works in the background (202) and this polls the
 * stage until it is done; `onProgress` gets the stage and a 0..1 fraction. */
export async function processRecording(
  id: string,
  onProgress: (stage: string, frac: number) => void = () => {},
): Promise<ProcessResult> {
  const url = `/api/recordings/${id}/process`;
  const fail = async (r: Response) => {
    throw new Error((await r.json().catch(() => ({}))).detail ?? `processing failed (${r.status})`);
  };
  const r = await apiFetch(url, { method: "POST" });
  if (r.status === 200) return r.json(); // finished right away
  if (r.status !== 202) return fail(r);
  for (;;) {
    await new Promise((ok) => setTimeout(ok, 500));
    const p = await apiFetch(url);
    if (!p.ok) return fail(p);
    const st = await p.json();
    if (st.status === "error") throw new Error(st.detail ?? "processing failed");
    onProgress(st.stage ?? "", st.progress ?? 0);
    if (st.status === "done") return st as ProcessResult;
  }
}

export async function generateScenario(id: string, focus: string): Promise<ScenarioSpec> {
  const r = await apiFetch(`/api/recordings/${id}/generate`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ focus }),
  });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? `generation failed (${r.status})`);
  return r.json();
}

export async function generatedScenarios(): Promise<ScenarioSpec[]> {
  const r = await apiFetch("/api/scenarios/generated");
  return r.ok ? r.json() : [];
}

/** recorder 0.3.5+: the player's active Valorant crosshair profile, read from the game's settings file
 * (RiotUserSettings.ini → SavedCrosshairProfileData; a file read only). null if not found. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export async function valorantCrosshairProfile(): Promise<any | null> {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const r = await local<{ profile: any | null }>("/crosshair");
  return r.profile ?? null;
}

// ---------------------------------------------------------------- what was played (ADR 0022)

export type GameMode = "deathmatch" | "team_deathmatch" | "competitive" | "unrated" | "swiftplay" | "other";
export const GAME_MODES: GameMode[] = ["deathmatch", "team_deathmatch", "competitive", "unrated", "swiftplay", "other"];

const MODES_KEY = "lakaim.recordingModes";
/** the mode chosen when a recording started, by local session name (this browser only) */
export function localModes(): Record<string, GameMode> {
  try {
    return JSON.parse(localStorage.getItem(MODES_KEY) ?? "{}");
  } catch {
    return {};
  }
}
export function rememberMode(session: string, mode: GameMode) {
  try {
    localStorage.setItem(MODES_KEY, JSON.stringify({ ...localModes(), [session]: mode }));
  } catch {
    /* private window: the mode is chosen again on the row */
  }
}

export interface ServerRecording {
  id: string;
  name?: string;
  /** the player's own name for it ("ranked Ascent, tilted") */
  title?: string | null;
  local_session?: string;
  mode?: GameMode | null;
  summary: DuelSummary | null;
}

/** the recordings already in the player's account */
export async function serverRecordings(): Promise<ServerRecording[]> {
  const r = await apiFetch("/api/recordings");
  return r.ok ? r.json() : [];
}

const TITLES = "lakaim.recTitles";

/** names given on this PC before a recording was sent (keyed by the recorder's session name) */
export function localTitles(): Record<string, string> {
  try {
    return JSON.parse(localStorage.getItem(TITLES) || "{}");
  } catch {
    return {};
  }
}

export function rememberTitle(session: string, title: string) {
  const all = localTitles();
  if (title.trim()) all[session] = title.trim().slice(0, 80);
  else delete all[session];
  try {
    localStorage.setItem(TITLES, JSON.stringify(all));
  } catch {
    /* no storage */
  }
}

export async function nameRecording(id: string, title: string | null): Promise<void> {
  await apiFetch(`/api/recordings/${id}/name`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ title }),
  });
}

/** what to call a recording: its name, else its date */
export function recordingLabel(r: { id: string; title?: string | null }, date: string): string {
  return r.title ? `${r.title} · ${date}` : date;
}

export async function setRecordingMode(id: string, mode: GameMode | null): Promise<void> {
  await apiFetch(`/api/recordings/${id}/mode`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ mode }),
  });
}

/** an already processed recording's result (duels, body read, maps), without processing again */
export async function recordingResult(id: string): Promise<ProcessResult | null> {
  const r = await apiFetch(`/api/recordings/${id}/process`);
  if (!r.ok) return null;
  const j = await r.json();
  return j.status === "done" ? (j as ProcessResult) : null;
}

/** "send the new recordings" outside the Recorder tab (the side coach asks the browser for
 * it): every recording on this PC that is not in the account yet, uploaded and processed
 * one by one. Returns what came in, for the coach to read. */
export async function sendNewRecordings(
  onStep: (msg: string) => void = () => {},
): Promise<{ sent: { id: string; name: string; duels: number }[]; failed: string[]; offline: boolean }> {
  let local: LocalSession[];
  try {
    local = await recorder.sessions();
  } catch {
    return { sent: [], failed: [], offline: true };
  }
  const inAccount = await serverRecordings();
  const done = new Set(inAccount.filter((r) => r.local_session && r.summary).map((r) => r.local_session));
  const pending = local.filter((s) => !done.has(s.name) && s.files.some((f) => f.name === "enemies.parquet"));
  const modes = localModes();
  const sent: { id: string; name: string; duels: number }[] = [];
  const failed: string[] = [];
  for (const [i, s] of pending.entries()) {
    const tag = `${i + 1}/${pending.length}`;
    try {
      onStep(`${tag}: ${s.name}`);
      const id = await uploadSession(s, (m) => onStep(`${tag}: ${m}`), () => {}, modes[s.name] ?? "deathmatch");
      const r = await processRecording(id, (stage) => onStep(`${tag}: ${stage}`));
      sent.push({ id, name: s.name, duels: r.summary?.duels ?? 0 });
    } catch (e) {
      failed.push(`${s.name}: ${(e as Error).message}`);
    }
  }
  return { sent, failed, offline: false };
}
