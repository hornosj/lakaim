import { getLang, t } from "./i18n";
import type { SessionPayload } from "./trainer/types";
import type { KvkMap, KvkVariant } from "./trainer/kvkMaps";
import { registerSce, type SceMap } from "./trainer/sce";

// The public site's access code lives in the browser and goes with every call.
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
    /* no storage: only valid in this tab */
  }
  memoryCode = code;
}

let memoryCode = "";

export function apiFetch(url: string, init: RequestInit = {}): Promise<Response> {
  return api(url, init);
}

/** the code that goes with every request (stored, or typed in this tab only) */
export function currentCode(): string {
  return getCode() || memoryCode;
}

function api(url: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const code = currentCode();
  if (code) headers.set("x-lakaim-code", code);
  headers.set("x-lakaim-lang", getLang()); // the coach answers in the interface's language
  return fetch(url, { ...init, headers });
}

export interface Me {
  id: string;
  name: string;
  owner: boolean;
  /** the shared demo account a visitor without a code lands in */
  demo?: boolean;
  /** an account of its own for this browser, created without a code (ADR 0017) */
  guest?: boolean;
}

export async function checkAccess(): Promise<{ required: boolean; ok: boolean; player: Me | null; guests?: boolean }> {
  const res = await api("/api/access");
  return res.ok ? res.json() : { required: false, ok: true, player: null };
}

/** An account of its own for this browser (ADR 0017): the server returns its code
 * once, and it is kept like a personal code. null when the server refuses
 * (too many new accounts from this network, or guests turned off). */
export async function createGuest(): Promise<string | null> {
  try {
    const res = await fetch("/api/guest", { method: "POST" });
    if (!res.ok) return null;
    const body = (await res.json()) as { code?: string };
    if (!body.code) return null;
    setCode(body.code);
    return body.code;
  } catch {
    return null;
  }
}

export function forgetCode() {
  try {
    localStorage.removeItem(CODE_KEY);
  } catch {
    /* ignore */
  }
  memoryCode = "";
}

export interface PlayerRow {
  id: string;
  name: string;
  owner: boolean;
  demo?: boolean;
  revoked: boolean;
  created: string;
  sessions: number;
}

