// "Your evolution" (ADR 0023): the player over time. Each recorded match is a column on a
// time axis and each technique a row; the cell's ink is how badly the hand missed that
// technique in that match (0 = clean, 1 = every time). "Then and now" names which errors
// went away, stayed or came up. The KovaaK's runs (imported from KovaaK's own stats files)
// show, per scenario, the score over time. Routines mark their dates on the axis.

import { useEffect, useMemo, useState } from "react";
import { fetchTimeline, REFRESH_EVENT, type KvkScenario, type Timeline, type TimelinePoint } from "../api";
import { t } from "../i18n";
import { techSay } from "./BodyCard";
import KvkImport from "./KvkImport";
import { when } from "./RoutineLife";

const tech = (id: string, fallback?: string) => techSay()[id] ?? fallback ?? id;

/** one hue (the site's orange), light → dark with the size of the gap; 0 recedes into the paper */
function ink(gap: number | undefined): string {
  if (gap === undefined) return "transparent";
  const g = Math.max(0, Math.min(1, gap));
  return `color-mix(in oklch, var(--accent) ${Math.round(8 + g * 92)}%, var(--bg))`;
}

function day(ts: number) {
  return new Date(ts * 1000).toLocaleDateString(undefined, { day: "2-digit", month: "2-digit" });
}

function ThenNow({ tl }: { tl: Timeline }) {
  const tn = tl.then_now;
  if (!tn) return null;
  const list = (ids: string[]) => (ids.length ? ids.map((x) => tech(x)).join(", ") : "—");
  return (
    <div className="evo-thennow">
      <div>
        <h4>
          {t("Then", "Antes")} <span className="muted small">({day(tn.then.from_ts)}–{day(tn.then.to_ts)}, {tn.then.matches} {t("matches", "partidas")})</span>
        </h4>
        <p className="small">{list(tn.then.errors.map((e) => e.technique))}</p>
      </div>
      <div>
        <h4>
          {t("Now", "Agora")} <span className="muted small">({day(tn.now.from_ts)}–{day(tn.now.to_ts)}, {tn.now.matches} {t("matches", "partidas")})</span>
        </h4>
        <p className="small">{list(tn.now.errors.map((e) => e.technique))}</p>
      </div>
      <div className="evo-delta small">
        {tn.gone.length > 0 && (
          <p>
            <span className="evo-tag good">✓ {t("went away", "sumiu")}</span> {list(tn.gone)}
          </p>
        )}
        {tn.stayed.length > 0 && (
          <p>
            <span className="evo-tag warning">= {t("still there", "continua")}</span> {list(tn.stayed)}
          </p>
        )}
        {tn.new.length > 0 && (
          <p>
            <span className="evo-tag serious">! {t("new", "apareceu")}</span> {list(tn.new)}
          </p>
        )}
      </div>
    </div>
  );
}

