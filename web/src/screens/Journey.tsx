import { useEffect, useState } from "react";
import { game, type League, type Progress, type SessionKind, type Trail, type Unit } from "../api";
import { buildSpec, type ScenarioSpec } from "../trainer/catalog";
import { generatedScenarios } from "../recorder";
import Radar, { skillShort } from "./Radar";
import { t } from "../i18n";

// The "Path" tab: the Duolingo-style dashboard. Before placement, placement is
// the first step; after it: Score + star, the suggested path (free), quests,
// league, generated maps with stars, and achievements.

export const PLACEMENT_MS = 40000;
const TIER_LABEL: Record<string, string> = { novato: "Novice", intermediario: "Intermediate", avancado: "Advanced" };

export function placementSpec(family: string): ScenarioSpec {
  return { ...buildSpec(family, "intermediario"), durationMs: PLACEMENT_MS };
}

interface Props {
  valid: boolean;
  onStart(spec: ScenarioSpec, kind: SessionKind): void;
  onPlacement(families: string[]): void;
}

export default function Journey({ valid, onStart, onPlacement }: Props) {
  const [p, setP] = useState<Progress | null>(null);
  const [trail, setTrail] = useState<Trail | null>(null);
  const [league, setLeague] = useState<League | null>(null);
  const [gen, setGen] = useState<ScenarioSpec[]>([]);
  const [err, setErr] = useState<string | null>(null);

  function load() {
    game.progress().then(setP).catch((e) => setErr((e as Error).message));
    game.trail().then(setTrail).catch(() => setTrail(null));
    game.league().then(setLeague).catch(() => setLeague(null));
    generatedScenarios().then(setGen).catch(() => setGen([]));
  }
  useEffect(load, []);

  if (err) return <p className="error">{err}</p>;
  if (!p) return <p className="muted">{t("Loading your path…", "Carregando a sua trilha…")}</p>;

  return (
    <div className="journey">
      <StatsStrip p={p} />
      {!p.placement.done ? (
        <section className="panel hero placement">
          <h2>{t("Start with placement", "Comece pela avaliação")}</h2>
          <p>
            {t("Nine 40-second scenarios, one per skill. At the end you get your", "Nove cenários de 40 segundos, um de cada habilidade. No fim você ganha o seu")}{" "}
            <strong>Lakaim Score</strong>
            {t(", your star and the path your coach suggests.", ", a sua estrela e a trilha sugerida pelo coach.")}
          </p>
          <div className="dots" aria-label={t(`${p.placement.measured} of ${p.placement.total} measured`, `${p.placement.measured} de ${p.placement.total} medidas`)}>
            {p.skills.map((s) => (
              <span key={s.family} className={s.energy != null ? "dot done" : "dot"} title={skillShort(s.family)} />
            ))}
          </div>
          <button className="primary big" disabled={!valid} onClick={() => onPlacement(p.placement.missing)}>
            {p.placement.measured === 0
              ? t("Start placement", "Começar avaliação")
              : t(`Continue (${p.placement.missing.length} left)`, `Continuar (faltam ${p.placement.missing.length})`)}
          </button>
          {!valid && <p className="muted small">{t("Fill in your sensitivity above first.", "Preencha a sensibilidade acima antes.")}</p>}
        </section>
      ) : (
        <ScoreHero p={p} />
      )}

      {trail && <TrailPanel trail={trail} valid={valid} onStart={onStart} placed={p.placement.done} />}

      <div className="two-col">
        <QuestsPanel p={p} />
        {league && <LeaguePanel league={league} />}
      </div>

      {p.collection.length > 0 && <CollectionPanel p={p} gen={gen} valid={valid} onStart={onStart} />}
      <AchievementsPanel p={p} />
      <SettingsPanel p={p} onChanged={load} />
    </div>
  );
}

// ------------------------------------------------------------ top

