import { useState } from "react";
import type { Skill } from "../api";
import { t } from "../i18n";

// The "star": the 9 skills on a radar, energy from 0 to 1200 (Voltaic's
// scale). The rings mark Silver (300), Diamond (600), Grandmaster (900) and
// Celestial (1200). With `before`, the first measurement is drawn dashed
// underneath (before × now). Hovering a vertex shows the number.

const SHORT: Record<string, string> = {
  faisca: "Pasu",
  grade: "1w4ts",
  trilho: "Frogtagon",
  fio: "PGT",
  vespa: "Aether",
  orbita: "Raw Control",
  relampago: "DotTS",
  esquiva: "FlyTS",
  ricochete: "Penta Bounce",
};
const rings = (): [number, string][] => [
  [300, t("Silver", "Prata")],
  [600, t("Diamond", "Diamante")],
  [900, t("Grandmaster", "Grão-mestre")],
  [1200, t("Celestial", "Celeste")],
];
// the scale follows the player (600, 900 or 1200): a beginner's star doesn't
// shrink to a dot in the middle
const SCALES = [600, 900, 1200];

export function skillShort(family: string) {
  return SHORT[family] ?? family;
}

interface Props {
  skills: Skill[];
  before?: Record<string, number | null> | null;
  size?: number;
}

export default function Radar({ skills, before, size = 340 }: Props) {
  const [hover, setHover] = useState<number | null>(null);
  const pad = 58;
  const W = size + pad * 2;
  const c = W / 2;
  const R = size / 2;
  const n = skills.length;
  const top = Math.max(
    ...skills.map((s) => s.energy ?? 0),
    ...skills.map((s) => (before ? before[s.family] ?? 0 : 0)),
  );
  const MAX = SCALES.find((m) => top <= m * 0.92) ?? 1200;
  const shown = rings().filter(([e]) => e <= MAX);
  // ring labels go between the 1st and 2nd axes so they don't hit the names
  const ringAng = -Math.PI / 2 + Math.PI / n;
  const ang = (i: number) => -Math.PI / 2 + (i * 2 * Math.PI) / n;
  const pt = (i: number, e: number | null | undefined): [number, number] => {
    const r = (Math.max(0, Math.min(MAX, e ?? 0)) / MAX) * R;
    return [c + r * Math.cos(ang(i)), c + r * Math.sin(ang(i))];
  };
  const poly = (vals: (number | null | undefined)[]) => vals.map((e, i) => pt(i, e).join(",")).join(" ");
  const now = skills.map((s) => s.energy);
  const hasBefore = !!before && skills.some((s) => before[s.family] != null);
  const h = hover !== null ? skills[hover] : null;

  return (
    <figure className="radar">
      <svg viewBox={`0 0 ${W} ${W}`} role="img" aria-label={t("Energy per skill", "Energia de cada habilidade")}>
        {shown.map(([e, label]) => (
          <g key={e} className="ring">
            <polygon points={poly(skills.map(() => e))} />
            <text x={c + (e / MAX) * R * Math.cos(ringAng) + 4} y={c + (e / MAX) * R * Math.sin(ringAng)}>
              {label} {e}
            </text>
          </g>
        ))}
        {skills.map((s, i) => {
          const [x, y] = pt(i, MAX);
          const [lx, ly] = pt(i, MAX * 1.16);
          const anchor = Math.abs(lx - c) < 8 ? "middle" : lx > c ? "start" : "end";
          return (
            <g key={s.family}>
              <line className="axis" x1={c} y1={c} x2={x} y2={y} />
              <text className={`axis-label g-${s.group}`} x={lx} y={ly} textAnchor={anchor} dominantBaseline="middle">
                {skillShort(s.family)}
              </text>
            </g>
          );
        })}
        {hasBefore && <polygon className="shape before" points={poly(skills.map((s) => before![s.family]))} />}
        <polygon className="shape now" points={poly(now)} />
        {skills.map((s, i) => {
          if (s.energy == null) return null;
          const [x, y] = pt(i, s.energy);
          return (
            <g key={s.family} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}>
              <circle className="hit" cx={x} cy={y} r={14} />
              <circle className={hover === i ? "vertex on" : "vertex"} cx={x} cy={y} r={4.5} />
            </g>
          );
        })}
      </svg>
      <figcaption>
        {h ? (
          <span>
            <strong>{skillShort(h.family)}</strong> · {h.name}: <strong>{h.energy ?? "—"}</strong>
            {h.rank && ` (${h.rank.name})`}
            {hasBefore && before![h.family] != null && <span className="muted"> · {t("before", "antes")} {before![h.family]}</span>}
          </span>
        ) : hasBefore ? (
          <span className="legend">
            <span className="key now" /> {t("now", "agora")} <span className="key before" /> {t("at placement", "na avaliação")}
          </span>
        ) : (
          <span className="muted">{t("Hover a point of the star to see the number.", "Passe o mouse numa ponta da estrela para ver o número.")}</span>
        )}
      </figcaption>
    </figure>
  );
}
