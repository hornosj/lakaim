// A routine's life (ADR 0023): which matches it was built from, "I began", "I finished the
// days", then the deathmatches recorded after it are read against the ones before, and the
// verdict says whether it worked, with the player's own numbers.

import { useEffect, useState } from "react";
import { REFRESH_EVENT, routineLife, type MapProgress, type RoutineEvaluation, type RoutineLive } from "../api";
import { t } from "../i18n";
import { techSay } from "./BodyCard";
import Markdown from "./Markdown";
import { modeLabel } from "./RecorderPanel";
import type { GameMode } from "../recorder";

export function when(ts: number | null | undefined): string {
  if (!ts) return "";
  const d = new Date(ts * 1000);
  return d.toLocaleDateString(undefined, { day: "2-digit", month: "2-digit" }) + " " + d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
}

/** "rec-20261201-153738-ab12cd" → seconds (the server's clock, read as local: close enough for a label) */
export function recTs(id: string): number | null {
  const m = /^rec-(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})/.exec(id);
  return m ? new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +m[6]).getTime() / 1000 : null;
}

const tech = (id: string) => techSay()[id] ?? id;

const verdictSay = (): Record<RoutineEvaluation["verdict"], { icon: string; label: string; cls: string }> => ({
  worked: { icon: "✓", label: t("It worked", "Funcionou"), cls: "good" },
  partly: { icon: "◐", label: t("It partly worked", "Funcionou em parte"), cls: "warning" },
  did_not_work: { icon: "✗", label: t("It did not work yet", "Ainda não funcionou"), cls: "serious" },
  not_enough_data: { icon: "?", label: t("Not enough matches to say", "Poucas partidas para dizer"), cls: "neutral" },
});

function pct(x: number | null | undefined) {
  return x === null || x === undefined ? "" : `${x > 0 ? "+" : ""}${Math.round(x * 100)}%`;
}

function MapLine({ m, label }: { m: MapProgress; label?: string }) {
  return (
    <li>
      {label && <strong>{label} </strong>}
      {m.scenario}:{" "}
      <span className="muted">
        {t(`${m.runs} runs, first ${Math.round(m.first)} → best ${Math.round(m.best)}`, `${m.runs} partidas, primeira ${Math.round(m.first)} → melhor ${Math.round(m.best)}`)}
        {m.change !== null && ` (${pct(m.change)})`}
      </span>
    </li>
  );
}

