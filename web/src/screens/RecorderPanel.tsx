import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import {
  generateScenario,
  olderThan,
  processRecording,
  recorder,
  RECORDER_DOWNLOAD,
  RECORDER_MIN_VERSION,
  uploadSession,
  type LocalSession,
  type ProcessResult,
  type RecorderStatus,
} from "../recorder";
import type { ScenarioSpec } from "../trainer/catalog";
import type { Settings } from "../trainer/types";

const FOCUS: { id: string; label: string }[] = [
  { id: "todos", label: "All duels" },
  { id: "lentos", label: "The slow ones" },
  { id: "primeiro_tiro", label: "First shot missed" },
  { id: "overshoot", label: "Overshot the head" },
];

const COLORS = [
  { id: "red", label: "Red (default)", name: "red" },
  { id: "purple", label: "Purple (tritanopia)", name: "purple" },
  { id: "yellow", label: "Yellow (deuteranopia)", name: "yellow" },
];

/** the generator needs at least this many (backend/lakaim/generator.py, MIN_DUELS) */
const MIN_DUELS = 4;
const WHERE_WINDOW = "Valorant Settings → Video → General → Display Mode → Windowed Fullscreen";
const WHERE_COLOR = "Valorant Settings → General → Accessibility → Enemy Highlight Color";

function fmt(v: number | null | undefined, d = 0, unit = "") {
  return v === null || v === undefined || !Number.isFinite(v) ? "—" : `${v.toFixed(d)}${unit}`;
}

function colorName(id: string | null | undefined) {
  return COLORS.find((c) => c.id === id)?.name ?? id ?? "?";
}

/** Live warnings while recording: better to find out mid-match than at the end.
 * `mouseMoving`: the mouse moved since the last poll. In game, moving the mouse turns the
 * camera and produces frames; on an idle desktop there are no frames at all, and that's not an error. */
function liveWarnings(st: RecorderStatus, mouseMoving: boolean): string[] {
  const out: string[] = [];
  const s = st.screen;
  if (!s) {
    if (olderThan(st.version, RECORDER_MIN_VERSION))
      out.push(
        `This recorder (${st.version}) gives up on the screen at the first display mode change (like when Valorant opens in fullscreen). Stop, download the new version from this tab and record again.`,
      );
    return out;
  }
  if (!s.capturing)
    out.push(`Screen capture dropped and the recorder is reopening it${s.last_error ? ` (${s.last_error})` : ""}. ${WHERE_WINDOW}.`);
  else if (mouseMoving && s.since_last_frame_s !== null && s.since_last_frame_s > 4 && (st.elapsed_s ?? 0) > 5)
    out.push(
      `The mouse is moving, but the screen hasn't sent a frame in ${s.since_last_frame_s.toFixed(0)} s. If you're in Valorant, it's probably in exclusive fullscreen: use ${WHERE_WINDOW}.`,
    );
  if ((st.elapsed_s ?? 0) > 60 && s.frames > 0 && s.enemy_boxes === 0)
    out.push(
      `No ${colorName(st.enemy_color)} outline seen so far. Check that this is the right color (${WHERE_COLOR}) and that you're in windowed fullscreen.`,
    );
  return out;
}

function Install({ outdated }: { outdated?: string }) {
  return (
    <div className="rec-install">
      {outdated ? (
        <p className="warn">
          This recorder is version {outdated}. Download {RECORDER_MIN_VERSION} and run it instead: it sees far enemies
          (their outline is only 1 px thick, and older versions missed most of them) and can save debug frames.
        </p>
      ) : (
        <p className="muted">
          The recorder isn't running on this PC. It listens on <code>127.0.0.1:47800</code>, and this page talks to it directly.
        </p>
      )}
      <a className="primary button-link" href={RECORDER_DOWNLOAD} download>
        Download the recorder (Windows, ~10 MB)
      </a>
      <ol className="small">
        <li>
          Open <code>lakaim-recorder.exe</code> and leave the black window open while you play. It isn't digitally signed
          yet: if Windows warns you, click <em>More info → Run anyway</em>.
        </li>
        <li>
          If Chrome asks whether this site can access devices on your local network, allow it: that's the recorder, on this PC.
        </li>
        <li>
          In Valorant, use <strong>windowed fullscreen</strong> ({WHERE_WINDOW}). Exclusive fullscreen doesn't hand the image to
          the recorder.
        </li>
        <li>Pick the same enemy highlight color here as in the game ({WHERE_COLOR}).</li>
      </ol>
      <p className="muted small">
        It reads raw mouse input (Raw Input) and the screen (the same method OBS uses), and only keeps the boxes where the enemy
        outline shows up. No video leaves your PC, and it never touches the game process.
      </p>
    </div>
  );
}

