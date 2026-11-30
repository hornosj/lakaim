import { useEffect, useState } from "react";
import { game, type Progress } from "../api";
import { t } from "../i18n";

// The home of the sketchbook redesign (the owner's brief): the drawn crew is the one
// loud thing; cards and stats stay quiet. The art is cut out of the brief itself
// (web/scripts/cut-art.py) onto the same paper colour as the page.

export type HomeTarget = "trilha" | "gravador" | "mapas";

const ART = "/art";

function Arrow() {
  return (
    <svg className="arrow" viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
      <path d="M4 12h15M13 6l6 6-6 6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function Flame() {
  return (
    <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
      <path
        d="M12 2c1.2 3.1-.4 4.7-1.8 6.3C8.6 10 7 11.8 7 14.6 7 18.2 9.3 21 12 21s5-2.6 5-6.1c0-2.2-1-3.7-2-4.9-.3 1.4-1 2.3-2 2.7.5-3.6-.1-7.3-1-10.7z"
        fill="var(--accent)"
      />
      <path d="M12 21c-1.6 0-2.8-1.4-2.8-3.3 0-1.9 1.3-2.9 2.3-4.2.4 1.2 1 1.8 1.9 2.1.5.9.9 1.6.9 2.4 0 1.7-1 3-2.3 3z" fill="#ffd2a8" />
    </svg>
  );
}

function BarsIcon() {
  return (
    <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
      <rect x="4" y="11" width="3.5" height="9" rx="1.2" fill="var(--accent)" />
      <rect x="10.25" y="6" width="3.5" height="14" rx="1.2" fill="var(--accent)" />
      <rect x="16.5" y="9" width="3.5" height="11" rx="1.2" fill="var(--accent)" opacity="0.6" />
    </svg>
  );
}

/** The Lakaim Score of the last 14 days with data, drawn like the brief's stats card. */
function ScoreChart({ points }: { points: { day: string; score: number }[] }) {
  const W = 360;
  const H = 150;
  const PAD = { l: 10, r: 46, t: 34, b: 14 };
  const vals = points.map((p) => p.score);
  const lo = Math.min(...vals);
  const hi = Math.max(...vals);
  const span = hi - lo || 1;
  const x = (i: number) => PAD.l + (i * (W - PAD.l - PAD.r)) / Math.max(1, points.length - 1);
  const y = (v: number) => PAD.t + (1 - (v - lo) / span) * (H - PAD.t - PAD.b);
  const line = points.map((p, i) => `${x(i).toFixed(1)},${y(p.score).toFixed(1)}`).join(" ");
  const area = `${x(0)},${H - PAD.b} ${line} ${x(points.length - 1)},${H - PAD.b}`;
  const last = points[points.length - 1];
  const lx = x(points.length - 1);
  const ly = y(last.score);
  return (
    <svg className="score-chart" viewBox={`0 0 ${W} ${H}`} role="img"
      aria-label={t(`Lakaim Score over the last ${points.length} days, now ${Math.round(last.score)}`, `Lakaim Score nos últimos ${points.length} dias, agora ${Math.round(last.score)}`)}>
      <defs>
        <linearGradient id="score-fill" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="var(--accent)" stopOpacity="0.22" />
          <stop offset="1" stopColor="var(--accent)" stopOpacity="0" />
        </linearGradient>
      </defs>
      {points.map((_, i) => (
        <line key={i} x1={x(i)} x2={x(i)} y1={PAD.t - 8} y2={H - PAD.b} stroke="var(--line)" strokeWidth="1" />
      ))}
      <line x1={PAD.l} x2={W - PAD.r} y1={H - PAD.b} y2={H - PAD.b} stroke="var(--line-strong)" strokeWidth="1" />
      <polygon points={area} fill="url(#score-fill)" />
      <polyline points={line} fill="none" stroke="var(--accent)" strokeWidth="2.2" strokeLinejoin="round" strokeLinecap="round" />
      {points.map((p, i) => (
        <circle key={p.day} cx={x(i)} cy={y(p.score)} r="4" fill="var(--panel)" stroke="var(--accent)" strokeWidth="2" />
      ))}
      <g transform={`translate(${Math.min(lx, W - 44)}, ${Math.max(ly - 26, 4)})`}>
        <rect x="-26" y="-14" width="52" height="24" rx="12" fill="var(--accent)" />
        <text x="0" y="3" textAnchor="middle" fontSize="13" fontWeight="700" fill="var(--on-accent)">
          {Math.round(last.score)}
        </text>
      </g>
    </svg>
  );
}

function StatsCard({ onPath }: { onPath(): void }) {
  const [p, setP] = useState<Progress | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    game.progress().then(setP).catch(() => setFailed(true));
  }, []);
  const hist = (p?.history ?? []).slice(-14);
  const days = p?.streak.days ?? 0;
  return (
    <section className="stats-card" aria-labelledby="stats-title">
      <header>
        <h3 id="stats-title">
          <BarsIcon /> {t("Your progress", "Seu progresso")}
        </h3>
        {hist.length > 1 && <span className="range">{t(`Last ${hist.length} days`, `Últimos ${hist.length} dias`)}</span>}
      </header>
      <div className="stats-body">
        <div className="stats-num">
          <strong>{p?.score != null ? Math.round(p.score) : "—"}</strong>
          <span>{p?.rank ? `Lakaim Score · ${p.rank.name}` : "Lakaim Score"}</span>
          <p className="streak">
            <Flame />
            {days === 1 ? t("1 day streak", "1 dia de sequência") : t(`${days} day streak`, `${days} dias de sequência`)}
          </p>
        </div>
        {hist.length > 1 ? (
          <ScoreChart points={hist} />
        ) : (
          <div className="stats-empty">
            <img src={`${ART}/doodle-cat.png`} alt="" width="120" />
            <p>
              {failed
                ? t("Your progress didn't load. Reload the page to try again.", "Seu progresso não carregou. Recarregue a página para tentar de novo.")
                : t("Play the placement to get your Score and its curve.", "Faça a avaliação para ganhar o seu Score e a curva dele.")}
            </p>
            {!failed && (
              <button className="link" onClick={onPath}>
                {t("Go to the placement", "Ir para a avaliação")}
              </button>
            )}
          </div>
        )}
      </div>
    </section>
  );
}

