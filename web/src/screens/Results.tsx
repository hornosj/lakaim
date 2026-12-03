import type { Analysis, PhaseResult, Summary } from "../api";
import { catalogName, type ScenarioSpec } from "../trainer/catalog";
import { CoachChat, CoachReadingPanel } from "./Coach";
import StaircaseChart from "./StaircaseChart";
import { RewardsPanel } from "./Rewards";
import BodyCard from "./BodyCard";
import { t } from "../i18n";
import { lastKovaaksScore } from "../trainer/engine";
import type { KovaaksScore } from "../trainer/types";

const labels = (): Record<string, { label: string; unit: string; digits?: number }> => ({
  reaction_ms: { label: t("Reaction (excluding anticipations)", "Reação (sem as antecipadas)"), unit: "ms", digits: 0 },
  time_to_kill_ms: { label: t("Time to kill", "Tempo até o abate"), unit: "ms", digits: 0 },
  direction_error_deg: { label: t("Direction error on first move", "Erro de direção no 1º movimento"), unit: "°", digits: 1 },
  overshoot_deg: { label: t("Overshoot (past center)", "Overshoot (além do centro)"), unit: "°", digits: 2 },
  primary_end_error_deg: { label: t("Error at end of flick", "Erro ao fim do flick"), unit: "°", digits: 2 },
  corrections: { label: t("Corrections per target", "Correções por alvo"), unit: "", digits: 1 },
  efficiency: { label: t("Path efficiency", "Eficiência do trajeto"), unit: "", digits: 2 },
  error_deg: { label: t("Mean aim error", "Erro médio de mira"), unit: "°", digits: 2 },
  reversal_lag_ms: { label: t("Realign delay", "Atraso ao realinhar"), unit: "ms", digits: 0 },
  lead_deg: { label: t("Ahead of (+) or behind (−) the target", "À frente (+) ou atrás (−) do alvo"), unit: "°", digits: 2 },
  switch_ms: { label: t("Switch time", "Tempo de troca"), unit: "ms", digits: 0 },
});

// by_distance keys are persisted data (Portuguese); only the label shown is translated
const distanceLabel = (): Record<string, string> => ({
  "perto (< 10°)": t("close (< 10°)", "perto (< 10°)"),
  "médio (10–25°)": t("mid (10–25°)", "médio (10–25°)"),
  "longe (> 25°)": t("far (> 25°)", "longe (> 25°)"),
});

const PERCENT = new Set(["acerto", "tempo_na_mira", "mira_no_alvo", "disparo", "aproveitamento", "sucesso"]);
const paramUnit = (): Record<string, { label: string; unit: string }> => ({
  speed: { label: t("Target speed", "Velocidade do alvo"), unit: "°/s" },
  radius: { label: t("Target size (radius)", "Tamanho do alvo (raio)"), unit: "°" },
  // scenes (ADR 0019): 1 = the real Valorant agent; 2 = twice as wide and slower; 0.8 = smaller and faster
  scale: { label: t("Bot size (1 = real agent)", "Tamanho dos bots (1 = agente real)"), unit: "×" },
});

const scoreLabels = (): Record<string, string> => ({
  abates: t("Kills", "Abates"),
  acerto: t("Accuracy", "Acerto"),
  abates_por_minuto: t("Kills per minute", "Abates por minuto"),
  tempo_na_mira: t("Time on target", "Tempo na mira"),
  mira_no_alvo: t("Crosshair on target", "Mira no alvo"),
  disparo: t("Holding fire", "Segurando o clique"),
  aproveitamento: t("Fire efficiency", "Aproveitamento"),
  realinhamentos_perdidos: t("Missed realigns", "Realinhamentos perdidos"),
  equilibrio: t("Equilibrium", "Equilíbrio"),
  fases: t("Phases", "Fases"),
  pontos: t("Points", "Pontos"),
  sucesso: t("Success", "Sucesso"),
  testes: t("Trials", "Testes"),
  mudancas_de_direcao: t("Direction changes", "Mudanças de direção"),
});

