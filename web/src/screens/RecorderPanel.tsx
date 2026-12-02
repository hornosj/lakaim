import BodyCard from "./BodyCard";
import Markdown from "./Markdown";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import {
  GAME_MODES,
  generateScenario,
  localModes,
  olderThan,
  processRecording,
  recorder,
  RECORDER_DOWNLOAD,
  RECORDER_MIN_VERSION,
  recordingResult,
  rememberMode,
  rememberTitle,
  localTitles,
  nameRecording,
  serverRecordings,
  setRecordingMode,
  uploadSession,
  type GameMode,
  type LocalSession,
  type ProcessResult,
  type RecorderStatus,
  type ServerRecording,
} from "../recorder";
import type { ScenarioSpec } from "../trainer/catalog";
import type { Settings } from "../trainer/types";
import { t } from "../i18n";
import { whileWorking } from "../freshness";

// The tables below are built at render time, so they follow the current language.
function focusOptions(): { id: string; label: string }[] {
  return [
    { id: "todos", label: t("Coach decides", "O coach decide") },
    { id: "lentos", label: t("The slow ones", "Os lentos") },
    { id: "primeiro_tiro", label: t("First shot missed", "Primeiro tiro errado") },
    { id: "overshoot", label: t("Overshot the head", "Passou da cabeça") },
  ];
}

export function modeLabel(m: GameMode | null | undefined): string {
  const labels: Record<GameMode, string> = {
    deathmatch: "Deathmatch",
    team_deathmatch: "Team Deathmatch",
    competitive: t("Competitive", "Competitivo"),
    unrated: t("Unrated", "Sem classificação"),
    swiftplay: t("Swiftplay", "Frenético"),
    other: t("Other", "Outro"),
  };
  return m ? labels[m] : t("not set", "não marcado");
}

function ModeSelect({ value, onChange, disabled }: { value: GameMode; onChange(m: GameMode): void; disabled?: boolean }) {
  return (
    <select value={value} disabled={disabled} onChange={(e) => onChange(e.target.value as GameMode)} aria-label={t("What was played", "O que foi jogado")}>
      {GAME_MODES.map((m) => (
        <option key={m} value={m}>
          {modeLabel(m)}
        </option>
      ))}
    </select>
  );
}

function colors() {
  return [
    { id: "red", label: t("Red (default)", "Vermelho (padrão)"), name: t("red", "vermelho") },
    { id: "purple", label: t("Purple (tritanopia)", "Roxo (tritanopia)"), name: t("purple", "roxo") },
    { id: "yellow", label: t("Yellow (deuteranopia)", "Amarelo (deuteranopia)"), name: t("yellow", "amarelo") },
  ];
}

/** the generator needs at least this many (backend/lakaim/generator.py, MIN_DUELS) */
const MIN_DUELS = 4;
const whereWindow = () =>
  t(
    "Valorant Settings → Video → General → Display Mode → Windowed Fullscreen",
    "Configurações do Valorant → Vídeo → Geral → Modo de exibição → Janela sem bordas",
  );
const whereColor = () =>
  t(
    "Valorant Settings → General → Accessibility → Enemy Highlight Color",
    "Configurações do Valorant → Geral → Acessibilidade → Cor de destaque dos inimigos",
  );

function fmt(v: number | null | undefined, d = 0, unit = "") {
  return v === null || v === undefined || !Number.isFinite(v) ? "—" : `${v.toFixed(d)}${unit}`;
}