function StatsStrip({ p }: { p: Progress }) {
  const goal = p.daily_goal;
  const pct = Math.min(1, goal.done_minutes / goal.minutes);
  return (
    <div className="stats-strip">
      <div className={p.streak.today_done ? "stat streak on" : "stat streak"} title={t("Streak: days in a row with training", "Ofensiva: dias seguidos com treino")}>
        <span className="stat-big">🔥 {p.streak.days}</span>
        <span className="stat-label">
          {t("day streak", p.streak.days === 1 ? "dia de ofensiva" : "dias de ofensiva")}
          {!p.streak.today_done && p.streak.days > 0 && t(" · train today", " · treine hoje")}
        </span>
      </div>
      <div className="stat" title={t("Daily training goal", "Meta diária de treino")}>
        <span className="stat-big">
          {Math.round(goal.done_minutes)}/{goal.minutes} min
        </span>
        <span className="bar">
          <span style={{ width: `${pct * 100}%` }} className={goal.met ? "fill ok" : "fill"} />
        </span>
        <span className="stat-label">{goal.met ? t("daily goal done", "meta do dia cumprida") : t("daily goal", "meta do dia")}</span>
      </div>
      <div className="stat" title={p.fatigue.message}>
        <span className="stat-big">{p.xp.today} XP</span>
        <span className="bar">
          <span style={{ width: `${p.fatigue.energy_bar * 100}%` }} className={p.fatigue.level >= 0.4 ? "fill warn" : "fill ok"} />
        </span>
        <span className="stat-label">
          {t("stamina", "fôlego")} · {p.fatigue.message}
        </span>
      </div>
      <div className="stat">
        <span className="stat-big">{p.score ?? "—"}</span>
        <span className="stat-label">{p.rank ? `Lakaim Score · ${p.rank.name}` : t("Lakaim Score after placement", "Lakaim Score após a avaliação")}</span>
      </div>
    </div>
  );
}

function ScoreHero({ p }: { p: Progress }) {
  const first = p.first_score?.score;
  const delta = first && p.score ? ((p.score - first) / first) * 100 : null;
  return (
    <section className="panel hero score-hero">
      <div className="score-side">
        <span className="score-label">Lakaim Score</span>
        <span className="score-num">{p.score}</span>
        <span className="score-rank">{p.rank?.name}</span>
        {p.rank?.next_at && <span className="muted small">
            {t("next rank at", "próximo rank em")} {p.rank.next_at}
          </span>}
        {first != null && (
          <p className="evo">
            {t("At placement:", "Na avaliação:")} <strong>{first}</strong> → {t("now", "agora")} <strong>{p.score}</strong>
            {delta !== null && (
              <span className={delta >= 0 ? "up" : "down"}>
                {" "}
                ({delta >= 0 ? "+" : ""}
                {delta.toFixed(1)}%)
              </span>
            )}
          </p>
        )}
        {p.week.pct !== null && (
          <p className="muted small">
            {t("This week:", "Nesta semana:")} {p.week.pct >= 0 ? "+" : ""}
            {p.week.pct}%
          </p>
        )}
        <p className="muted small">
          {p.provisional
            ? t(
                "Provisional scale: estimated from simulated players and anchored to Voltaic ranks. Link your KovaaK's account below to anchor it to your own benchmarks.",
                "Régua provisória: estimada com jogadores simulados e ancorada nos ranks da Voltaic. Ligue a sua conta do KovaaK's lá embaixo para ancorar nos seus benchmarks.",
              )
            : t("Scale anchored to your Voltaic benchmarks in KovaaK's.", "Régua ancorada nos seus benchmarks da Voltaic no KovaaK's.")}
        </p>
      </div>
      <Radar skills={p.skills} before={p.first_skills} />
    </section>
  );
}

// ------------------------------------------------------------ path

function TrailPanel({ trail, valid, onStart, placed }: { trail: Trail; valid: boolean; placed: boolean; onStart: Props["onStart"] }) {
  const order = trail.suggested.map((f) => trail.units.find((u) => u.family === f)!).filter(Boolean);
  return (
    <section className="panel">
      <h2>{t("Path", "Trilha")}</h2>
      {placed && <p className="coach-note">{trail.note}</p>}
      <div className="units">
        {order.map((u, i) => (
          <UnitCard key={u.family} u={u} suggested={placed && i === 0} valid={valid} onStart={onStart} />
        ))}
      </div>
    </section>
  );
}