// the techniques of backend/lakaim/techniques.py, as the player reads them
const techniqueLabel = (): Record<string, string> => ({
  reaction: t("Reaction", "Reação"),
  flick_start: t("Flick start", "Início do flick"),
  braking: t("Braking", "Frenagem"),
  commit: t("Committing to the flick", "Comprometer o flick"),
  micro: t("Micro-adjustment", "Microajuste"),
  shot_timing: t("Shot timing", "Timing do tiro"),
  vertical: t("Vertical control", "Controle vertical"),
  placement: t("Crosshair placement", "Crosshair placement"),
  strafe_follow: t("Following a strafe", "Acompanhar strafe"),
  grip: t("Light grip", "Pegada leve (fluidez)"),
  smooth_tracking: t("Smooth tracking", "Tracking suave"),
  switching: t("Target switching", "Troca de alvo"),
  arm_control: t("Arm control", "Controle de braço"),
});

function phaseResult(p: PhaseResult): string {
  const sc = p.score ?? {};
  const parts: string[] = [];
  if (typeof sc.abates === "number") parts.push(t(`${sc.abates} kills`, `${sc.abates} abates`));
  if (typeof sc.acerto === "number")
    parts.push(t(`${Math.round(sc.acerto * 100)}% accuracy`, `${Math.round(sc.acerto * 100)}% de acerto`));
  if (typeof sc.pontos === "number") parts.push(t(`${sc.pontos} points`, `${sc.pontos} pontos`));
  if (typeof sc.tempo_na_mira === "number")
    parts.push(t(`${Math.round(sc.tempo_na_mira * 100)}% on target`, `${Math.round(sc.tempo_na_mira * 100)}% na mira`));
  if (typeof sc.aproveitamento === "number")
    parts.push(
      t(
        `${Math.round(sc.aproveitamento * 100)}% of firing on target`,
        `${Math.round(sc.aproveitamento * 100)}% dos disparos no alvo`,
      ),
    );
  if (typeof p.expired === "number" && p.expired > 0) parts.push(t(`${p.expired} got away`, `${p.expired} escaparam`));
  if (p.adaptive?.param === "scale") {
    // a scene: where the bots ended (1× = the real agent) and how many were clean kills
    const v = p.adaptive.equilibrium ?? p.adaptive.final;
    if (v != null)
      parts.push(
        t(
          `bots ${v.toFixed(2)}× the real size${p.adaptive.equilibrium != null ? " (settled)" : ""}`,
          `bots com ${v.toFixed(2)}× o tamanho real${p.adaptive.equilibrium != null ? " (assentou)" : ""}`,
        ),
      );
  } else if (p.adaptive?.equilibrium != null)
    parts.push(t(`settled at ${p.adaptive.equilibrium.toFixed(2)}°`, `assentou em ${p.adaptive.equilibrium.toFixed(2)}°`));
  return parts.join(" · ") || "—";
}

const tierLabel = (): Record<string, string> => ({
  novato: t("Novice", "Novato"),
  intermediario: t("Intermediate", "Intermediário"),
  avancado: t("Advanced", "Avançado"),
  adaptativo: t("Adaptive", "Adaptativo"),
  gerado: t("Generated", "Gerado"),
  kovaaks: t("KovaaK's map", "Mapa do KovaaK's"),
});

function fmt(v: number | undefined | null, digits = 1) {
  return v === undefined || v === null || !Number.isFinite(v) ? "—" : v.toFixed(digits);
}

