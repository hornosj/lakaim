import type { Analysis, PhaseResult, Summary } from "../api";
import { catalogName, type ScenarioSpec } from "../trainer/catalog";
import { CoachChat, CoachReadingPanel } from "./Coach";
import StaircaseChart from "./StaircaseChart";
import { RewardsPanel } from "./Rewards";

const LABELS: Record<string, { label: string; unit: string; digits?: number }> = {
  reaction_ms: { label: "Reaction (excluding anticipations)", unit: "ms", digits: 0 },
  time_to_kill_ms: { label: "Time to kill", unit: "ms", digits: 0 },
  direction_error_deg: { label: "Direction error on first move", unit: "°", digits: 1 },
  overshoot_deg: { label: "Overshoot (past center)", unit: "°", digits: 2 },
  primary_end_error_deg: { label: "Error at end of flick", unit: "°", digits: 2 },
  corrections: { label: "Corrections per target", unit: "", digits: 1 },
  efficiency: { label: "Path efficiency", unit: "", digits: 2 },
  error_deg: { label: "Mean aim error", unit: "°", digits: 2 },
  reversal_lag_ms: { label: "Realign delay", unit: "ms", digits: 0 },
  lead_deg: { label: "Ahead of (+) or behind (−) the target", unit: "°", digits: 2 },
  switch_ms: { label: "Switch time", unit: "ms", digits: 0 },
};

// by_distance keys are persisted data (Portuguese); only the label shown is translated
const DISTANCE_LABEL: Record<string, string> = {
  "perto (< 10°)": "close (< 10°)",
  "médio (10–25°)": "mid (10–25°)",
  "longe (> 25°)": "far (> 25°)",
};

const PERCENT = new Set(["acerto", "tempo_na_mira", "mira_no_alvo", "disparo", "aproveitamento", "sucesso"]);
const PARAM_UNIT: Record<string, { label: string; unit: string }> = {
  speed: { label: "Target speed", unit: "°/s" },
  radius: { label: "Target size (radius)", unit: "°" },
};

const SCORE_LABELS: Record<string, string> = {
  abates: "Kills",
  acerto: "Accuracy",
  abates_por_minuto: "Kills per minute",
  tempo_na_mira: "Time on target",
  mira_no_alvo: "Crosshair on target",
  disparo: "Holding fire",
  aproveitamento: "Fire efficiency",
  realinhamentos_perdidos: "Missed realigns",
  equilibrio: "Equilibrium",
  fases: "Phases",
  pontos: "Points",
  sucesso: "Success",
  testes: "Trials",
  mudancas_de_direcao: "Direction changes",
};

// the techniques of backend/lakaim/techniques.py, as the player reads them
const TECHNIQUE_LABEL: Record<string, string> = {
  reaction: "Reaction",
  flick_start: "Flick start",
  braking: "Braking",
  commit: "Committing to the flick",
  micro: "Micro-adjustment",
  shot_timing: "Shot timing",
  vertical: "Vertical control",
  placement: "Crosshair placement",
  strafe_follow: "Following a strafe",
  grip: "Light grip",
  smooth_tracking: "Smooth tracking",
  switching: "Target switching",
  arm_control: "Arm control",
};

function phaseResult(p: PhaseResult): string {
  const sc = p.score ?? {};
  const parts: string[] = [];
  if (typeof sc.abates === "number") parts.push(`${sc.abates} kills`);
  if (typeof sc.acerto === "number") parts.push(`${Math.round(sc.acerto * 100)}% accuracy`);
  if (typeof sc.pontos === "number") parts.push(`${sc.pontos} points`);
  if (typeof sc.tempo_na_mira === "number") parts.push(`${Math.round(sc.tempo_na_mira * 100)}% on target`);
  if (typeof sc.aproveitamento === "number") parts.push(`${Math.round(sc.aproveitamento * 100)}% of firing on target`);
  if (typeof p.expired === "number" && p.expired > 0) parts.push(`${p.expired} got away`);
  if (p.adaptive?.equilibrium != null) parts.push(`settled at ${p.adaptive.equilibrium.toFixed(2)}°`);
  return parts.join(" · ") || "—";
}

const TIER_LABEL: Record<string, string> = {
  novato: "Novice",
  intermediario: "Intermediate",
  avancado: "Advanced",
  adaptativo: "Adaptive",
  gerado: "Generated",
  kovaaks: "KovaaK's map",
};

function fmt(v: number | undefined | null, digits = 1) {
  return v === undefined || v === null || !Number.isFinite(v) ? "—" : v.toFixed(digits);
}

function SummaryCard({ name, s }: { name: string; s: Summary }) {
  const meta = LABELS[name] ?? { label: name, unit: "" };
  return (
    <div className="card">
      <span className="card-label">{meta.label}</span>
      <span className="card-value">
        {fmt(s.median, meta.digits)}
        <small>{meta.unit}</small>
      </span>
      <span className="card-range">
        p25 {fmt(s.p25, meta.digits)} · p75 {fmt(s.p75, meta.digits)} · n {s.n}
      </span>
    </div>
  );
}

function Rate({ label, value, hint }: { label: string; value: number | null; hint: string }) {
  return (
    <div className="card">
      <span className="card-label">{label}</span>
      <span className="card-value">{value === null || value === undefined ? "—" : `${Math.round(value * 100)}%`}</span>
      <span className="card-range">{hint}</span>
    </div>
  );
}

