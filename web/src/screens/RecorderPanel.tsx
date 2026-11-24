import { useEffect, useState } from "react";
import {
  generateScenario,
  processRecording,
  recorder,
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
  { id: "red", label: "Vermelho (padrão)" },
  { id: "purple", label: "Roxo (tritanopia)" },
  { id: "yellow", label: "Amarelo (deuteranopia)" },
];

function fmt(v: number | null | undefined, d = 0, unit = "") {
  return v === null || v === undefined || !Number.isFinite(v) ? "—" : `${v.toFixed(d)}${unit}`;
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
    try {
      setStep("enviando a gravação…");
      const id = await uploadSession(s, setStep);
      setStep("achando os duelos…");
      const r = await processRecording(id);
      setResult(r);
      setStep("gerando o cenário…");
      setSpec(await generateScenario(id, focus));
      setStep(null);
    } catch (e) {
      setError((e as Error).message);
      setStep(null);
    }
  }

  return (
    <div className="rec-row">
      <div className="rec-head">
        <strong>{s.name}</strong>
        <span className="muted small">
          {s.game ?? "?"} · {kb.toFixed(0)} KB {hasEnemies ? "" : "· sem detecção de inimigos"}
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
          {fmt(result.summary.flick_deg, 1, "°")} · cabeça {fmt(result.summary.head_offset_pitch, 1, "°")} da mira ·
          1º tiro no corpo {fmt((result.summary.first_shot_on_body_rate ?? NaN) * 100, 0, "%")} ({result.dropped_hud} elementos de
          HUD descartados)
        </p>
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

  async function refresh() {
    try {
      const st = await recorder.status();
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

  return (
    <section className="panel">
      <h3>Gravador</h3>
      {offline && (
        <div className="muted">
          <p>
            O gravador não está aberto. Rode o <code>lakaim-recorder.exe</code> neste PC: ele ouve em <code>127.0.0.1:47800</code>, e
            esta página conversa com ele direto.
          </p>
          <p className="small">
            Ele lê o mouse cru (Raw Input) e a tela (o mesmo método do OBS), e só guarda as caixas onde o contorno dos inimigos aparece.
            Nenhum vídeo sai do seu PC, e ele não toca no processo do jogo. Jogue em <strong>janela sem borda</strong>: a tela cheia
            exclusiva não é capturada.
          </p>
        </div>
      )}
      {status && !status.recording && (
        <div className="rec-start">
          <label>
            Cor do contorno dos inimigos (Configurações do Valorant → Geral)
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
          <button className="ghost" onClick={stop}>
            Parar
          </button>
        </div>
      )}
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
