import type { Analysis, Summary } from "../api";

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
};

const PERCENT = new Set(["acerto", "tempo_na_mira"]);

const SCORE_LABELS: Record<string, string> = {
  abates: "Abates",
  acerto: "Acerto",
  abates_por_minuto: "Abates por minuto",
  tempo_na_mira: "Tempo na mira",
  realinhamentos_perdidos: "Realinhamentos perdidos",
  mudancas_de_direcao: "Mudanças de direção",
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

export default function Results({ analysis, onAgain }: { analysis: Analysis; onAgain(): void }) {
  const { score, summary, quality } = analysis;
  return (
    <main className="results">
      <section className="panel">
        <h2>{analysis.scenario === "flick" ? "Flick" : "Tracking"}</h2>
        <div className="score-row">
          {Object.entries(score).map(([k, v]) => (
            <div key={k} className="score">
              <span>{SCORE_LABELS[k] ?? k.replace(/_/g, " ")}</span>
              <strong>
                {typeof v !== "number"
                  ? "—"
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

      <section className="cards">
        {Object.entries(summary).map(([k, s]) => (
          <SummaryCard key={k} name={k} s={s} />
        ))}
      </section>

      {analysis.rates && (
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

      <section className="panel coach">
        <h3>Leitura do coach</h3>
        <p className="muted">O agente do Lakaim entra aqui: ele lê estes números e o seu histórico e diz o que treinar.</p>
      </section>

      <button className="primary" onClick={onAgain}>
        Treinar de novo
      </button>
    </main>
  );
}