export const admin = {
  async list(): Promise<PlayerRow[]> {
    const r = await api("/api/admin/players");
    if (!r.ok) throw new Error(`couldn't list the players (${r.status})`);
    return r.json();
  },
  async create(name: string): Promise<{ id: string; name: string; code: string }> {
    const r = await api("/api/admin/players", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ name }),
    });
    if (!r.ok) throw new Error(`couldn't create the player (${r.status})`);
    return r.json();
  },
  async revoke(id: string): Promise<void> {
    const r = await api(`/api/admin/players/${encodeURIComponent(id)}/revoke`, { method: "POST" });
    if (!r.ok) throw new Error(`couldn't revoke (${r.status})`);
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

export interface PhaseResult {
  phase: number;
  name: string;
  technique: string;
  why: string;
  interaction: string;
  start_ms: number;
  duration_ms: number;
  targets: number;
  score: Record<string, number | null> | null;
  expired?: number;
  adaptive?: { equilibrium: number | null; param?: string; final?: number | null } | null;
}

export interface Analysis {
  session_id: string;
  scenario: string;
  scenario_name?: string;
  category?: string;
  spec?: { name: string; tier: string; subcategory: string; voltaic: string[]; origin?: { map: string; rules: string[]; sce?: string } } | null;
  quality: {
    input_event: string;
    unadjusted_movement: boolean;
    sample_rate_hz: number;
    warnings: string[];
  };
  score: Record<string, number | null>;
  summary: Record<string, Summary>;
  // a composed scenario (ADR 0016): each phase analyzed on its own
  phases?: PhaseResult[];
  by_distance?: Record<string, Record<string, Summary>>;
  rates?: {
    overshoot_past_edge: number | null;
    undershoot: number | null;
    anticipated: number | null;
    wrong_direction: number | null;
  };
  trials?: FlickTrial[];
  context?: { kind: SessionKind };
  rewards?: Rewards;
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
  /** what the hand did, in the player's terms (backend/lakaim/body.py) */
  body?: BodyRead | null;
  /** against the previous session of the same scenario */
  since_last?: SinceLast | null;
  /** the maps that punish what this hand did wrong (backend/lakaim/handmaps.py) */
  train_maps?: TrainMaps | null;
}

export interface TrainMaps {
  findings: { finding: string; say: string }[];
  maps: {
    name: string;
    id: string;
    subcategory: string;
    trains: string;
    trains_name: string;
    punishes: string | null;
    defect: string | null;
    measured_cost_pct?: number | null;
    at_player_sens?: { typical_move_cm: number; big_move_cm: number; trains: BodyPart; big_moves_need: BodyPart; kind: string } | null;
  }[];
}

export type BodyPart = "fingers" | "wrist" | "arm";

export interface BodyPartRead {
  moves?: number;
  share: number;
  past?: number | null;
  short?: number | null;
  fixed?: number | null;
  clean?: number | null;
  band?: { cm: [number, number | null] };
  speed_cm_s?: [number, number | null];
}

export interface BodyRead {
  cm_per_360?: number | null;
  missing?: string;
  error?: string;
  parts?: { by_part: Partial<Record<BodyPart, BodyPartRead>>; main: BodyPart | null; weakest: BodyPart | null; kind?: "pursuit"; median_cm_s?: number } | null;
  flicks?: { moves: number; past: number; short: number; two_plus_fixes: number | null; habit: "past" | "short" | null } | null;
  reaction?: { median_ms: number; n: number; band: "fast" | "normal" | "slow" } | null;
  tension?: {
    level: "none" | "some" | "several";
    signs: { sign: "shaky_landing" | "stepped_moves" | "tremor_holding"; rate?: number; n?: number; ratio?: number }[];
    loose_click: { mm: number; n: number } | null;
  } | null;
  clicks?: { clicks: number; sliding?: number; hesitating?: number; still_before_ms?: number; before_reaching?: number } | null;
  tracking?: { pattern?: "behind" | "ahead" | "on_it"; turn_ms?: number; strafe_gap_in_heads?: number } | null;
}

export interface SinceLast {
  previous: string;
  changes: { key: string; before: number; after: number; better: boolean; unit: "%" | "ms" | "per_min" | "count" }[];
}

export interface CoachReading {
  status: "pending" | "done" | "error" | "off" | "none" | "limit";
  text?: string | null;
  error?: string | null;
}

export async function fetchCoach(id: string): Promise<CoachReading> {
  const res = await api(`/api/sessions/${encodeURIComponent(id)}/coach`);
  if (!res.ok) throw new Error(`coach unavailable (${res.status})`);
  return res.json();
}

export async function retryCoach(id: string): Promise<CoachReading> {
  const res = await api(`/api/sessions/${encodeURIComponent(id)}/coach`, { method: "POST" });
  if (!res.ok) throw new Error(`coach unavailable (${res.status})`);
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
  if (res.status === 429) throw new Error("the coach has hit today's chat limit for guests; come back tomorrow");
  if (!res.ok) throw new Error(res.status === 503 ? "the coach is turned off" : `the coach didn't reply (${res.status})`);
  return (await res.json()).reply as string;
}

export async function fetchSession(id: string): Promise<Analysis> {
  const res = await api(`/api/sessions/${encodeURIComponent(id)}`);
  if (!res.ok) throw new Error(`session ${id} not found`);
  return res.json();
}

/** What went wrong, in words: the server's JSON detail, never a raw HTML page. */
async function failure(res: Response, what: string): Promise<Error> {
  let detail = "";
  if ((res.headers.get("content-type") ?? "").includes("json")) {
    try {
      detail = String((await res.json()).detail ?? "");
    } catch {
      /* empty body */
    }
  }
  if (!detail && res.status >= 500)
    detail = t("the server is waking up or busy; try again in a few seconds", "o servidor está acordando ou ocupado; tente de novo em alguns segundos");
  return new Error(`${what} (${res.status})${detail ? `: ${detail}` : ""}`);
}

/** Sends a played session. A waking server (5xx) is tried again a few times: the
 * session was played once and must not be lost to a hibernating server. */
export async function uploadSession(payload: SessionPayload): Promise<Analysis> {
  const body = JSON.stringify(payload);
  let last: Error | null = null;
  for (const wait of [0, 3000, 6000]) {
    if (wait) await new Promise((ok) => setTimeout(ok, wait));
    let res: Response;
    try {
      res = await api("/api/sessions", { method: "POST", headers: { "content-type": "application/json" }, body });
    } catch {
      last = new Error(t("no connection to the server", "sem conexão com o servidor"));
      continue;
    }
    if (res.ok) return res.json();
    last = await failure(res, t("the server didn't take the session", "o servidor não recebeu a sessão"));
    if (res.status < 500) break; // a rejected session won't pass by sending it again
  }
  throw last ?? new Error("upload failed");
}

// ------------------------------------------------------------ progress (game.py)

export type SessionKind = "placement" | "lesson" | "prova" | "livre";

export interface Rank {
  index: number;
  name: string;
  voltaic: string;
  next_at: number | null;
}

export interface Skill {
  family: string;
  name: string;
  group: "clicking" | "tracking" | "switching";
  energy: number | null;
  rank: Rank | null;
}

export interface Quest {
  id: string;
  text: string;
  progress: number;
  need: number;
  done: boolean;
}

export interface Achievement {
  id: string;
  name: string;
  desc: string;
  unlocked: boolean;
  at: string | null;
}

export interface Streak {
  days: number;
  today_done: boolean;
  rest_days: string[];
  rest_available: boolean;
}

export interface Fatigue {
  level: number;
  energy_bar: number;
  minutes_today: number;
  message: string;
}

export interface DailyGoal {
  minutes: number;
  done_minutes: number;
  met: boolean;
  options: number[];
}

export interface CollectionItem {
  id: string;
  name: string;
  focus: string | null;
  created_at: string | null;
  plays: number;
  stars: number;
  head_deg: number | null;
  best_equilibrium: number | null;
}

export interface Progress {
  score: number | null;
  rank: Rank | null;
  skills: Skill[];
  provisional: boolean;
  placement: { done: boolean; at: number | null; measured: number; total: number; missing: string[] };
  first_score: { day: string; score: number } | null;
  first_skills: Record<string, number | null> | null;
  history: { day: string; score: number }[];
  xp: { total: number; today: number; week: number };
  daily_goal: DailyGoal;
  streak: Streak;
  fatigue: Fatigue;
  quests: Quest[];
  achievements: Achievement[];
  collection: CollectionItem[];
  week: { base: number | null; now: number | null; pct: number | null };
  bench: { steam_id: string; linked_at: number; energies: Record<string, number | null>; played: number } | null;
  sessions: number;
}

export interface Unit {
  family: string;
  name: string;
  group: string;
  energy: number | null;
  rank: Rank | null;
  tier: "novato" | "intermediario" | "avancado";
  lessons_done: number;
  lessons_needed: number;
  prova_ready: boolean;
  crowns: number;
  plays: number;
  suggested_rank: number;
}

export interface Trail {
  units: Unit[];
  suggested: string[];
  note: string;
}

export interface LeagueRow {
  id: string;
  name: string;
  pct: number | null;
  score: number | null;
  week_xp: number;
  me: boolean;
  position: number;
}

export interface League {
  week_start: string;
  ends: string;
  rows: LeagueRow[];
}

export interface Rewards {
  xp: number;
  xp_today: number;
  score_before: number | null;
  score_after: number | null;
  rank_up: boolean;
  rank: Rank | null;
  placement_done_now: boolean;
  goal_met_now: boolean;
  daily_goal: DailyGoal;
  streak: Streak;
  fatigue: Fatigue;
  quests_done_now: Quest[];
  achievements_new: Achievement[];
}

async function getJson<T>(url: string, what: string): Promise<T> {
  const r = await api(url);
  if (!r.ok) throw new Error(`couldn't load ${what} (${r.status})`);
  return r.json();
}

async function postJson<T>(url: string, body: unknown): Promise<T> {
  const r = await api(url, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body ?? {}),
  });
  if (!r.ok) {
    let msg = `${r.status}`;
    try {
      msg = (await r.json()).detail ?? msg;
    } catch {
      /* body isn't JSON */
    }
    throw new Error(msg);
  }
  return r.json();
}