// A build (upload → duels → scenario) outlives the panel: switching tabs or
// starting a scenario unmounts it, and the requests keep running. So the state of
// each build lives here, per local session, and the row reads it back on return
// (and can't start a second build meanwhile, which would upload the recording
// again and save a duplicate scenario).
interface Build {
  focus: string;
  step: string | null;
  /** 0..1 of the whole build: upload 0–60%, duels 60–95%, scenario 95–100% */
  pct: number | null;
  error: string | null;
  result: ProcessResult | null;
  spec: ScenarioSpec | null;
}
const IDLE: Build = { focus: "todos", step: null, pct: null, error: null, result: null, spec: null };
const builds = new Map<string, Build>();
const buildListeners = new Set<() => void>();

function setBuild(name: string, patch: Partial<Build>) {
  builds.set(name, { ...(builds.get(name) ?? IDLE), ...patch });
  buildListeners.forEach((l) => l());
}

function subscribeBuilds(l: () => void) {
  buildListeners.add(l);
  return () => {
    buildListeners.delete(l);
  };
}

function useBuild(name: string): Build {
  return useSyncExternalStore(subscribeBuilds, () => builds.get(name) ?? IDLE);
}

function SessionRow({ s, onPlay }: { s: LocalSession; onPlay(spec: ScenarioSpec): void }) {
  const { focus, step, pct, error, result, spec } = useBuild(s.name);
  const set = (patch: Partial<Build>) => setBuild(s.name, patch);
  const setFocus = (focus: string) => set({ focus });
  const kb = s.files.reduce((a, f) => a + f.bytes, 0) / 1024;
  const hasEnemies = s.files.some((f) => f.name === "enemies.parquet");

  async function run() {
    if (builds.get(s.name)?.step) return; // already building (e.g. started before a tab switch)
    const chosen = focus;
    set({ error: null, spec: null, result: null, step: "uploading the recording…", pct: 0 });
    try {
      const id = await uploadSession(
        s,
        (step) => set({ step }),
        (frac) => set({ pct: 0.6 * frac }),
      );
      set({ step: "finding the duels…", pct: 0.6 });
      const r = await processRecording(id, (stage, frac) => set({ step: `finding the duels: ${stage}…`, pct: 0.6 + 0.35 * frac }));
      set({ result: r });
      if (r.summary.duels < MIN_DUELS) {
        // without enough duels there's no scenario: the explanation (r.problems) is already on screen
        set({ step: null, pct: null });
        return;
      }
      set({ step: "building the scenario…", pct: 0.95 });
      set({ spec: await generateScenario(id, chosen), step: null, pct: null });
    } catch (e) {
      set({ error: (e as Error).message, step: null, pct: null });
    }
  }

  const problems = result?.problems ?? [];
  return (
    <div className="rec-row">
      <div className="rec-head">
        <strong>{s.name}</strong>
        <span className="muted small">
          {s.game ?? "?"} · {colorName(s.enemy_color)} · {kb.toFixed(0)} KB {hasEnemies ? "" : "· no enemy detection"}
        </span>
      </div>
      <div className="rec-actions">
        <select value={focus} disabled={!!step} onChange={(e) => setFocus(e.target.value)} aria-label="Scenario focus">
          {FOCUS.map((f) => (
            <option key={f.id} value={f.id}>
              {f.label}
            </option>
          ))}
        </select>
        <button className="primary" disabled={!!step || !hasEnemies} onClick={run}>
          Build scenario
        </button>
      </div>
      {step && (
        <div className="rec-progress">
          {pct !== null && (
            <span className="bar" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(pct * 100)}>
              <span className="fill" style={{ width: `${Math.max(3, Math.round(pct * 100))}%` }} />
            </span>
          )}
          <p className="muted small pulse">
            {step}
            {pct !== null && ` ${Math.round(pct * 100)}%`}
          </p>
        </div>
      )}
      {error && <p className="error small">{error}</p>}
      {result && (
        <p className="muted small">
          {result.summary.duels} duels (enemies you reacted to) · reaction {fmt(result.summary.reaction_ms, 0, " ms")} · flick{" "}
          {fmt(result.summary.flick_deg, 1, "°")} · head {fmt(result.summary.head_offset_pitch, 1, "°")} from crosshair · first shot on
          body {fmt((result.summary.first_shot_on_body_rate ?? NaN) * 100, 0, "%")}
          {result.quality?.recording_s !== undefined && (
            <>
              {" "}
              · screen for {fmt(result.quality.screen_s, 0, " s")} of {fmt(result.quality.recording_s, 0, " s")}
            </>
          )}
          {result.boxes !== undefined && (
            <>
              {" "}
              · {result.boxes} color boxes, {result.candidates} shaped like a person,{" "}
              {result.dropped_static ?? 0} of them on HUD spots (kill feed, health, weapon) dropped
            </>
          )}
        </p>
      )}
      {problems.length > 0 && (
        <ul className="rec-problems small">
          {problems.map((p) => (
            <li key={p.code} className={result && result.summary.duels >= MIN_DUELS ? "warn" : "error"}>
              {p.message}
            </li>
          ))}
        </ul>
      )}
      {spec && (
        <div className="gen">
          <strong>{spec.name}</strong>
          <ul className="small">
            {spec.source?.rules.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
          <button className="primary" onClick={() => onPlay(spec)}>
            Play now
          </button>
        </div>
      )}
    </div>
  );
}

