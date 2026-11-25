import { useEffect, useRef, useState } from "react";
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
  { id: "todos", label: "Todos os duelos" },
  { id: "lentos", label: "Os lentos" },
  { id: "primeiro_tiro", label: "Primeiro tiro errado" },
  { id: "overshoot", label: "Passou da cabeça" },
];

const COLORS = [
  { id: "red", label: "Vermelho (padrão)", pt: "vermelho" },
  { id: "purple", label: "Roxo (tritanopia)", pt: "roxo" },
  { id: "yellow", label: "Amarelo (deuteranopia)", pt: "amarelo" },
];

/** o gerador precisa de pelo menos isto (backend/lakaim/generator.py, MIN_DUELS) */
const MIN_DUELS = 4;
const WHERE_WINDOW = "Configurações do Valorant → Vídeo → Modo de exibição → Janela sem bordas";
const WHERE_COLOR = "Configurações do Valorant → Geral → Acessibilidade → cor de destaque dos inimigos";

function fmt(v: number | null | undefined, d = 0, unit = "") {
  return v === null || v === undefined || !Number.isFinite(v) ? "—" : `${v.toFixed(d)}${unit}`;
}

function colorPt(id: string | null | undefined) {
  return COLORS.find((c) => c.id === id)?.pt ?? id ?? "?";
}

/** Os avisos ao vivo durante a gravação: melhor saber no meio da partida do que no fim.
 * `mouseMoving`: o mouse mexeu desde a última consulta. No jogo, mexer o mouse gira a
 * câmera e gera quadros; na área de trabalho parada não há quadro nenhum, e isso não é erro. */
function liveWarnings(st: RecorderStatus, mouseMoving: boolean): string[] {
  const out: string[] = [];
  const s = st.screen;
  if (!s) {
    if (olderThan(st.version, RECORDER_MIN_VERSION))
      out.push(
        `Este gravador (${st.version}) desiste da tela na primeira troca de modo de tela (como ao abrir o Valorant em tela cheia). Pare, baixe a versão nova nesta aba e grave de novo.`,
      );
    return out;
  }
  if (!s.capturing)
    out.push(`A captura de tela caiu e o gravador está reabrindo${s.last_error ? ` (${s.last_error})` : ""}. ${WHERE_WINDOW}.`);
  else if (mouseMoving && s.since_last_frame_s !== null && s.since_last_frame_s > 4 && (st.elapsed_s ?? 0) > 5)
    out.push(
      `O mouse se mexe, mas a tela não manda quadro há ${s.since_last_frame_s.toFixed(0)} s. Se você está no Valorant, ele deve estar em tela cheia exclusiva: use ${WHERE_WINDOW}.`,
    );
  if ((st.elapsed_s ?? 0) > 60 && s.frames > 0 && s.enemy_boxes === 0)
    out.push(
      `Nenhum contorno ${colorPt(st.enemy_color)} visto até agora. Confira se é essa a cor (${WHERE_COLOR}) e o modo de janela sem borda.`,
    );
  return out;
}

function Install({ outdated }: { outdated?: string }) {
  return (
    <div className="rec-install">
      {outdated ? (
        <p className="warn">
          Este gravador é a versão {outdated}, que perde a tela quando o Valorant entra em tela cheia (foi o que deixou a
          primeira partida sem nenhum duelo). Baixe a {RECORDER_MIN_VERSION} e abra no lugar dela.
        </p>
      ) : (
        <p className="muted">
          O gravador não está aberto neste PC. Ele ouve em <code>127.0.0.1:47800</code>, e esta página conversa com ele direto.
        </p>
      )}
      <a className="primary button-link" href={RECORDER_DOWNLOAD} download>
        Baixar o gravador (Windows, ~10 MB)
      </a>
      <ol className="small">
        <li>
          Abra o <code>lakaim-recorder.exe</code> e deixe a janela preta aberta enquanto joga. Ele não tem assinatura digital
          ainda: se o Windows avisar, clique em <em>Mais informações → Executar assim mesmo</em>.
        </li>
        <li>
          Se o Chrome perguntar se este site pode acessar dispositivos da rede local, permita: é o gravador, neste PC.
        </li>
        <li>
          No Valorant, use <strong>janela sem borda</strong> ({WHERE_WINDOW}). A tela cheia exclusiva não entrega a imagem ao
          gravador.
        </li>
        <li>Escolha aqui a mesma cor de destaque dos inimigos do jogo ({WHERE_COLOR}).</li>
      </ol>
      <p className="muted small">
        Ele lê o mouse cru (Raw Input) e a tela (o mesmo método do OBS), e só guarda as caixas onde o contorno dos inimigos
        aparece. Nenhum vídeo sai do seu PC, e ele não toca no processo do jogo.
      </p>
    </div>
  );
}

