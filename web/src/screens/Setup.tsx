import type { GameSens, ScenarioId, Settings } from "../trainer/types";
import { cmPer360, degPerCount } from "../trainer/types";

const GAMES: { id: GameSens; label: string }[] = [
  { id: "valorant", label: "Valorant" },
  { id: "cs2", label: "CS2 / Apex" },
  { id: "overwatch", label: "Overwatch" },
  { id: "cm360", label: "cm/360 direto" },
];

const SCENARIOS: { id: ScenarioId; title: string; text: string }[] = [
  { id: "flick", title: "Flick", text: "Um alvo por vez em pontos aleatórios. Mede reação, direção, overshoot e correções." },
  { id: "tracking", title: "Tracking", text: "Um alvo que muda de direção. Mede tempo na mira, erro e atraso ao realinhar." },
];

interface Props {
  settings: Settings;
  error?: string;
  onChange(s: Settings): void;
  onStart(s: ScenarioId): void;
}

export default function Setup({ settings, error, onChange, onStart }: Props) {
  function update(patch: Partial<Settings>) {
    const next = { ...settings, ...patch };
    next.degPerCount = degPerCount(next.game, next.sens, next.dpi);
    onChange(next);
  }

  const valid = settings.dpi > 0 && settings.sens > 0 && settings.fovH >= 60 && settings.fovH <= 130;
  const cm = valid ? cmPer360(settings.degPerCount, settings.dpi) : NaN;

  return (
    <main className="setup">
      <section className="panel">
        <h2>Sua sensibilidade</h2>
        <p className="muted">Use a mesma do seu jogo: o Lakaim mede o seu braço, não o do jogo.</p>
        <div className="fields">
          <label>
            DPI do mouse
            <input type="number" min={100} step={50} value={settings.dpi} onChange={(e) => update({ dpi: Number(e.target.value) })} />
          </label>
          <label>
            Jogo
            <select value={settings.game} onChange={(e) => update({ game: e.target.value as GameSens })}>
              {GAMES.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            {settings.game === "cm360" ? "cm/360" : "Sens no jogo"}
            <input type="number" min={0.01} step={0.01} value={settings.sens} onChange={(e) => update({ sens: Number(e.target.value) })} />
          </label>
          <label>
            FOV horizontal
            <input type="number" min={60} max={130} value={settings.fovH} onChange={(e) => update({ fovH: Number(e.target.value) })} />
          </label>
        </div>
        <p className="muted small">{Number.isFinite(cm) ? `${cm.toFixed(1)} cm/360` : "Preencha os campos"}</p>
      </section>

      {error && <p className="error">{error}</p>}

      <section className="scenarios">
        {SCENARIOS.map((s) => (
          <button key={s.id} className="scenario" disabled={!valid} onClick={() => onStart(s.id)}>
            <strong>{s.title}</strong>
            <span>{s.text}</span>
            <em>40 segundos</em>
          </button>
        ))}
      </section>
      <p className="muted small">
        Funciona melhor no Chrome ou no Edge, que leem o mouse cru (sem a aceleração do Windows). Esc interrompe a sessão.
      </p>
    </main>
  );
}