export default function Home({ onGo }: { onGo(target: HomeTarget): void }) {
  const features: { pet: string; target: HomeTarget; title: string; text: string; mark: string }[] = [
    {
      pet: "pet-bunny",
      target: "trilha",
      title: t("AI aim coach", "Coach de mira com IA"),
      text: t("A read after every session and a chat that remembers you.", "Uma leitura depois de cada sessão e um chat que lembra de você."),
      mark: "doodle-star",
    },
    {
      pet: "pet-frog",
      target: "gravador",
      title: t("Drills from your matches", "Treinos das suas partidas"),
      text: t("Record a Valorant match and get a drill built for how you aim.", "Grave uma partida de Valorant e receba um treino feito para o jeito que você mira."),
      mark: "doodle-crosshair",
    },
    {
      pet: "pet-cat",
      target: "mapas",
      title: t("735 real maps", "735 mapas reais"),
      text: t("The KovaaK's maps from real playlists, playable right here.", "Os mapas do KovaaK's de playlists de verdade, jogáveis aqui mesmo."),
      mark: "doodle-star",
    },
  ];
  return (
    <>
      <section className="home-hero">
        <div className="home-copy">
          <img className="home-marks" src={`${ART}/doodle-spark.png`} alt="" width="45" />
          <h1>
            {t("Train your aim.", "Treine sua mira.")}
            <em>{t("Outsmart your limits.", "Supere seus limites.")}</em>
          </h1>
          <p>
            {t(
              "An aim coach that measures how your hand moves, in your matches and here, and builds drills for what you miss.",
              "Um coach de mira que mede como a sua mão se move, nas suas partidas e aqui, e monta treinos para o que você erra.",
            )}
          </p>
          <button className="primary big" onClick={() => onGo("trilha")}>
            {t("Start training", "Começar a treinar")}
            <Arrow />
          </button>
        </div>
        <img
          className="home-art"
          src={`${ART}/hero.png`}
          width="1056"
          height="522"
          alt={t(
            "A bunny, a frog, a chick and a cat with goggles and toy blasters, shooting at orange targets",
            "Um coelho, um sapo, um pintinho e um gato de óculos e lançadores de brinquedo, mirando em alvos laranja",
          )}
        />
      </section>

      <section className="features">
        {features.map((f) => (
          <button key={f.pet} className="feature" onClick={() => onGo(f.target)}>
            <span className="feature-art">
              <img src={`${ART}/${f.pet}.png`} alt="" />
              <img className="feature-mark" src={`${ART}/${f.mark}.png`} alt="" />
            </span>
            <strong>{f.title}</strong>
            <span>{f.text}</span>
            <Arrow />
          </button>
        ))}
        <StatsCard onPath={() => onGo("trilha")} />
      </section>
    </>
  );
}

/** The doodles at the foot of the page, as in the brief. */
export function Doodles() {
  const items = ["doodle-castle", "doodle-crosshair", "doodle-bullet", "doodle-star", "doodle-trophy"];
  const tail = ["doodle-star", "doodle-cat", "doodle-target", "doodle-bullet-2", "doodle-bush"];
  return (
    <footer className="doodles" aria-hidden="true">
      {items.map((d, i) => (
        <img key={`${d}-${i}`} src={`${ART}/${d}.png`} alt="" />
      ))}
      <span className="aim-higher">{t("Aim higher!", "Mire mais alto!")}</span>
      {tail.map((d, i) => (
        <img key={`${d}-t${i}`} src={`${ART}/${d}.png`} alt="" />
      ))}
    </footer>
  );
}
