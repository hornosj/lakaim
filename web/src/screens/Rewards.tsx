import { useEffect, useState } from "react";
import { game, type Progress, type Rewards, type Trail } from "../api";
import Radar from "./Radar";
import { t } from "../i18n";

// The end of each session (what it earned) and the reveal after placement.

export function RewardsPanel({ r }: { r: Rewards }) {
  const scoreMoved = r.score_before !== null && r.score_after !== null && r.score_after !== r.score_before;
  return (
    <section className="panel rewards" aria-live="polite">
      <div className="reward-line">
        <span className="xp">+{r.xp} XP</span>
        <span>
          🔥{" "}
          {t(
            `${r.streak.days}-day streak`,
            `${r.streak.days} ${r.streak.days === 1 ? "dia" : "dias"} de sequência`,
          )}
        </span>
        <span>
          {Math.round(r.daily_goal.done_minutes)}/{r.daily_goal.minutes} {t("min today", "min hoje")}
        </span>
        {scoreMoved && (
          <span className={r.score_after! > r.score_before! ? "up" : "down"}>
            Score {r.score_before} → {r.score_after}
          </span>
        )}
      </div>
      {r.goal_met_now && <p className="toast ok">{t("Daily goal done!", "Meta do dia cumprida!")}</p>}
      {r.rank_up && r.rank && (
        <p className="toast ok">
          {t("Rank up", "Subiu de rank")}: {r.rank.name}!
        </p>
      )}
      {r.quests_done_now.map((q) => (
        <p key={q.id} className="toast">
          {t("Quest complete", "Missão cumprida")}: {q.text}
        </p>
      ))}
      {r.achievements_new.map((a) => (
        <p key={a.id} className="toast ok">
          {t("Achievement", "Conquista")}: <strong>{a.name}</strong> — {a.desc}
        </p>
      ))}
      {r.fatigue.level >= 0.4 && <p className="toast warn">{r.fatigue.message}</p>}
    </section>
  );
}

export function Reveal({ onTrail }: { onTrail(): void }) {
  const [p, setP] = useState<Progress | null>(null);
  const [trail, setTrail] = useState<Trail | null>(null);
  const [shown, setShown] = useState(0);

  useEffect(() => {
    game.progress().then(setP).catch(() => setP(null));
    game.trail().then(setTrail).catch(() => setTrail(null));
  }, []);

  // the number counts up to the Score (the reveal)
  useEffect(() => {
    if (!p?.score) return;
    const target = p.score;
    const t0 = performance.now();
    let raf = 0;
    const tick = (now: number) => {
      const k = Math.min(1, (now - t0) / 1400);
      setShown(Math.round(target * (1 - Math.pow(1 - k, 3))));
      if (k < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [p?.score]);

  if (!p) return <main className="center">{t("Calculating your Score…", "Calculando o seu Score…")}</main>;
  if (!p.placement.done) {
    return (
      <main className="center">
        <p>
          {t(
            `${p.placement.missing.length} skills still left in placement.`,
            `Ainda faltam ${p.placement.missing.length} habilidades na avaliação.`,
          )}
        </p>
        <button className="primary" onClick={onTrail}>
          {t("Back", "Voltar")}
        </button>
      </main>
    );
  }
  const weakest = [...p.skills].filter((s) => s.energy != null).sort((a, b) => a.energy! - b.energy!)[0];
  const strongest = [...p.skills].filter((s) => s.energy != null).sort((a, b) => b.energy! - a.energy!)[0];
  return (
    <main className="reveal">
      <p className="muted">{t("Placement complete", "Avaliação completa")}</p>
      <h1 className="score-num">{shown}</h1>
      <p className="score-rank">{p.rank?.name}</p>
      <Radar skills={p.skills} size={380} />
      <section className="panel">
        <p>
          {t("Your strongest skill is", "Seu ponto forte é")} <strong>{strongest?.name}</strong> ({strongest?.energy});{" "}
          {t("what holds your Score back the most is", "o que mais segura o seu Score é")} <strong>{weakest?.name}</strong> (
          {weakest?.energy}).
        </p>
        {trail && <p className="coach-note">{trail.note}</p>}
        {p.provisional && (
          <p className="muted small">
            {t(
              "The scale is still provisional (simulated players, anchored to Voltaic ranks). Link your KovaaK's account and it will be based on your own benchmarks.",
              "A régua ainda é provisória (jogadores simulados, ancorada nos ranks da Voltaic). Ligando a sua conta do KovaaK's, ela passa a partir dos seus benchmarks.",
            )}
          </p>
        )}
        <button className="primary big" onClick={onTrail}>
          {t("See my path", "Ver minha trilha")}
        </button>
      </section>
    </main>
  );
}