function EvaluationCard({ ev }: { ev: RoutineEvaluation }) {
  const v = verdictSay()[ev.verdict];
  return (
    <div className="rt-eval">
      <div className={`rt-verdict ${v.cls}`}>
        <span aria-hidden>{v.icon}</span> {v.label}
        <span className="muted small">
          {" "}
          · {t("confidence", "confiança")} {({ high: t("high", "alta"), medium: t("medium", "média"), low: t("low", "baixa") } as const)[ev.confidence]} ·{" "}
          {t(
            `${ev.before.matches} matches before, ${ev.after.matches} after`,
            `${ev.before.matches} partidas antes, ${ev.after.matches} depois`,
          )}
        </span>
      </div>
      {ev.explanation && (
        <div className="small rt-expl">
          <Markdown text={ev.explanation} />
        </div>
      )}
      <table className="rt-eval-table small">
        <thead>
          <tr>
            <th>{t("Focus", "Foco")}</th>
            <th>{t("Before", "Antes")}</th>
            <th>{t("After", "Depois")}</th>
            <th>{t("Result", "Resultado")}</th>
          </tr>
        </thead>
        <tbody>
          {ev.focus.map((f) => (
            <tr key={f.technique}>
              <td>{tech(f.technique)}</td>
              <td>{f.before ? t(`in ${f.before.seen_in} of ${f.before.of}`, `em ${f.before.seen_in} de ${f.before.of}`) : "—"}</td>
              <td>{f.after ? t(`in ${f.after.seen_in} of ${f.after.of}`, `em ${f.after.seen_in} de ${f.after.of}`) : "—"}</td>
              <td>
                {f.trend === "better" ? t("✓ better", "✓ melhorou") : f.trend === "worse" ? t("✗ worse", "✗ piorou") : f.trend === "same" ? t("= same", "= igual") : "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {(ev.errors_gone.length > 0 || ev.errors_new.length > 0) && (
        <p className="small">
          {ev.errors_gone.length > 0 && (
            <>
              {t("Gone: ", "Sumiu: ")}
              <strong>{ev.errors_gone.map(tech).join(", ")}</strong>.{" "}
            </>
          )}
          {ev.errors_new.length > 0 && (
            <>
              {t("New: ", "Apareceu: ")}
              <strong>{ev.errors_new.map(tech).join(", ")}</strong>.
            </>
          )}
        </p>
      )}
      {(ev.kovaaks.check || ev.kovaaks.maps.length > 0) && (
        <ul className="small rt-kvk">
          {ev.kovaaks.check && <MapLine m={ev.kovaaks.check} label={t("Check:", "Medição:")} />}
          {ev.kovaaks.maps
            .filter((m) => m.scenario !== ev.kovaaks.check?.scenario)
            .map((m) => (
              <MapLine key={m.scenario} m={m} />
            ))}
        </ul>
      )}
      {ev.kovaaks.runs_in_window === 0 && (
        <p className="muted small">
          {t(
            "No KovaaK's run imported inside the routine's dates: import them (Evolution tab) to see the scores too.",
            "Nenhuma partida do KovaaK's importada nas datas da rotina: importe (aba Evolução) para ver os scores também.",
          )}
        </p>
      )}
    </div>
  );
}

export default function RoutineLife({ id, basedOn }: { id: string; basedOn: string[] }) {
  const [r, setR] = useState<RoutineLive | null>(null);
  const [picked, setPicked] = useState<Set<string> | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const load = () => routineLife.get(id).then(setR, () => undefined);
    load();
    window.addEventListener(REFRESH_EVENT, load);
    return () => window.removeEventListener(REFRESH_EVENT, load);
  }, [id]);

  async function act(label: string, f: () => Promise<RoutineLive>) {
    setBusy(label);
    setError(null);
    try {
      setR(await f());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  const after = r?.after ?? [];
  const chosen = picked ?? new Set(after.map((a) => a.id));
  return (
    <div className="rt-life">
      <details className="small rt-based">
        <summary>
          {t(`Built from ${basedOn.length} matches`, `Feita a partir de ${basedOn.length} partidas`)}
          {basedOn.length > 0 && <span className="muted"> ({basedOn.map((b) => when(recTs(b))).slice(0, 3).join(", ")}{basedOn.length > 3 ? "…" : ""})</span>}
        </summary>
        <ul>
          {basedOn.map((b) => (
            <li key={b}>{when(recTs(b))}</li>
          ))}
        </ul>
      </details>
      {r && (
        <div className="rt-steps">
          {r.status === "built" && (
            <>
              <span className="small">{t("Ready when you are.", "Pronta quando você quiser.")}</span>
              <button className="primary" disabled={!!busy} onClick={() => act("start", () => routineLife.start(id))}>
                {t("I started this routine", "Comecei esta rotina")}
              </button>
            </>
          )}
          {r.status === "started" && (
            <>
              <span className="small">
                {t(`Started ${when(r.started_ts)}.`, `Começou em ${when(r.started_ts)}.`)}
              </span>
              <button className="primary" disabled={!!busy} onClick={() => act("finish", () => routineLife.finish(id))}>
                {t("I finished the days", "Terminei os dias")}
              </button>
            </>
          )}
          {(r.status === "finished" || r.status === "evaluated") && (
            <div className="rt-after">
              <p className="small">
                {t(`Finished ${when(r.finished_ts)}. `, `Terminada em ${when(r.finished_ts)}. `)}
                {after.length === 0
                  ? t(
                      "Now play one or two deathmatches with the recorder on and send them (Recorder tab, or ask the coach): then evaluate.",
                      "Agora jogue um ou dois deathmatches com o gravador ligado e envie (aba Gravador, ou peça ao coach). Depois avalie.",
                    )
                  : t("Matches recorded after it:", "Partidas gravadas depois dela:")}
              </p>
              {after.length > 0 && (
                <ul className="rt-pick-after">
                  {after.map((a) => (
                    <li key={a.id}>
                      <label>
                        <input
                          type="checkbox"
                          checked={chosen.has(a.id)}
                          onChange={() => {
                            const n = new Set(chosen);
                            if (n.has(a.id)) n.delete(a.id);
                            else n.add(a.id);
                            setPicked(n);
                          }}
                        />{" "}
                        {a.title ? <strong>{a.title} </strong> : null}
                        {when(a.ts)} <span className="muted">· {a.mode ? modeLabel(a.mode as GameMode) : t("mode not set", "sem modo")} · {a.duels} {t("duels", "duelos")}</span>
                      </label>
                    </li>
                  ))}
                </ul>
              )}
              <div className="rt-steps">
                <button
                  className="primary"
                  disabled={!!busy || chosen.size === 0}
                  onClick={() => act("evaluate", () => routineLife.evaluate(id, [...chosen]))}
                >
                  {r.status === "evaluated" ? t("Evaluate again", "Avaliar de novo") : t("Did it work? Evaluate", "Funcionou? Avaliar")}
                </button>
                <button className="link small" disabled={!!busy} onClick={() => act("reopen", () => routineLife.reopen(id))}>
                  {t("I'm not done yet", "Ainda não terminei")}
                </button>
              </div>
            </div>
          )}
          {busy && <span className="muted small pulse">{busy === "evaluate" ? t("reading before and after…", "lendo o antes e o depois…") : "…"}</span>}
        </div>
      )}
      {error && <p className="error small">{error}</p>}
      {r?.evaluation && <EvaluationCard ev={r.evaluation} />}
    </div>
  );
}
