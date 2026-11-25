import type { Analysis, Summary } from "../api";
import { catalogName, type ScenarioSpec } from "../trainer/catalog";
import { CoachChat, CoachReadingPanel } from "./Coach";
import StaircaseChart from "./StaircaseChart";
import { RewardsPanel } from "./Rewards";

const LABELS: Record<string, { label: string; unit: string; digits?: number }> = {
  reaction_ms: { label: "Reação (sem as antecipadas)", unit: "ms", digits: 0 },
  time_to_kill_ms: { label: "Tempo até o abate", unit: "ms", digits: 0 },
  direction_error_deg: { label: "Erro de direção no 1º movimento", unit: "°", digits: 1 },
  overshoot_deg: { label: "Overshoot (além do centro)", unit: "°", digits: 2 },
  primary_end_error_deg: { label: "Erro ao fim do flick", unit: "°", digits: 2 },
  corrections: { label: "Correções por alvo", unit: "", digits: 1 },
  efficiency: { label: "Eficiência do trajeto", unit: "", digits: 2 },
  error_deg: { label: "Erro médio de mira", unit: "°", digits: 2 },
  reversal_lag_ms: { label: "Atraso ao realinhar", unit: "ms", digits: 0 },
  lead_deg: { label: "À frente (+) ou atrás (−) do alvo", unit: "°", digits: 2 },
  switch_ms: { label: "Tempo de troca", unit: "ms", digits: 0 },
};

const PERCENT = new Set(["acerto", "tempo_na_mira", "mira_no_alvo", "disparo", "aproveitamento", "sucesso"]);
const PARAM_UNIT: Record<string, { label: string; unit: string }> = {
  speed: { label: "Velocidade do alvo", unit: "°/s" },
  radius: { label: "Tamanho do alvo (raio)", unit: "°" },
};

const SCORE_LABELS: Record<string, string> = {
  abates: "Abates",
  acerto: "Acerto",
  abates_por_minuto: "Abates por minuto",
  tempo_na_mira: "Tempo na mira",
  mira_no_alvo: "Mira no alvo",
  disparo: "Segurando o clique",
  aproveitamento: "Aproveitamento",
  realinhamentos_perdidos: "Realinhamentos perdidos",
  equilibrio: "Equilíbrio",
  sucesso: "Sucesso",
  testes: "Testes",
  mudancas_de_direcao: "Mudanças de direção",
};

const TIER_LABEL: Record<string, string> = {
  novato: "Novato",
  intermediario: "Intermediário",
  avancado: "Avançado",
  adaptativo: "Adaptativo",
  gerado: "Gerado",
  kovaaks: "Mapa do KovaaK's",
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
              Aproximação de {analysis.spec.origin.map} no motor do Lakaim: o placar não se compara com o do KovaaK's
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
          Entrada: {quality.input_event} · {quality.unadjusted_movement ? "mouse cru" : "com aceleração do SO"} ·{" "}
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
          <h3>A escada</h3>
          <p className="muted small">
            {analysis.adaptive.converged
              ? `A dificuldade se ajustou a você: o equilíbrio é onde você acerta ~70% dos alvos. Ele é o seu resultado neste modo (o placar fica perto de 70% de propósito). ${analysis.adaptive.reversals} inversões em ${analysis.adaptive.trials} testes; sucesso depois de assentar: ${Math.round((analysis.adaptive.success_rate_after_convergence ?? 0) * 100)}%.`
              : `A escada ainda não assentou (${analysis.adaptive.reversals} inversões em ${analysis.adaptive.trials} testes): o equilíbrio precisa de pelo menos 6. Jogue de novo para ter o número.`}
          </p>
          <StaircaseChart
            trace={analysis.adaptive.trace}
            equilibrium={analysis.adaptive.equilibrium}
            unit={PARAM_UNIT[analysis.adaptive.param]?.unit ?? ""}
            label={PARAM_UNIT[analysis.adaptive.param]?.label ?? analysis.adaptive.param}
          />
        </section>
      )}

      <section className="cards">
        {Object.entries(summary).map(([k, s]) => (
          <SummaryCard key={k} name={k} s={s} />
        ))}
      </section>

      {analysis.rates && analysis.rates.anticipated !== undefined && (
        <section className="cards">
          <Rate
            label="Antecipação"
            value={analysis.rates.anticipated}
            hint="flicks que saíram antes de 100 ms: aposta, não reação"
          />
          <Rate label="Passou da borda" value={analysis.rates.overshoot_past_edge} hint="o flick atravessou o alvo" />
          <Rate label="Ficou curto" value={analysis.rates.undershoot} hint="o flick parou antes da borda" />
          <Rate label="Direção errada" value={analysis.rates.wrong_direction} hint="saiu a mais de 45° do alvo" />
        </section>
      )}

      {analysis.by_distance && (
        <section className="panel">
          <h3>Por distância do alvo</h3>
          <table>
            <thead>
              <tr>
                <th>Distância</th>
                <th>Alvos</th>
                <th>Reação</th>
                <th>Overshoot</th>
                <th>Correções</th>
                <th>Tempo até o abate</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(analysis.by_distance).map(([bin, m]) => (
                <tr key={bin}>
                  <td>{bin}</td>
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
        Treinar de novo
      </button>
    </main>
  );
}
