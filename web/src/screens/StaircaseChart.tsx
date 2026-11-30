import { useMemo, useRef, useState } from "react";
import { t } from "../i18n";

// The adaptive scenario's staircase: the parameter's value on each trial, as steps.
// Success and failure are shown by marker SHAPE (filled × hollow), never by color alone;
// the equilibrium is a dashed reference line with a direct label. A single series: no
// legend box; the marker key lives in the title.

interface Props {
  trace: [number, number, number][]; // [t_ms, value, 1 success | 0 failure]
  equilibrium: number | null;
  unit: string;
  label: string;
}

const W = 640;
const H = 220;
const PAD = { l: 44, r: 16, t: 14, b: 28 };

function ticks(lo: number, hi: number, n = 4): number[] {
  const span = hi - lo || 1;
  const raw = span / n;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((k) => k * mag).find((s) => span / s <= n) ?? raw;
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(Number(v.toFixed(6)));
  return out;
}

export default function StaircaseChart({ trace, equilibrium, unit, label }: Props) {
  const [hover, setHover] = useState<number | null>(null);
  const box = useRef<HTMLDivElement>(null);

  const geo = useMemo(() => {
    const vals = trace.map((r) => r[1]);
    if (equilibrium !== null) vals.push(equilibrium);
    const lo = Math.min(...vals) * 0.9;
    const hi = Math.max(...vals) * 1.08;
    const n = trace.length;
    const x = (i: number) => PAD.l + (n <= 1 ? 0 : (i / (n - 1)) * (W - PAD.l - PAD.r));
    const y = (v: number) => PAD.t + (1 - (v - lo) / (hi - lo || 1)) * (H - PAD.t - PAD.b);
    // steps: the value holds until the next trial
    let d = "";
    trace.forEach((r, i) => {
      d += i === 0 ? `M${x(i)},${y(r[1])}` : `H${x(i)}V${y(r[1])}`;
    });
    return { x, y, d, yt: ticks(lo, hi), xt: ticks(1, n, 5).filter((v) => Number.isInteger(v)) };
  }, [trace, equilibrium]);

  if (trace.length === 0) return null;

  function onMove(e: React.PointerEvent<SVGSVGElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - rect.left) / rect.width) * W;
    const n = trace.length;
    const i = Math.round(((px - PAD.l) / (W - PAD.l - PAD.r)) * (n - 1));
    setHover(Math.max(0, Math.min(n - 1, i)));
  }

  const h = hover !== null ? trace[hover] : null;
  const tipLeft = hover !== null ? (geo.x(hover) / W) * 100 : 0;

  return (
    <figure className="stair">
      <figcaption>
        <strong>{label}</strong>
        <span className="muted small">
          {" "}
          {t("per trial", "por teste")} · <span className="key-dot filled" aria-hidden /> {t("hit", "acerto")} ·{" "}
          <span className="key-dot" aria-hidden /> {t("miss", "falha")}
        </span>
      </figcaption>
      <div className="stair-box" ref={box}>
        <svg
          viewBox={`0 0 ${W} ${H}`}
          role="img"
          aria-label={t(
            `${label} over ${trace.length} trials${equilibrium ? `, equilibrium ${equilibrium.toFixed(1)} ${unit}` : ""}`,
            `${label} em ${trace.length} testes${equilibrium ? `, equilíbrio ${equilibrium.toFixed(1)} ${unit}` : ""}`,
          )}
          onPointerMove={onMove}
          onPointerLeave={() => setHover(null)}
        >
          {geo.yt.map((v) => (
            <g key={v}>
              <line x1={PAD.l} x2={W - PAD.r} y1={geo.y(v)} y2={geo.y(v)} className="grid" />
              <text x={PAD.l - 8} y={geo.y(v) + 4} className="tick" textAnchor="end">
                {Math.round(v)}
              </text>
            </g>
          ))}
          {geo.xt.map((v) => (
            <text key={v} x={geo.x(v - 1)} y={H - 8} className="tick" textAnchor="middle">
              {v}
            </text>
          ))}
          {equilibrium !== null && (
            <line x1={PAD.l} x2={W - PAD.r} y1={geo.y(equilibrium)} y2={geo.y(equilibrium)} className="eq" />
          )}
          <path d={geo.d} className="step" />
          {trace.map((r, i) => (
            <circle
              key={i}
              cx={geo.x(i)}
              cy={geo.y(r[1])}
              r={hover === i ? 5.5 : 4}
              className={r[2] === 1 ? "mk ok" : "mk fail"}
            />
          ))}
          {equilibrium !== null && (
            // on top of the markers, with a halo (the label is the key information)
            <text x={W - PAD.r} y={geo.y(equilibrium) - 8} className="eq-label" textAnchor="end">
              {t("equilibrium", "equilíbrio")} {equilibrium.toFixed(1)} {unit}
            </text>
          )}
          {hover !== null && <line x1={geo.x(hover)} x2={geo.x(hover)} y1={PAD.t} y2={H - PAD.b} className="cross" />}
        </svg>
        {h && (
          <div className="tip" style={{ left: `${tipLeft}%` }} role="status">
            <strong>
              {h[1].toFixed(1)} {unit}
            </strong>
            <span>
              {t("trial", "teste")} {hover! + 1} · {h[2] === 1 ? t("hit", "acerto") : t("miss", "falha")}
            </span>
          </div>
        )}
      </div>
      <details className="small">
        <summary className="muted">{t("View as table", "Ver como tabela")}</summary>
        <table>
          <thead>
            <tr>
              <th>{t("Trial", "Teste")}</th>
              <th>{label}</th>
              <th>{t("Result", "Resultado")}</th>
            </tr>
          </thead>
          <tbody>
            {trace.map((r, i) => (
              <tr key={i}>
                <td>{i + 1}</td>
                <td>
                  {r[1].toFixed(1)} {unit}
                </td>
                <td>{r[2] === 1 ? t("hit", "acerto") : t("miss", "falha")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