function UnitCard({ u, suggested, valid, onStart }: { u: Unit; suggested: boolean; valid: boolean; onStart: Props["onStart"] }) {
  return (
    <div className={suggested ? "unit suggested" : "unit"}>
      <div className="unit-head">
        <strong>{skillShort(u.family)}</strong>
        {suggested && <span className="pill">{t("suggested", "sugerida")}</span>}
        <span className="crowns" title={t(`${u.crowns} tests passed`, `${u.crowns} provas passadas`)}>
          {"★".repeat(u.crowns)}
          <span className="off">{"★".repeat(Math.max(0, 5 - u.crowns))}</span>
        </span>
      </div>
      <span className="muted small">
        {u.name}
      </span>
      <span className="unit-energy">
        {u.energy ?? "—"} {u.rank && <small>{u.rank.name}</small>}
      </span>
      <div className="lesson-dots" aria-label={t(`${u.lessons_done} of ${u.lessons_needed} lessons`, `${u.lessons_done} de ${u.lessons_needed} lições`)}>
        {Array.from({ length: u.lessons_needed }, (_, i) => (
          <span key={i} className={i < u.lessons_done ? "dot done" : "dot"} />
        ))}
        <span className="muted small">{t("lessons until the test", "lições até a prova")}</span>
      </div>
      <div className="unit-actions">
        <button className="chip" disabled={!valid} onClick={() => onStart(buildSpec(u.family, u.tier), "lesson")}>
          {t("Lesson", "Lição")} · {TIER_LABEL[u.tier]}
        </button>
        <button
          className={u.prova_ready ? "chip on" : "chip"}
          disabled={!valid || !u.prova_ready}
          title={
            u.prova_ready
              ? t("The test is the fixed (intermediate) check that updates your energy", "A prova é o teste fixo (intermediário) que atualiza a sua energia")
              : t("Do 3 lessons to unlock it", "Faça 3 lições para liberar")
          }
          onClick={() => onStart(buildSpec(u.family, "intermediario"), "prova")}
        >
          {t("Test", "Prova")}
        </button>
      </div>
    </div>
  );
}

// ------------------------------------------------------------ quests and league

function QuestsPanel({ p }: { p: Progress }) {
  return (
    <section className="panel">
      <h2>{t("Today's quests", "Missões de hoje")}</h2>
      <ul className="quests">
        {p.quests.map((q) => (
          <li key={q.id} className={q.done ? "done" : ""}>
            <span>{q.text}</span>
            <span className="bar">
              <span className={q.done ? "fill ok" : "fill"} style={{ width: `${(q.progress / q.need) * 100}%` }} />
            </span>
            <small className="muted">
              {q.progress}/{q.need}
            </small>
          </li>
        ))}
      </ul>
    </section>
  );
}

function LeaguePanel({ league }: { league: League }) {
  const ends = new Date(league.ends + "T00:00:00");
  const days = Math.max(0, Math.ceil((ends.getTime() - Date.now()) / 86400000));
  return (
    <section className="panel">
      <h2>{t("Weekly league", "Liga da semana")}</h2>
      <p className="muted small">
        {t(
          `Whoever IMPROVED their Score the most this week, not whoever aims best. Ends in ${days} ${days === 1 ? "day" : "days"}.`,
          `Quem mais EVOLUIU o Score na semana, não quem mira melhor. Termina em ${days} ${days === 1 ? "dia" : "dias"}.`,
        )}
      </p>
      <ol className="league">
        {league.rows.map((r) => (
          <li key={r.id} className={r.me ? "me" : ""}>
            <span className="pos">{r.position}</span>
            <span className="name">{r.name}</span>
            <span className={r.pct === null ? "muted" : r.pct >= 0 ? "up" : "down"}>
              {r.pct === null ? t("no data", "sem medida") : `${r.pct >= 0 ? "+" : ""}${r.pct}%`}
            </span>
            <small className="muted">{r.week_xp} XP</small>
          </li>
        ))}
      </ol>
    </section>
  );
}

// ------------------------------------------------------------ collection and achievements

function Stars({ n }: { n: number }) {
  return (
    <span className="crowns" aria-label={t(`${n} of 3 stars`, `${n} de 3 estrelas`)}>
      {"★".repeat(n)}
      <span className="off">{"★".repeat(3 - n)}</span>
    </span>
  );
}