function Heat({ tl }: { tl: Timeline }) {
  const [hover, setHover] = useState<{ p: TimelinePoint; tech: string; x: number; y: number } | null>(null);
  const [asTable, setAsTable] = useState(false);
  const rows = tl.techniques.slice(0, 9);
  const cols = tl.matches;
  // routine dates fall between columns: mark the first column at or after each date
  const marks = useMemo(() => {
    const out: Record<number, string[]> = {};
    for (const r of tl.routines) {
      for (const [ts, label] of [
        [r.started_ts ?? r.built_ts, t("routine start", "início da rotina")],
        [r.finished_ts, t("routine end", "fim da rotina")],
      ] as [number | null | undefined, string][]) {
        if (!ts) continue;
        const i = cols.findIndex((c) => c.ts >= ts);
        if (i >= 0) (out[i] ??= []).push(`${label}: ${r.title}`);
      }
    }
    return out;
  }, [tl, cols]);
  if (!cols.length || !rows.length) return null;
  return (
    <div className="evo-heat-wrap">
      <div className="evo-heat-head">
        <h4>{t("Your errors, match by match", "Seus erros, partida a partida")}</h4>
        <span className="evo-scale small muted">
          {t("clean", "limpo")}
          {[0, 0.25, 0.5, 0.75, 1].map((g) => (
            <i key={g} style={{ background: ink(g) }} />
          ))}
          {t("every time", "sempre")}
        </span>
        <button className="link small" onClick={() => setAsTable((v) => !v)}>
          {asTable ? t("show the chart", "ver o gráfico") : t("show as a table", "ver como tabela")}
        </button>
      </div>
      {asTable ? (
        <div className="evo-table-wrap">
          <table className="small evo-table">
            <thead>
              <tr>
                <th>{t("Technique", "Técnica")}</th>
                {cols.map((c) => (
                  <th key={c.id}>{day(c.ts)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.technique}>
                  <td>{tech(r.technique, r.name)}</td>
                  {cols.map((c) => (
                    <td key={c.id}>{c.gaps[r.technique] !== undefined ? Math.round(c.gaps[r.technique] * 100) + "%" : "—"}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="evo-heat" style={{ gridTemplateColumns: `minmax(120px, 180px) repeat(${cols.length}, minmax(14px, 1fr))` }} onMouseLeave={() => setHover(null)}>
          <span />
          {cols.map((c, i) => (
            <span key={c.id} className={`evo-col-head small muted${marks[i] ? " marked" : ""}`} title={marks[i]?.join("\n")}>
              {i === 0 || day(c.ts) !== day(cols[i - 1].ts) ? day(c.ts) : ""}
            </span>
          ))}
          {rows.map((r) => (
            <div key={r.technique} className="evo-row" style={{ display: "contents" }}>
              <span className="evo-row-head small">{tech(r.technique, r.name)}</span>
              {cols.map((c, i) => (
                <span
                  key={c.id}
                  className={`evo-cell${marks[i] ? " marked" : ""}`}
                  style={{ background: ink(c.gaps[r.technique]) }}
                  onMouseEnter={(e) => {
                    const box = (e.currentTarget.parentElement?.parentElement as HTMLElement).getBoundingClientRect();
                    const me = e.currentTarget.getBoundingClientRect();
                    setHover({ p: c, tech: r.technique, x: me.left - box.left + me.width / 2, y: me.top - box.top });
                  }}
                />
              ))}
            </div>
          ))}
          {hover && (
            <div className="evo-tip small" style={{ left: hover.x, top: hover.y }}>
              <strong>{tech(hover.tech)}</strong>
              <br />
              {hover.p.title && (
                <>
                  {hover.p.title}
                  <br />
                </>
              )}
              {when(hover.p.ts)} · {hover.p.duels} {t("duels", "duelos")}
              <br />
              {hover.p.gaps[hover.tech] !== undefined
                ? t(`missed ${Math.round(hover.p.gaps[hover.tech] * 100)}% of the time`, `errou ${Math.round(hover.p.gaps[hover.tech] * 100)}% das vezes`)
                : t("not measured in this match", "não medido nesta partida")}
            </div>
          )}
        </div>
      )}
      {Object.keys(marks).length > 0 && (
        <p className="muted small">{t("Columns with a mark: a routine started or ended there (hover the date).", "Colunas marcadas: uma rotina começou ou terminou ali (passe o mouse na data).")}</p>
      )}
    </div>
  );
}

function Spark({ s }: { s: KvkScenario }) {
  const [hi, setHi] = useState<number | null>(null);
  const W = 240,
    H = 64,
    P = 6;
  const xs = s.series;
  // x = run order (runs come in bursts: by date, a session's runs would stack in one spot); the date is in the hover
  const lo = Math.min(...xs.map((p) => p.score)),
    hiS = Math.max(...xs.map((p) => p.score));
  const X = (i: number) => (xs.length === 1 ? W / 2 : P + (i / (xs.length - 1)) * (W - 2 * P));
  const Y = (v: number) => (hiS === lo ? H / 2 : H - P - ((v - lo) / (hiS - lo)) * (H - 2 * P));
  const path = xs.map((p, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(p.score).toFixed(1)}`).join("");
  const near = (mx: number) => Math.max(0, Math.min(xs.length - 1, Math.round(((mx - P) / (W - 2 * P)) * (xs.length - 1))));
  const h = hi !== null ? xs[hi] : null;
  return (
    <div className="evo-spark">
      <div className="evo-spark-title small">
        <strong>{s.scenario}</strong>
      </div>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        width="100%"
        height={H}
        role="img"
        aria-label={`${s.scenario}: ${s.runs} runs, first ${s.first}, best ${s.best}, latest ${s.last}`}
        onMouseMove={(e) => {
          const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect();
          setHi(near(((e.clientX - r.left) / r.width) * W));
        }}
        onMouseLeave={() => setHi(null)}
      >
        <path d={path} fill="none" stroke="var(--accent)" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
        {h && hi !== null && <line x1={X(hi)} x2={X(hi)} y1={0} y2={H} stroke="var(--line)" strokeWidth={1} />}
        {xs.map((p, i) => (
          <circle
            key={i}
            cx={X(i)}
            cy={Y(p.score)}
            r={i === hi || i === xs.length - 1 ? 4 : 2.5}
            fill={i === hi || i === xs.length - 1 ? "var(--accent)" : "var(--bg)"}
            stroke="var(--accent)"
            strokeWidth={1.5}
          />
        ))}
      </svg>
      <div className="small muted">
        {h ? (
          <>
            {when(h.ts)} · <strong>{Math.round(h.score)}</strong>
            {h.accuracy != null && ` · ${Math.round(h.accuracy * 100)}% ${t("accuracy", "precisão")}`}
          </>
        ) : (
          <>
            {t(`${s.runs} runs · first ${Math.round(s.first)} · best ${Math.round(s.best)} · latest ${Math.round(s.last)}`, `${s.runs} partidas · primeira ${Math.round(s.first)} · melhor ${Math.round(s.best)} · última ${Math.round(s.last)}`)}
            {s.change !== null && <strong> ({s.change > 0 ? "+" : ""}{Math.round(s.change * 100)}%)</strong>}
          </>
        )}
      </div>
    </div>
  );
}

export default function EvolutionPanel() {
  const [tl, setTl] = useState<Timeline | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const load = () => fetchTimeline().then(setTl, (e) => setError((e as Error).message));
    load();
    window.addEventListener(REFRESH_EVENT, load);
    return () => window.removeEventListener(REFRESH_EVENT, load);
  }, []);

  return (
    <section className="panel">
      <h3>{t("Your evolution", "Sua evolução")}</h3>
      <p className="muted small">
        {t(
          "Every match you recorded, on a time axis: which techniques your hand missed and when. Your KovaaK's runs show the score on each map over time, and your routines mark their dates.",
          "Cada partida que você gravou, numa linha do tempo: quais técnicas a sua mão errou e quando. As suas partidas do KovaaK's mostram o score de cada mapa ao longo do tempo, e as rotinas marcam as datas delas.",
        )}
      </p>
      {error && <p className="error small">{error}</p>}
      {tl && tl.matches.length === 0 && (
        <p className="warn small">{t("No processed match yet: record a deathmatch in the Recorder tab.", "Nenhuma partida processada ainda: grave um deathmatch na aba Gravador.")}</p>
      )}
      {tl && <ThenNow tl={tl} />}
      {tl && <Heat tl={tl} />}
      <h4 className="evo-kvk-title">KovaaK's</h4>
      {tl && tl.kovaaks.runs > 0 && (
        <p className="muted small">
          {t(`${tl.kovaaks.runs} runs imported, latest ${when(tl.kovaaks.last_ts)}.`, `${tl.kovaaks.runs} partidas importadas, a última em ${when(tl.kovaaks.last_ts)}.`)}
        </p>
      )}
      {tl && tl.kovaaks.scenarios.length > 0 && (
        <div className="evo-sparks">
          {tl.kovaaks.scenarios
            .filter((s) => s.series.length >= 2)
            .map((s) => (
              <Spark key={s.scenario} s={s} />
            ))}
        </div>
      )}
      <KvkImport />
    </section>
  );
}