export const game = {
  progress: () => getJson<Progress>("/api/progress", "your progress"),
  trail: () => getJson<Trail>("/api/trail", "the path"),
  league: () => getJson<League>("/api/league", "the league"),
  setGoal: (minutes: number) => postJson<{ daily_goal_min: number }>("/api/progress/goal", { minutes }),
  linkBench: (account: string) => postJson<{ bench: Progress["bench"] }>("/api/bench", { account }),
  unlinkBench: () => postJson<{ ok: boolean }>("/api/bench/unlink", {}),
};

// ------------------------------------------------- KovaaK's maps

export interface KvkLibrary {
  version: string | null;
  maps: KvkMap[];
}

let libraryCache: Promise<KvkLibrary> | null = null;

/** The maps from the owner's playlists (they don't change during a visit: fetched once). */
export function fetchKvkLibrary(): Promise<KvkLibrary> {
  if (!libraryCache) {
    libraryCache = getJson<KvkLibrary>("/api/kovaaks/maps", "the KovaaK's maps").catch((e) => {
      libraryCache = null;
      throw e;
    });
  }
  return libraryCache;
}

const sceCache = new Map<string, Promise<SceMap>>();

/** A map's real definition (.sce, compacted), registered for the engine (trainer/sce.ts). */
export function fetchSce(workshopId: string): Promise<SceMap> {
  let p = sceCache.get(workshopId);
  if (!p) {
    p = getJson<SceMap>(`/api/kovaaks/sce/${encodeURIComponent(workshopId)}`, "the KovaaK's map").then((m) => {
      registerSce(m);
      return m;
    });
    p.catch(() => sceCache.delete(workshopId));
    sceCache.set(workshopId, p);
  }
  return p;
}