function CollectionPanel({ p, gen, valid, onStart }: { p: Progress; gen: ScenarioSpec[]; valid: boolean; onStart: Props["onStart"] }) {
  return (
    <section className="panel">
      <h2>{t("Maps from your matches", "Mapas das suas partidas")}</h2>
      <p className="muted small">
        {t(
          "Stars for the target size you settle at, compared with the enemies' real head size: ★ up to 2×, ★★ up to 1.5×, ★★★ at real head size.",
          "Estrelas pelo tamanho de alvo em que você estabiliza, frente à cabeça real dos inimigos: ★ até 2×, ★★ até 1,5×, ★★★ na cabeça de verdade.",
        )}
      </p>
      <ul className="collection">
        {p.collection.map((c) => {
          const spec = gen.find((g) => g.id === c.id);
          return (
            <li key={c.id}>
              <Stars n={c.stars} />
              <span>{c.name}</span>
              <small className="muted">
                {c.plays} {c.plays === 1 ? t("play", "jogo") : t("plays", "jogos")}
                {c.best_equilibrium && c.head_deg
                  ? t(` · ${(c.best_equilibrium / c.head_deg).toFixed(2)}× head size`, ` · ${(c.best_equilibrium / c.head_deg).toFixed(2)}× a cabeça`)
                  : ""}
              </small>
              {spec && (
                <button className="chip" disabled={!valid} onClick={() => onStart(spec, "livre")}>
                  {t("Play", "Jogar")}
                </button>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function AchievementsPanel({ p }: { p: Progress }) {
  const got = p.achievements.filter((a) => a.unlocked).length;
  return (
    <section className="panel">
      <h2>
        {t("Achievements", "Conquistas")} <small className="muted">{got}/{p.achievements.length}</small>
      </h2>
      <div className="badges">
        {p.achievements.map((a) => (
          <div key={a.id} className={a.unlocked ? "badge on" : "badge"} title={a.desc}>
            <strong>{a.name}</strong>
            <small>{a.desc}</small>
          </div>
        ))}
      </div>
    </section>
  );
}

// ------------------------------------------------------------ settings

function SettingsPanel({ p, onChanged }: { p: Progress; onChanged(): void }) {
  const [account, setAccount] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  async function link(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      const r = await game.linkBench(account.trim());
      setMsg(
        t(
          `Account linked: ${r.bench?.played ?? 0} skills with benchmark scores.`,
          `Conta ligada: ${r.bench?.played ?? 0} habilidades com pontuação nos benchmarks.`,
        ),
      );
      setAccount("");
      onChanged();
    } catch (err) {
      setMsg((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel">
      <h2>{t("Goal and scale", "Meta e régua")}</h2>
      <div className="row">
        <span>{t("Daily goal:", "Meta diária:")}</span>
        {p.daily_goal.options.map((m) => (
          <button
            key={m}
            className={p.daily_goal.minutes === m ? "chip on" : "chip"}
            onClick={() => game.setGoal(m).then(onChanged)}
          >
            {m} min
          </button>
        ))}
      </div>
      {p.bench ? (
        <p className="small">
          {t(
            `KovaaK's linked (${p.bench.played} of 9 skills with Voltaic S5 benchmark scores).`,
            `KovaaK's ligado (${p.bench.played} de 9 habilidades com pontuação nos benchmarks da Voltaic S5).`,
          )}{" "}
          <button className="link" onClick={() => game.unlinkBench().then(onChanged)}>
            {t("unlink", "desligar")}
          </button>
        </p>
      ) : (
        <form className="chat-form" onSubmit={link}>
          <input
            value={account}
            onChange={(e) => setAccount(e.target.value)}
            placeholder={t("Steam profile link, SteamID64 or custom URL name", "Link do perfil da Steam, SteamID64 ou nome personalizado")}
            aria-label={t("KovaaK's Steam account", "Conta da Steam do KovaaK's")}
          />
          <button className="primary" disabled={busy || !account.trim()}>
            {busy ? t("Looking it up…", "Buscando…") : t("Link KovaaK's", "Ligar KovaaK's")}
          </button>
        </form>
      )}
      {msg && <p className="muted small">{msg}</p>}
    </section>
  );
}