function SummaryCard({ name, s }: { name: string; s: Summary }) {
  const meta = labels()[name] ?? { label: name, unit: "" };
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

/** "This score would have been X in KovaaK's", with what Lakaim could not reproduce. */
function KovaaksLine({ k }: { k: KovaaksScore }) {
  const n = (v: number) => (Math.abs(v) >= 100 || Number.isInteger(v) ? Math.round(v).toLocaleString() : v.toFixed(1));
  const why: string[] = [];
  if (k.notes.includes("distance") || k.notes.includes("mbs"))
    why.push(
      k.movementMax > 0
        ? t(`without the movement bonus (up to +${n(k.movementMax)}), since you don't walk here`, `sem o bônus de movimento (até +${n(k.movementMax)}), já que aqui você não anda`)
        : t("without the movement bonus, since you don't walk here", "sem o bônus de movimento, já que aqui você não anda"),
    );
  if (k.notes.includes("kill-efficiency")) why.push(t("kill efficiency not counted", "sem a eficiência de kills"));
  if (k.notes.includes("reload")) why.push(t("no reloads here", "aqui não há recarga"));
  if (k.notes.includes("damage-taken")) why.push(t("the bots don't shoot back here", "aqui os bots não atiram de volta"));
  if (k.notes.includes("variant")) why.push(t("a coach variant, not the original map", "uma variação do coach, não o mapa original"));
  if (k.notes.includes("duration")) why.push(t("the run's length differs from KovaaK's timer", "a duração difere do timer do KovaaK's"));
  return (
    <p className="small">
      <strong>
        {t(`This score would have been ${n(k.score)} in KovaaK's`, `Esse score teria sido ${n(k.score)} no KovaaK's`)}
      </strong>
      {why.length ? ` (${t("approximate", "aproximado")}: ${why.join("; ")})` : ""}
      <span className="muted">
        {" "}
        · {k.kills} kills · {k.hits}/{k.shots} {t("hits", "acertos")}
      </span>
    </p>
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
  // the run scored with KovaaK's rules (the server echoes it; right after a run, the trainer has it)
  const kvk: KovaaksScore | null =
    (analysis as Analysis & { kovaaks_score?: KovaaksScore | null }).kovaaks_score ??
    (analysis.spec?.origin?.sce ? lastKovaaksScore(analysis.scenario) : null);
  return (
    <main className="results">
      {analysis.rewards && <RewardsPanel r={analysis.rewards} />}
      <section className="panel">
        <h2>
          {analysis.spec
            ? `${catalogName(analysis.scenario) ?? analysis.spec.name} · ${tierLabel()[analysis.spec.tier] ?? analysis.spec.tier}`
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
                ? kvk
                  ? t(
                      `${analysis.spec.origin.map}, from its KovaaK's file: you don't walk here`,
                      `${analysis.spec.origin.map}, a partir do arquivo do KovaaK's: aqui você não anda`,
                    )
                  : t(
                      `${analysis.spec.origin.map}, from its KovaaK's file: you don't walk here, and the score isn't comparable to KovaaK's`,
                      `${analysis.spec.origin.map}, a partir do arquivo do KovaaK's: aqui você não anda, e o placar não se compara com o do KovaaK's`,
                    )
                : t(
                    `An approximation of ${analysis.spec.origin.map} in the Lakaim engine: the score isn't comparable to KovaaK's`,
                    `Aproximação de ${analysis.spec.origin.map} no motor do Lakaim: o placar não se compara com o do KovaaK's`,
                  )}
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
              <span>{scoreLabels()[k] ?? k.replace(/_/g, " ")}</span>
              <strong>
                {typeof v !== "number"
                  ? "—"
                  : k === "equilibrio" && analysis.adaptive
                    ? `${v.toFixed(1)} ${paramUnit()[analysis.adaptive.param]?.unit ?? ""}`
                    : PERCENT.has(k)
                    ? `${Math.round(v * 100)}%`
                    : Number.isInteger(v)
                      ? v
                      : v.toFixed(1)}
              </strong>
            </div>
          ))}
        </div>
        {kvk && <KovaaksLine k={kvk} />}
        <p className="muted small">
          {t("Input", "Entrada")}: {quality.input_event} ·{" "}
          {quality.unadjusted_movement ? t("raw mouse", "mouse cru") : t("with OS acceleration", "com aceleração do SO")} ·{" "}
          {Math.round(quality.sample_rate_hz)} Hz
        </p>
        {quality.warnings.map((w) => (
          <p key={w} className="warn">
            {w}
          </p>
        ))}
      </section>

      <BodyCard body={analysis.body} since={analysis.since_last} context="session" train={analysis.train_maps} onPlay={onPlay} />

      {analysis.adaptive && (
        <section className="panel">
          <h3>{t("The staircase", "A escada")}</h3>
          <p className="muted small">
            {analysis.adaptive.converged
              ? t(
                  `The difficulty adjusted to you: the equilibrium is where you hit ~70% of targets. It's your result in this mode (the score stays near 70% on purpose). ${analysis.adaptive.reversals} reversals in ${analysis.adaptive.trials} trials; success after settling: ${Math.round((analysis.adaptive.success_rate_after_convergence ?? 0) * 100)}%.`,
                  `A dificuldade se ajustou a você: o equilíbrio é onde você acerta ~70% dos alvos. Ele é o seu resultado neste modo (o placar fica perto de 70% de propósito). ${analysis.adaptive.reversals} inversões em ${analysis.adaptive.trials} testes; sucesso depois de assentar: ${Math.round((analysis.adaptive.success_rate_after_convergence ?? 0) * 100)}%.`,
                )
              : t(
                  `The staircase hasn't settled yet (${analysis.adaptive.reversals} reversals in ${analysis.adaptive.trials} trials): the equilibrium needs at least 6. Play again to get the number.`,
                  `A escada ainda não assentou (${analysis.adaptive.reversals} inversões em ${analysis.adaptive.trials} testes): o equilíbrio precisa de pelo menos 6. Jogue de novo para ter o número.`,
                )}
          </p>
          <StaircaseChart
            trace={analysis.adaptive.trace}
            equilibrium={analysis.adaptive.equilibrium}
            unit={paramUnit()[analysis.adaptive.param]?.unit ?? ""}
            label={paramUnit()[analysis.adaptive.param]?.label ?? analysis.adaptive.param}
          />
        </section>
      )}

      {analysis.phases && analysis.phases.length > 0 && (
        <section className="panel">
          <h3>{t("Phases", "Fases")}</h3>
          <table className="small phases">
            <thead>
              <tr>
                <th>{t("Phase", "Fase")}</th>
                <th>{t("Trains", "Treina")}</th>
                <th>{t("Result", "Resultado")}</th>
                <th>{t("Why it is here", "Por que está aqui")}</th>
              </tr>
            </thead>
            <tbody>
              {analysis.phases.map((p) => (
                <tr key={p.phase}>
                  <td>
                    {p.phase}. {p.name}
                  </td>
                  <td>{techniqueLabel()[p.technique] ?? p.technique}</td>
                  <td>{phaseResult(p)}</td>
                  <td className="muted">{p.why}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <details className="tech-numbers">
        <summary>{t("Technical numbers (degrees, medians)", "Números técnicos (graus, medianas)")}</summary>
      <section className="cards">
        {Object.entries(summary ?? {}).map(([k, s]) => (
          <SummaryCard key={k} name={k} s={s} />
        ))}
      </section>

      {analysis.rates && analysis.rates.anticipated !== undefined && (
        <section className="cards">
          <Rate
            label={t("Anticipation", "Antecipação")}
            value={analysis.rates.anticipated}
            hint={t("flicks that started under 100 ms: a guess, not a reaction", "flicks que saíram antes de 100 ms: aposta, não reação")}
          />
          <Rate
            label={t("Past the edge", "Passou da borda")}
            value={analysis.rates.overshoot_past_edge}
            hint={t("the flick went through the target", "o flick atravessou o alvo")}
          />
          <Rate
            label={t("Fell short", "Ficou curto")}
            value={analysis.rates.undershoot}
            hint={t("the flick stopped before the edge", "o flick parou antes da borda")}
          />
          <Rate
            label={t("Wrong direction", "Direção errada")}
            value={analysis.rates.wrong_direction}
            hint={t("started more than 45° off the target", "saiu a mais de 45° do alvo")}
          />
        </section>
      )}

      {analysis.by_distance && (
        <section className="panel">
          <h3>{t("By target distance", "Por distância do alvo")}</h3>
          <table>
            <thead>
              <tr>
                <th>{t("Distance", "Distância")}</th>
                <th>{t("Targets", "Alvos")}</th>
                <th>{t("Reaction", "Reação")}</th>
                <th>Overshoot</th>
                <th>{t("Corrections", "Correções")}</th>
                <th>{t("Time to kill", "Tempo até o abate")}</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(analysis.by_distance).map(([bin, m]) => (
                <tr key={bin}>
                  <td>{distanceLabel()[bin] ?? bin}</td>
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
      </details>

      <CoachReadingPanel sessionId={analysis.session_id} onPlay={onPlay} />
      <CoachChat sessionId={analysis.session_id} onPlay={onPlay} />

      <button className="primary" onClick={onAgain} style={{ marginTop: 4 }}>
        {t("Train again", "Treinar de novo")}
      </button>
    </main>
  );
}