/** The variants the coach made for this player (they change with every chat). */
export function fetchKvkVariants(): Promise<KvkVariant[]> {
  return getJson<KvkVariant[]>("/api/kovaaks/variants", "the coach's variants").catch(() => []);
}

// ---------------------------------------------------------------- dossier and routine (ADR 0022)

export interface DossierGap {
  technique: string;
  name: string;
  gap: number;
  seen_in: number;
  of: number;
  consistent: boolean;
  /** newer matches minus older ones: negative = the gap is closing */
  trend: number | null;
  confidence: "high" | "medium" | "low";
}

export interface Dossier {
  matches: number;
  duels: number;
  modes: Record<string, number>;
  ready: boolean;
  missing: { matches: number; duels: number };
  /** built from recordings the player picked */
  selected?: boolean;
  /** fewer than 3 matches or 150 duels: the routine is a first guess */
  thin?: boolean;
  gaps: DossierGap[];
  focus: DossierGap[];
  hand: (BodyRead & { tension?: { level: string; signs: { sign: string; matches: number }[] } | null }) | null;
}

export interface RoutineBlock {
  kind: "warmup" | "technique" | "drill" | "check" | "game";
  minutes: number;
  technique: string | null;
  cue: string;
  why: string;
  map?: string;
  map_id?: string;
  drill_id?: string;
  name?: string;
  task?: string;
}

export type RoutineVariant = "kovaaks" | "mixed";