function colorName(id: string | null | undefined) {
  return colors().find((c) => c.id === id)?.name ?? id ?? "?";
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
        t(
          `This recorder (${st.version}) gives up on the screen at the first display mode change (like when Valorant opens in fullscreen). Stop, download the new version from this tab and record again.`,
          `Este gravador (${st.version}) desiste da tela na primeira troca de modo de tela (como ao abrir o Valorant em tela cheia). Pare, baixe a versão nova nesta aba e grave de novo.`,
        ),
      );
    return out;
  }
  if (!s.capturing)
    out.push(
      t(
        `Screen capture dropped and the recorder is reopening it${s.last_error ? ` (${s.last_error})` : ""}. ${whereWindow()}.`,
        `A captura de tela caiu e o gravador está reabrindo${s.last_error ? ` (${s.last_error})` : ""}. ${whereWindow()}.`,
      ),
    );
  else if (mouseMoving && s.since_last_frame_s !== null && s.since_last_frame_s > 4 && (st.elapsed_s ?? 0) > 5)
    out.push(
      t(
        `The mouse is moving, but the screen hasn't sent a frame in ${s.since_last_frame_s.toFixed(0)} s. If you're in Valorant, it's probably in exclusive fullscreen: use ${whereWindow()}.`,
        `O mouse se mexe, mas a tela não manda quadro há ${s.since_last_frame_s.toFixed(0)} s. Se você está no Valorant, ele deve estar em tela cheia exclusiva: use ${whereWindow()}.`,
      ),
    );
  if ((st.elapsed_s ?? 0) > 60 && s.frames > 0 && s.enemy_boxes === 0)
    out.push(
      t(
        `No ${colorName(st.enemy_color)} outline seen so far. Check that this is the right color (${whereColor()}) and that you're in windowed fullscreen.`,
        `Nenhum contorno ${colorName(st.enemy_color)} visto até agora. Confira se é essa a cor (${whereColor()}) e o modo de janela sem borda.`,
      ),
    );
  return out;
}