export default function RecorderPanel({ settings, onPlay }: { settings: Settings; onPlay(spec: ScenarioSpec): void }) {
  const [status, setStatus] = useState<RecorderStatus | null>(null);
  const [offline, setOffline] = useState(false);
  const [sessions, setSessions] = useState<LocalSession[]>([]);
  const [color, setColor] = useState("red");
  const [debugFrames, setDebugFrames] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mouseMoving, setMouseMoving] = useState(false);
  const lastMouse = useRef<number | null>(null);

  async function refresh() {
    try {
      const st = await recorder.status();
      const m = st.recording ? (st.mouse_events ?? 0) : null;
      setMouseMoving(m !== null && lastMouse.current !== null && m > lastMouse.current);
      lastMouse.current = m;
      setStatus(st);
      setOffline(false);
      if (!st.recording) setSessions(await recorder.sessions());
    } catch {
      setOffline(true);
      setStatus(null);
    }
  }

  useEffect(() => {
    refresh();
    const t = window.setInterval(refresh, 1500);
    return () => window.clearInterval(t);
  }, []);

  async function start() {
    setError(null);
    try {
      const sens_scale = settings.game === "cm360" ? "valorant" : settings.game;
      const r = await recorder.start({
        game: "valorant",
        dpi: settings.dpi,
        sens: settings.sens,
        sens_scale,
        enemy_color: color,
        fov_h: 103,
        debug_frames: debugFrames,
      });
      if (r.screen_warning) setError(r.screen_warning);
      refresh();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function stop() {
    try {
      await recorder.stop();
    } catch (e) {
      setError((e as Error).message);
    }
    refresh();
  }

  const outdated = status && olderThan(status.version, RECORDER_MIN_VERSION) ? status.version : undefined;
  const warnings = status?.recording ? liveWarnings(status, mouseMoving) : [];
  return (
    <section className="panel">
      <h3>Recorder</h3>
      {offline && <Install />}
      {status && !status.recording && outdated && <Install outdated={outdated} />}
      {status && !status.recording && status.valorant_window_mode === "fullscreen" && (
        <p className="warn">
          Your Valorant is in <strong>exclusive fullscreen</strong>: Windows cuts the recorder off from the image in that mode. Switch
          to windowed fullscreen ({WHERE_WINDOW}) before recording.
        </p>
      )}
      {status && !status.recording && (
        <div className="rec-start">
          <label>
            Enemy outline color (Valorant Settings → General → Accessibility)
            <select value={color} onChange={(e) => setColor(e.target.value)}>
              {COLORS.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>
          </label>
          {!olderThan(status.version, "0.3.1") && (
            <label className="check small">
              <input type="checkbox" checked={debugFrames} onChange={(e) => setDebugFrames(e.target.checked)} />
              Save debug frames: every 2 s, a small screenshot with what the detector marked (magenta = outline color,
              green = enemy boxes). They stay on this PC, in %LOCALAPPDATA%\lakaim\sessions\&lt;match&gt;\debug.
            </label>
          )}
          <button className="primary" onClick={start}>
            Record a Valorant match
          </button>
          <span className="muted small">
            uses your sens from here ({settings.sens} · {settings.dpi} DPI): it must match your Valorant sens and mouse
            DPI · recorder {status.version}
          </span>
        </div>
      )}
      {status?.recording && (
        <div className="rec-live">
          <span className="dot-live" aria-hidden /> recording {status.session} · {fmt(status.elapsed_s, 0, " s")} ·{" "}
          {status.mouse_events} mouse events · {status.screen_frames ?? 0} frames
          {status.screen && <> · {status.screen.enemy_frames} with a {colorName(status.enemy_color)} enemy</>}
          <button className="ghost" onClick={stop}>
            Stop
          </button>
        </div>
      )}
      {warnings.map((w) => (
        <p key={w} className="warn">
          {w}
        </p>
      ))}
      {error && <p className="error small">{error}</p>}
      {status && !status.recording && (
        <>
          <h4>Recordings on this PC</h4>
          {sessions.length === 0 && <p className="muted small">No recordings yet.</p>}
          {sessions.map((s) => (
            <SessionRow key={s.name} s={s} onPlay={onPlay} />
          ))}
        </>
      )}
    </section>
  );
}