export interface Routine {
  id: string;
  /** kovaaks: only KovaaK's maps; mixed: maps plus drills generated for the player */
  variant?: RoutineVariant;
  title: string;
  summary: string;
  explanation?: string;
  focus: { technique: string; why: string }[];
  days: { name: string; minutes: number; blocks: RoutineBlock[] }[];
  check: { map: string; map_id: string; how: string };
  review_when: string;
  per_week: number;
  created_at: string;
  based_on: { matches: number; duels: number; modes: Record<string, number>; recordings?: string[] };
}

export type RoutinePair = Record<RoutineVariant, Routine | null>;

export async function fetchDossier(ids?: string[]): Promise<Dossier> {
  const q = ids ? `?ids=${encodeURIComponent(ids.join(","))}` : "";
  const r = await apiFetch(`/api/dossier${q}`);
  if (!r.ok) throw new Error(`dossier unavailable (${r.status})`);
  return r.json();
}

export async function fetchRoutines(): Promise<RoutinePair> {
  const r = await apiFetch("/api/routine");
  if (!r.ok) return { kovaaks: null, mixed: null };
  const j = await r.json();
  return j.routines ?? { kovaaks: null, mixed: j.routine ?? null };
}

/** builds the two routines (KovaaK's only, and with generated drills) from the picked recordings */
export async function buildRoutines(
  request: string,
  recordings?: string[],
): Promise<{ routines: RoutinePair; errors: Partial<Record<RoutineVariant, string>> }> {
  const r = await apiFetch("/api/routine", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(recordings ? { request, recordings } : { request }),
  });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? `the routine failed (${r.status})`);
  const j = await r.json();
  return { routines: j.routines, errors: j.errors ?? {} };
}

// ---------------------------------------------------------------- the routine's life, KovaaK's, timeline (ADR 0023)

export type RoutineStatus = "built" | "started" | "finished" | "evaluated";

export interface AfterMatch {
  id: string;
  title?: string | null;
  ts: number;
  mode: string | null;
  duels: number;
}

export interface MapProgress {
  scenario: string;
  runs: number;
  first: number;
  best: number;
  last: number;
  change: number | null;
  accuracy_first?: number | null;
  accuracy_last?: number | null;
}

export interface FocusResult {
  technique: string;
  name: string;
  before: { gap: number; seen_in: number; of: number } | null;
  after: { gap: number; seen_in: number; of: number } | null;
  delta: number | null;
  trend: "better" | "worse" | "same" | null;
}

export interface RoutineEvaluation {
  at: number;
  verdict: "worked" | "partly" | "did_not_work" | "not_enough_data";
  confidence: "high" | "medium" | "low";
  before: { matches: number; duels: number };
  after: { matches: number; duels: number };
  after_ids: string[];
  focus: FocusResult[];
  errors_gone: string[];
  errors_new: string[];
  errors_stayed: string[];
  kovaaks: { check: MapProgress | null; maps: MapProgress[]; runs_in_window: number };
  explanation?: string;
}

export interface RoutineLive extends Routine {
  status: RoutineStatus;
  started_ts?: number;
  finished_ts?: number;
  evaluation?: RoutineEvaluation;
  after: AfterMatch[];
  edited_at?: number;
  edit_reason?: string;
}

async function routineCall(id: string, what: string, body?: unknown): Promise<RoutineLive> {
  const r = await apiFetch(`/api/routine/${encodeURIComponent(id)}${what ? `/${what}` : ""}`, {
    method: what ? "POST" : "GET",
    headers: { "content-type": "application/json" },
    body: what ? JSON.stringify(body ?? {}) : undefined,
  });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? `routine (${r.status})`);
  return r.json();
}

export const routineLife = {
  get: (id: string) => routineCall(id, ""),
  start: (id: string) => routineCall(id, "start"),
  finish: (id: string) => routineCall(id, "finish"),
  reopen: (id: string) => routineCall(id, "reopen"),
  evaluate: (id: string, recordings?: string[]) => routineCall(id, "evaluate", recordings ? { recordings } : {}),
};