export default function Results({
  analysis,
  onAgain,
  onPlay,
}: {
  analysis: Analysis;
  onAgain(): void;
  onPlay?(spec: ScenarioSpec): void;
}) {
  const { score, summary, quality } = analysis;
  return (
    <main className="results">
      {analysis.rewards && <RewardsPanel r={analysis.rewards} />}
      <section className="panel">
        <h2>
          {analysis.spec
            ? `${catalogName(analysis.scenario) ?? analysis.spec.name} · ${TIER_LABEL[analysis.spec.tier] ?? analysis.spec.tier}`
            : analysis.scenario === "flick"
              ? "Flick"
              : "Tracking"}
        </h2>
        {analysis.spec && (
          <p className="muted small">
            {analysis.category} · {analysis.spec.subcategory} · Voltaic S5: {analysis.spec.voltaic.join(", ")}
          </p>
        )}
        {analysis.spec?.origin && (
          <details className="map-rules">
            <summary className="muted small">
              {analysis.spec.origin.sce
                ? `${analysis.spec.origin.map}, from its KovaaK's file: you don't walk here, and the score isn't comparable to KovaaK's`
                : `An approximation of ${analysis.spec.origin.map} in the Lakaim engine: the score isn't comparable to KovaaK's`}
            </summary>
            <ul className="small muted">
              {analysis.spec.origin.rules.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </details>
        )}
        <div className="score-row">
          {Object.entries(score).map(([k, v]) => (
            <div key={k} className="score">
              <span>{SCORE_LABELS[k] ?? k.replace(/_/g, " ")}</span>
              <strong>
                {typeof v !== "number"
                  ? "—"
                  : k === "equilibrio" && analysis.adaptive
                    ? `${v.toFixed(1)} ${PARAM_UNIT[analysis.adaptive.param]?.unit ?? ""}`
                    : PERCENT.has(k)
                    ? `${Math.round(v * 100)}%`
                    : Number.isInteger(v)
                      ? v
                      : v.toFixed(1)}
              </strong>
            </div>
          ))}
        </div>
        <p className="muted small">
          Input: {quality.input_event} · {quality.unadjusted_movement ? "raw mouse" : "with OS acceleration"} ·{" "}
          {Math.round(quality.sample_rate_hz)} Hz
        </p>
        {quality.warnings.map((w) => (
          <p key={w} className="warn">
            {w}
          </p>
        ))}
      </section>

      {analysis.adaptive && (
        <section className="panel">
          <h3>The staircase</h3>
          <p className="muted small">
            {analysis.adaptive.converged
              ? `The difficulty adjusted to you: the equilibrium is where you hit ~70% of targets. It's your result in this mode (the score stays near 70% on purpose). ${analysis.adaptive.reversals} reversals in ${analysis.adaptive.trials} trials; success after settling: ${Math.round((analysis.adaptive.success_rate_after_convergence ?? 0) * 100)}%.`
              : `The staircase hasn't settled yet (${analysis.adaptive.reversals} reversals in ${analysis.adaptive.trials} trials): the equilibrium needs at least 6. Play again to get the number.`}
          </p>
          <StaircaseChart
            trace={analysis.adaptive.trace}
            equilibrium={analysis.adaptive.equilibrium}
            unit={PARAM_UNIT[analysis.adaptive.param]?.unit ?? ""}
            label={PARAM_UNIT[analysis.adaptive.param]?.label ?? analysis.adaptive.param}
          />
        </section>
      )}

      {analysis.phases && analysis.phases.length > 0 && (
        <section className="panel">
          <h3>Phases</h3>
          <table className="small phases">
            <thead>
              <tr>
                <th>Phase</th>
                <th>Trains</th>
                <th>Result</th>
                <th>Why it is here</th>
              </tr>
            </thead>
            <tbody>
              {analysis.phases.map((p) => (
                <tr key={p.phase}>
                  <td>
                    {p.phase}. {p.name}
                  </td>
                  <td>{TECHNIQUE_LABEL[p.technique] ?? p.technique}</td>
                  <td>{phaseResult(p)}</td>
                  <td className="muted">{p.why}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <section className="cards">
        {Object.entries(summary ?? {}).map(([k, s]) => (
          <SummaryCard key={k} name={k} s={s} />
        ))}
      </section>

      {analysis.rates && analysis.rates.anticipated !== undefined && (
        <section className="cards">
          <Rate
            label="Anticipation"
            value={analysis.rates.anticipated}
            hint="flicks that started under 100 ms: a guess, not a reaction"
          />
          <Rate label="Past the edge" value={analysis.rates.overshoot_past_edge} hint="the flick went through the target" />
          <Rate label="Fell short" value={analysis.rates.undershoot} hint="the flick stopped before the edge" />
          <Rate label="Wrong direction" value={analysis.rates.wrong_direction} hint="started more than 45° off the target" />
        </section>
      )}

      {analysis.by_distance && (
        <section className="panel">
          <h3>By target distance</h3>
          <table>
            <thead>
              <tr>
                <th>Distance</th>
                <th>Targets</th>
                <th>Reaction</th>
                <th>Overshoot</th>
                <th>Corrections</th>
                <th>Time to kill</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(analysis.by_distance).map(([bin, m]) => (
                <tr key={bin}>
                  <td>{DISTANCE_LABEL[bin] ?? bin}</td>
                  <td>{m.time_to_kill_ms?.n ?? 0}</td>
                  <td>{fmt(m.reaction_ms?.median, 0)} ms</td>
                  <td>{fmt(m.overshoot_deg?.median, 2)}°</td>
                  <td>{fmt(m.corrections?.median, 1)}</td>
                  <td>{fmt(m.time_to_kill_ms?.median, 0)} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <CoachReadingPanel sessionId={analysis.session_id} onPlay={onPlay} />
      <CoachChat sessionId={analysis.session_id} onPlay={onPlay} />

      <button className="primary" onClick={onAgain} style={{ marginTop: 4 }}>
        Train again
      </button>
    </main>
  );
}