function SessionRow({ s, onPlay }: { s: LocalSession; onPlay(spec: ScenarioSpec): void }) {
  const [focus, setFocus] = useState("todos");
  const [step, setStep] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ProcessResult | null>(null);
  const [spec, setSpec] = useState<ScenarioSpec | null>(null);
  const kb = s.files.reduce((a, f) => a + f.bytes, 0) / 1024;
  const hasEnemies = s.files.some((f) => f.name === "enemies.parquet");

  async function run() {
    setError(null);
    setSpec(null);
    setResult(null);
    try {
      setStep("enviando a gravação…");
      const id = await uploadSession(s, setStep);
      setStep("achando os duelos…");
      const r = await processRecording(id);
      setResult(r);
      if (r.summary.duels < MIN_DUELS) {
        // sem duelos bastantes não há cenário: a explicação (r.problems) já está na tela
        setStep(null);
        return;
      }
      setStep("gerando o cenário…");
      setSpec(await generateScenario(id, focus));
      setStep(null);
    } catch (e) {
      setError((e as Error).message);
      setStep(null);
    }
  }

  const problems = result?.problems ?? [];
  return (
    <div className="rec-row">
      <div className="rec-head">
        <strong>{s.name}</strong>
        <span className="muted small">
          {s.game ?? "?"} · {colorPt(s.enemy_color)} · {kb.toFixed(0)} KB {hasEnemies ? "" : "· sem detecção de inimigos"}
        </span>
      </div>
      <div className="rec-actions">
        <select value={focus} onChange={(e) => setFocus(e.target.value)} aria-label="Foco do cenário">
          {FOCUS.map((f) => (
            <option key={f.id} value={f.id}>
              {f.label}
            </option>
          ))}
        </select>
        <button className="primary" disabled={!!step || !hasEnemies} onClick={run}>
          Gerar cenário
        </button>
      </div>
      {step && <p className="muted small pulse">{step}</p>}
      {error && <p className="error small">{error}</p>}
      {result && (
        <p className="muted small">
          {result.summary.duels} duelos · reação {fmt(result.summary.reaction_ms, 0, " ms")} · flick{" "}
          {fmt(result.summary.flick_deg, 1, "°")} · cabeça {fmt(result.summary.head_offset_pitch, 1, "°")} da mira · 1º tiro no
          corpo {fmt((result.summary.first_shot_on_body_rate ?? NaN) * 100, 0, "%")}
          {result.quality?.recording_s !== undefined && (
            <>
              {" "}
              · tela em {fmt(result.quality.screen_s, 0, " s")} de {fmt(result.quality.recording_s, 0, " s")}
            </>
          )}
          {result.boxes !== undefined && (
            <>
              {" "}
              · {result.boxes} caixas da cor, {result.candidates} com forma de pessoa, {result.dropped_hud} de HUD descartadas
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
            Jogar agora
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
      const r = await recorder.start({ game: "valorant", dpi: settings.dpi, sens: settings.sens, sens_scale, enemy_color: color, fov_h: 103 });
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
      <h3>Gravador</h3>
      {offline && <Install />}
      {status && !status.recording && outdated && <Install outdated={outdated} />}
      {status && !status.recording && status.valorant_window_mode === "fullscreen" && (
        <p className="warn">
          O seu Valorant está em <strong>tela cheia exclusiva</strong>: o Windows corta a imagem do gravador nesse modo. Troque
          para janela sem borda ({WHERE_WINDOW}) antes de gravar.
        </p>
      )}
      {status && !status.recording && (
        <div className="rec-start">
          <label>
            Cor do contorno dos inimigos (Configurações do Valorant → Geral → Acessibilidade)
            <select value={color} onChange={(e) => setColor(e.target.value)}>
              {COLORS.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>
          </label>
          <button className="primary" onClick={start}>
            Gravar partida de Valorant
          </button>
          <span className="muted small">
            usa a sua sens daqui ({settings.sens} · {settings.dpi} DPI) · gravador {status.version}
          </span>
        </div>
      )}
      {status?.recording && (
        <div className="rec-live">
          <span className="dot-live" aria-hidden /> gravando {status.session} · {fmt(status.elapsed_s, 0, " s")} ·{" "}
          {status.mouse_events} eventos de mouse · {status.screen_frames ?? 0} quadros
          {status.screen && <> · {status.screen.enemy_frames} com inimigo {colorPt(status.enemy_color)}</>}
          <button className="ghost" onClick={stop}>
            Parar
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
          <h4>Gravações neste PC</h4>
          {sessions.length === 0 && <p className="muted small">Nenhuma gravação ainda.</p>}
          {sessions.map((s) => (
            <SessionRow key={s.name} s={s} onPlay={onPlay} />
          ))}
        </>
      )}
    </section>
  );
}