export interface KvkScenario {
  scenario: string;
  map_id?: string | null;
  techniques?: string[] | null;
  runs: number;
  first_ts: number;
  last_ts: number;
  first: number;
  best: number;
  last: number;
  change: number | null;
  accuracy_last?: number | null;
  series: { ts: number; score: number; accuracy?: number | null }[];
}

export async function fetchKvkRuns(): Promise<{ runs: number; last_ts: number | null; scenarios: KvkScenario[] }> {
  const r = await apiFetch("/api/kovaaks/runs");
  if (!r.ok) return { runs: 0, last_ts: null, scenarios: [] };
  return r.json();
}

/** sends KovaaK's Stats.csv files (picked in the browser) in batches */
export async function importKvkStats(
  files: File[],
  onProgress: (done: number, total: number) => void = () => {},
): Promise<{ added: number; skipped: number; errors: string[] }> {
  const stats = files.filter((f) => /Stats\.csv$/i.test(f.name));
  let added = 0,
    skipped = 0;
  const errors: string[] = [];
  for (let i = 0; i < stats.length; i += 50) {
    const batch = await Promise.all(stats.slice(i, i + 50).map(async (f) => ({ name: f.name, text: await f.text() })));
    const r = await apiFetch("/api/kovaaks/stats", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ files: batch, tz_offset_min: new Date().getTimezoneOffset() }),
    });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? `import failed (${r.status})`);
    const j = await r.json();
    added += j.added;
    skipped += j.skipped;
    errors.push(...(j.errors ?? []));
    onProgress(Math.min(stats.length, i + 50), stats.length);
  }
  return { added, skipped, errors };
}

export interface TimelinePoint {
  id: string;
  title?: string | null;
  ts: number;
  mode: string | null;
  duels: number;
  gaps: Record<string, number>;
  errors: string[];
  hand: { weakest: string | null; clean: Record<string, number>; flick_past?: number; flick_short?: number; reaction_ms?: number };
  first_shot_on_body_rate?: number | null;
}

export interface PeriodErrors {
  from_ts: number;
  to_ts: number;
  matches: number;
  errors: { technique: string; gap: number; seen_in: number; of: number }[];
  gaps: Record<string, number>;
}

export interface Timeline {
  matches: TimelinePoint[];
  techniques: { technique: string; name: string }[];
  then_now: {
    then: PeriodErrors;
    now: PeriodErrors;
    gone: string[];
    stayed: string[];
    new: string[];
    moved: { technique: string; then: number; now: number; delta: number }[];
  } | null;
  kovaaks: { runs: number; last_ts: number | null; scenarios: KvkScenario[] };
  routines: { id: string; variant: string; title: string; built_ts: number | null; started_ts?: number | null; finished_ts?: number | null; verdict?: string | null; focus: string[] }[];
}

export async function fetchTimeline(): Promise<Timeline> {
  const r = await apiFetch("/api/timeline");
  if (!r.ok) throw new Error(`timeline unavailable (${r.status})`);
  return r.json();
}

export interface CoachAction {
  action: "upload_new_recordings" | "import_kovaaks_stats" | "open_tab" | "refresh";
  tab?: string;
  label?: string;
}

/** the side coach: the reply and what it asked the browser to do */
export async function sendCoach(message: string, page?: string, sessionId?: string): Promise<{ reply: string; actions: CoachAction[] }> {
  const res = await apiFetch("/api/chat", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ message, page, session_id: sessionId }),
  });
  if (res.status === 429) throw new Error("the coach has hit today's chat limit for guests; come back tomorrow");
  if (!res.ok) throw new Error(res.status === 503 ? "the coach is turned off" : `the coach didn't reply (${res.status})`);
  const j = await res.json();
  return { reply: j.reply as string, actions: (j.actions ?? []) as CoachAction[] };
}

/** the page's panels reload their data on this (the coach changed something) */
export const REFRESH_EVENT = "lakaim:refresh";
export function refreshPage() {
  window.dispatchEvent(new Event(REFRESH_EVENT));
}