function Install({ outdated }: { outdated?: string }) {
  return (
    <div className="rec-install">
      {outdated ? (
        <p className="warn">
          {t(
            `This recorder is version ${outdated}. Download ${RECORDER_MIN_VERSION} and run it instead: it records the mouse at its full rate (older versions got 125 Hz while the game was in front), sees far enemies, and lets you delete recordings from here.`,
            `Este gravador é a versão ${outdated}. Baixe a ${RECORDER_MIN_VERSION} e abra no lugar dela: ela grava o mouse na taxa cheia (as versões antigas pegavam 125 Hz com o jogo na frente), enxerga inimigos distantes e deixa você excluir gravações por aqui.`,
          )}
        </p>
      ) : (
        <p className="muted">
          {t("The recorder isn't running on this PC. It listens on ", "O gravador não está aberto neste PC. Ele ouve em ")}
          <code>127.0.0.1:47800</code>
          {t(", and this page talks to it directly.", ", e esta página conversa com ele direto.")}
        </p>
      )}
      <a className="primary button-link" href={RECORDER_DOWNLOAD} download>
        {t("Download the recorder (Windows, ~10 MB)", "Baixar o gravador (Windows, ~10 MB)")}
      </a>
      <ol className="small">
        <li>
          {t("Open ", "Abra o ")}
          <code>lakaim-recorder.exe</code>
          {t(
            " and leave the black window open while you play. It isn't digitally signed yet: if Windows warns you, click ",
            " e deixe a janela preta aberta enquanto joga. Ele não tem assinatura digital ainda: se o Windows avisar, clique em ",
          )}
          <em>{t("More info → Run anyway", "Mais informações → Executar assim mesmo")}</em>.
        </li>
        <li>
          {t(
            "If Chrome asks whether this site can access devices on your local network, allow it: that's the recorder, on this PC.",
            "Se o Chrome perguntar se este site pode acessar dispositivos da rede local, permita: é o gravador, neste PC.",
          )}
        </li>
        <li>
          {t("In Valorant, use ", "No Valorant, use ")}
          <strong>{t("windowed fullscreen", "janela sem borda")}</strong> ({whereWindow()}).{" "}
          {t("Exclusive fullscreen doesn't hand the image to the recorder.", "A tela cheia exclusiva não entrega a imagem ao gravador.")}
        </li>
        <li>
          {t(
            `Pick the same enemy highlight color here as in the game (${whereColor()}).`,
            `Escolha aqui a mesma cor de destaque dos inimigos do jogo (${whereColor()}).`,
          )}
        </li>
      </ol>
      <p className="muted small">
        {t(
          "It reads raw mouse input (Raw Input) and the screen (the same method OBS uses), and only keeps the boxes where the enemy outline shows up. No video leaves your PC, and it never touches the game process.",
          "Ele lê o mouse cru (Raw Input) e a tela (o mesmo método do OBS), e só guarda as caixas onde o contorno dos inimigos aparece. Nenhum vídeo sai do seu PC, e ele não toca no processo do jogo.",
        )}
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
  mode: GameMode | null;
  step: string | null;
  /** 0..1 of the whole build: upload 0–60%, duels 60–95%, scenario 95–100% */
  pct: number | null;
  error: string | null;
  result: ProcessResult | null;
  spec: ScenarioSpec | null;
}
const IDLE: Build = { focus: "todos", mode: null, step: null, pct: null, error: null, result: null, spec: null };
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

/** uploads and processes a recording (or reuses it, if it is already in the account):
 * the same match uploaded twice would count twice in the dossier */
async function ingest(s: LocalSession, mode: GameMode, uploaded: ServerRecording | undefined): Promise<{ id: string; result: ProcessResult }> {
  const set = (patch: Partial<Build>) => setBuild(s.name, patch);
  if (uploaded?.summary) {
    set({ step: t("already in your account: reading it…", "já está na sua conta: lendo…"), pct: 0.6 });
    if (uploaded.mode !== mode) await setRecordingMode(uploaded.id, mode);
    const r = await recordingResult(uploaded.id);
    if (r) {
      set({ result: r });
      return { id: uploaded.id, result: r };
    }
  }
  set({ step: t("uploading the recording…", "enviando a gravação…"), pct: 0 });
  const id = await uploadSession(
    s,
    (step) => set({ step }),
    (frac) => set({ pct: 0.6 * frac }),
    mode,
  );
  set({ step: t("finding the duels…", "achando os duelos…"), pct: 0.6 });
  const r = await processRecording(id, (stage, frac) => set({ step: t(`finding the duels: ${stage}…`, `achando os duelos: ${stage}…`), pct: 0.6 + 0.35 * frac }));
  set({ result: r });
  return { id, result: r };
}

function rowMode(s: LocalSession, uploaded?: ServerRecording): GameMode {
  return builds.get(s.name)?.mode ?? uploaded?.mode ?? localModes()[s.name] ?? "deathmatch";
}

/** the player's name for a recording (instead of only the date in the file name): kept on this PC
 * before it is sent, and on the server once it is in the account */
function NameField({ session, uploaded, onSaved }: { session: string; uploaded?: ServerRecording; onSaved(): void }) {
  const initial = uploaded?.title ?? localTitles()[session] ?? "";
  const [v, setV] = useState(initial);
  useEffect(() => setV(initial), [initial]);
  function save() {
    if (v.trim() === initial.trim()) return;
    rememberTitle(session, v);
    if (uploaded) nameRecording(uploaded.id, v.trim() || null).then(onSaved, () => undefined);
  }
  return (
    <input
      className="rec-name"
      value={v}
      maxLength={80}
      placeholder={t("Name it (e.g. ranked Ascent, DM after the routine)", "Dê um nome (ex.: ranked Ascent, DM depois da rotina)")}
      aria-label={t("Recording name", "Nome da gravação")}
      onChange={(e) => setV(e.target.value)}
      onBlur={save}
      onKeyDown={(e) => {
        if (e.key === "Enter") (e.target as HTMLInputElement).blur();
      }}
    />
  );
}

function SessionRow({
  s,
  uploaded,
  onPlay,
  canDelete,
  onDeleted,
  onIngested,
}: {
  s: LocalSession;
  uploaded?: ServerRecording;
  onPlay(spec: ScenarioSpec): void;
  canDelete: boolean;
  onDeleted(): void;
  onIngested(): void;
}) {
  const { focus, step, pct, error, result, spec } = useBuild(s.name);
  const mode = rowMode(s, uploaded);
  const [confirming, setConfirming] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  async function remove() {
    try {
      await recorder.remove(s.name);
      onDeleted();
    } catch (e) {
      setDeleteError((e as Error).message);
      setConfirming(false);
    }
  }
  const set = (patch: Partial<Build>) => setBuild(s.name, patch);
  const setFocus = (focus: string) => set({ focus });
  const kb = s.files.reduce((a, f) => a + f.bytes, 0) / 1024;
  const hasEnemies = s.files.some((f) => f.name === "enemies.parquet");

  async function run() {
    if (builds.get(s.name)?.step) return; // already building (e.g. started before a tab switch)
    // the site does not reload itself for a new version while this runs (freshness.ts)
    return whileWorking(build);
  }

  async function build() {
    const chosen = focus;
    set({ error: null, spec: null, result: null, step: t("uploading the recording…", "enviando a gravação…"), pct: 0 });
    try {
      const { id, result: r } = await ingest(s, mode, uploaded);
      onIngested();
      if (r.summary.duels < MIN_DUELS) {
        // without enough duels there's no scenario: the explanation (r.problems) is already on screen
        set({ step: null, pct: null });
        return;
      }
      set({ step: t("building the scenario…", "gerando o cenário…"), pct: 0.95 });
      set({ spec: await generateScenario(id, chosen), step: null, pct: null });
    } catch (e) {
      set({ error: (e as Error).message, step: null, pct: null });
    }
  }

  const problems = result?.problems ?? [];
  return (
    <div className="rec-row">
      <div className="rec-head">
        <NameField session={s.name} uploaded={uploaded} onSaved={onIngested} />
        {(uploaded?.title || localTitles()[s.name]) && <span className="muted small">{s.name}</span>}
        <span className="muted small">
          {s.game ?? "?"} · {colorName(s.enemy_color)} · {kb.toFixed(0)} KB {hasEnemies ? "" : t("· no enemy detection", "· sem detecção de inimigos")}
          {uploaded?.summary && (
            <>
              {" · "}
              <span className="rec-in">{t(`in your account (${uploaded.summary.duels} duels)`, `na sua conta (${uploaded.summary.duels} duelos)`)}</span>
            </>
          )}
        </span>
      </div>
      <div className="rec-actions">
        <ModeSelect
          value={mode}
          disabled={!!step}
          onChange={(m) => {
            setBuild(s.name, { mode: m });
            rememberMode(s.name, m);
            if (uploaded) setRecordingMode(uploaded.id, m).then(onIngested, () => undefined);
          }}
        />
        <select value={focus} disabled={!!step} onChange={(e) => setFocus(e.target.value)} aria-label={t("Scenario focus", "Foco do cenário")}>
          {focusOptions().map((f) => (
            <option key={f.id} value={f.id}>
              {f.label}
            </option>
          ))}
        </select>
        <button className="primary" disabled={!!step || !hasEnemies} onClick={run}>
          {t("Build scenario", "Gerar cenário")}
        </button>
        {canDelete &&
          (confirming ? (
            <span className="rec-confirm small">
              {t("Delete it from this PC for good?", "Excluir de vez deste PC?")}{" "}
              <button className="danger" onClick={remove}>
                {t("Yes, delete", "Sim, excluir")}
              </button>{" "}
              <button className="link" onClick={() => setConfirming(false)}>
                {t("Cancel", "Cancelar")}
              </button>
            </span>
          ) : (
            <button className="link" disabled={!!step} onClick={() => setConfirming(true)}>
              {t("Delete", "Excluir")}
            </button>
          ))}
      </div>
      {deleteError && <p className="error small">{deleteError}</p>}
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
          {t(
            `${result.summary.duels} duels (enemies you reacted to) · reaction ${fmt((result.summary.reaction_ms ?? NaN) / 1000, 2, " s")} · first shot on the body ${fmt((result.summary.first_shot_on_body_rate ?? NaN) * 100, 0, "%")} of the time`,
            `${result.summary.duels} duelos (inimigos a que você reagiu) · reação ${fmt((result.summary.reaction_ms ?? NaN) / 1000, 2, " s")} · 1º tiro no corpo em ${fmt((result.summary.first_shot_on_body_rate ?? NaN) * 100, 0, "%")} das vezes`,
          )}
          {result.quality?.recording_s !== undefined && (
            <>
              {" "}
              {t(
                `· screen for ${fmt(result.quality.screen_s, 0, " s")} of ${fmt(result.quality.recording_s, 0, " s")}`,
                `· tela em ${fmt(result.quality.screen_s, 0, " s")} de ${fmt(result.quality.recording_s, 0, " s")}`,
              )}
            </>
          )}
          {result.boxes !== undefined && (
            <>
              {" "}
              {t(
                `· ${result.boxes} color boxes, ${result.candidates} shaped like a person, ${result.dropped_static ?? 0} of them on HUD spots (kill feed, health, weapon) dropped`,
                `· ${result.boxes} caixas da cor, ${result.candidates} com forma de pessoa, ${result.dropped_static ?? 0} delas em pontos do HUD (kill feed, vida, arma) descartadas`,
              )}
            </>
          )}
        </p>
      )}
      {result?.body && <BodyCard body={result.body} context="match" train={result.train_maps} onPlay={onPlay} />}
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
          {spec.explanation && <div className="small gen-explanation"><Markdown text={spec.explanation} /></div>}
          <ul className="small">
            {spec.source?.rules.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
          <button className="primary" onClick={() => onPlay(spec)}>
            {t("Play now", "Jogar agora")}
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
  const [mode, setMode] = useState<GameMode>("deathmatch");
  const [inAccount, setInAccount] = useState<ServerRecording[]>([]);
  const [ingesting, setIngesting] = useState<string | null>(null);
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

  const loadAccount = () => serverRecordings().then(setInAccount, () => undefined);
  useEffect(() => {
    loadAccount();
  }, []);
  const byLocal = new Map<string, ServerRecording>();
  for (const r of inAccount) if (r.local_session && r.summary && !byLocal.has(r.local_session)) byLocal.set(r.local_session, r);
  const pending = sessions.filter((s) => !byLocal.has(s.name) && s.files.some((f) => f.name === "enemies.parquet"));

  /** "send them all": every recording on this PC that is not in the account yet, one by one,
   * without building scenarios: the dossier and the routine read them together */
  async function ingestAll() {
    if (ingesting) return;
    await whileWorking(async () => {
      for (const [i, s] of pending.entries()) {
        if (builds.get(s.name)?.step) continue;
        setIngesting(t(`sending ${i + 1} of ${pending.length}…`, `enviando ${i + 1} de ${pending.length}…`));
        try {
          await ingest(s, rowMode(s), undefined);
          setBuild(s.name, { step: null, pct: null, error: null });
        } catch (e) {
          setBuild(s.name, { step: null, pct: null, error: (e as Error).message });
        }
        await loadAccount();
      }
      setIngesting(null);
    });
  }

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
        notes: `mode=${mode}`,
      });
      if (r.session) rememberMode(r.session, mode);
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
      <h3>{t("Recorder", "Gravador")}</h3>
      {offline && <Install />}
      {status && !status.recording && outdated && <Install outdated={outdated} />}
      {status && !status.recording && status.valorant_window_mode === "fullscreen" && (
        <p className="warn">
          {t("Your Valorant is in ", "O seu Valorant está em ")}
          <strong>{t("exclusive fullscreen", "tela cheia exclusiva")}</strong>
          {t(
            `: Windows cuts the recorder off from the image in that mode. Switch to windowed fullscreen (${whereWindow()}) before recording.`,
            `: o Windows corta a imagem do gravador nesse modo. Troque para janela sem borda (${whereWindow()}) antes de gravar.`,
          )}
        </p>
      )}
      {status && !status.recording && (
        <div className="rec-start">
          <label>
            {t(
              "Enemy outline color (Valorant Settings → General → Accessibility)",
              "Cor do contorno dos inimigos (Configurações do Valorant → Geral → Acessibilidade)",
            )}
            <select value={color} onChange={(e) => setColor(e.target.value)}>
              {colors().map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t("What you are going to play", "O que você vai jogar")}
            <ModeSelect value={mode} onChange={setMode} />
          </label>
          {!olderThan(status.version, "0.3.1") && (
            <label className="check small">
              <input type="checkbox" checked={debugFrames} onChange={(e) => setDebugFrames(e.target.checked)} />
              {t(
                "Save debug frames: every 2 s, a small screenshot with what the detector marked (magenta = outline color, green = enemy boxes). They stay on this PC, in %LOCALAPPDATA%\\lakaim\\sessions\\<match>\\debug.",
                "Salvar quadros de depuração: a cada 2 s, um print pequeno com o que o detector marcou (magenta = cor do contorno, verde = caixas de inimigo). Eles ficam neste PC, em %LOCALAPPDATA%\\lakaim\\sessions\\<partida>\\debug.",
              )}
            </label>
          )}
          <button className="primary" onClick={start}>
            {t("Record a Valorant match", "Gravar partida de Valorant")}
          </button>
          <span className="muted small">
            {t(
              `uses your sens from here (${settings.sens} · ${settings.dpi} DPI): it must match your Valorant sens and mouse DPI · recorder ${status.version}`,
              `usa a sua sens daqui (${settings.sens} · ${settings.dpi} DPI): ela precisa ser igual à sua sens do Valorant e ao DPI do mouse · gravador ${status.version}`,
            )}
          </span>
        </div>
      )}
      {status?.recording && (
        <div className="rec-live">
          <span className="dot-live" aria-hidden />{" "}
          {t(
            `recording ${status.session ?? ""} · ${fmt(status.elapsed_s, 0, " s")} · ${status.mouse_events ?? ""} mouse events · ${status.screen_frames ?? 0} frames`,
            `gravando ${status.session ?? ""} · ${fmt(status.elapsed_s, 0, " s")} · ${status.mouse_events ?? ""} eventos de mouse · ${status.screen_frames ?? 0} quadros`,
          )}
          {status.screen &&
            t(
              ` · ${status.screen.enemy_frames} with a ${colorName(status.enemy_color)} enemy`,
              ` · ${status.screen.enemy_frames} com inimigo ${colorName(status.enemy_color)}`,
            )}
          <button className="ghost" onClick={stop}>
            {t("Stop", "Parar")}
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
          <h4>{t("Recordings on this PC", "Gravações neste PC")}</h4>
          {sessions.length === 0 && <p className="muted small">{t("No recordings yet.", "Nenhuma gravação ainda.")}</p>}
          {pending.length > 0 && (
            <div className="rec-ingest">
              <button className="primary" disabled={!!ingesting} onClick={ingestAll}>
                {t(`Send all ${pending.length} new recordings`, `Enviar as ${pending.length} gravações novas`)}
              </button>
              <span className="muted small">
                {ingesting ??
                  t(
                    "They go to your account without building scenarios: the Routine tab reads all your matches together.",
                    "Elas vão para a sua conta sem gerar cenário: a aba Rotina lê todas as suas partidas juntas.",
                  )}
              </span>
            </div>
          )}
          {sessions.map((s) => (
            <SessionRow
              key={s.name}
              s={s}
              uploaded={byLocal.get(s.name)}
              onIngested={loadAccount}
              onPlay={onPlay}
              canDelete={!olderThan(status.version, "0.3.4")}
              onDeleted={() => setSessions((all) => all.filter((x) => x.name !== s.name))}
            />
          ))}
        </>
      )}
    </section>
  );
}
