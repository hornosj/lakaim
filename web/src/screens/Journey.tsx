import { useEffect, useState } from "react";
import { game, type League, type Progress, type SessionKind, type Trail, type Unit } from "../api";
import { buildSpec, type ScenarioSpec } from "../trainer/catalog";
import { generatedScenarios } from "../recorder";
import Radar, { skillShort } from "./Radar";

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
  if (!p) return <p className="muted">Loading your path…</p>;

  return (
    <div className="journey">
      <StatsStrip p={p} />
      {!p.placement.done ? (
        <section className="panel hero placement">
          <h2>Start with placement</h2>
          <p>
            Nine 40-second scenarios, one per skill. At the end you get your <strong>Lakaim Score</strong>, your
            star and the path your coach suggests.
          </p>
          <div className="dots" aria-label={`${p.placement.measured} of ${p.placement.total} measured`}>
            {p.skills.map((s) => (
              <span key={s.family} className={s.energy != null ? "dot done" : "dot"} title={skillShort(s.family)} />
            ))}
          </div>
          <button className="primary big" disabled={!valid} onClick={() => onPlacement(p.placement.missing)}>
            {p.placement.measured === 0 ? "Start placement" : `Continue (${p.placement.missing.length} left)`}
          </button>
          {!valid && <p className="muted small">Fill in your sensitivity above first.</p>}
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
      <div className={p.streak.today_done ? "stat streak on" : "stat streak"} title="Streak: days in a row with training">
        <span className="stat-big">🔥 {p.streak.days}</span>
        <span className="stat-label">
          day streak
          {!p.streak.today_done && p.streak.days > 0 && " · train today"}
        </span>
      </div>
      <div className="stat" title="Daily training goal">
        <span className="stat-big">
          {Math.round(goal.done_minutes)}/{goal.minutes} min
        </span>
        <span className="bar">
          <span style={{ width: `${pct * 100}%` }} className={goal.met ? "fill ok" : "fill"} />
        </span>
        <span className="stat-label">{goal.met ? "daily goal done" : "daily goal"}</span>
      </div>
      <div className="stat" title={p.fatigue.message}>
        <span className="stat-big">{p.xp.today} XP</span>
        <span className="bar">
          <span style={{ width: `${p.fatigue.energy_bar * 100}%` }} className={p.fatigue.level >= 0.4 ? "fill warn" : "fill ok"} />
        </span>
        <span className="stat-label">stamina · {p.fatigue.message}</span>
      </div>
      <div className="stat">
        <span className="stat-big">{p.score ?? "—"}</span>
        <span className="stat-label">{p.rank ? `Lakaim Score · ${p.rank.name}` : "Lakaim Score after placement"}</span>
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
        {p.rank?.next_at && <span className="muted small">next rank at {p.rank.next_at}</span>}
        {first != null && (
          <p className="evo">
            At placement: <strong>{first}</strong> → now <strong>{p.score}</strong>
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
            This week: {p.week.pct >= 0 ? "+" : ""}
            {p.week.pct}%
          </p>
        )}
        <p className="muted small">
          {p.provisional
            ? "Provisional scale: estimated from simulated players and anchored to Voltaic ranks. Link your KovaaK's account below to anchor it to your own benchmarks."
            : "Scale anchored to your Voltaic benchmarks in KovaaK's."}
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
      <h2>Path</h2>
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
        {suggested && <span className="pill">suggested</span>}
        <span className="crowns" title={`${u.crowns} tests passed`}>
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
      <div className="lesson-dots" aria-label={`${u.lessons_done} of ${u.lessons_needed} lessons`}>
        {Array.from({ length: u.lessons_needed }, (_, i) => (
          <span key={i} className={i < u.lessons_done ? "dot done" : "dot"} />
        ))}
        <span className="muted small">lessons until the test</span>
      </div>
      <div className="unit-actions">
        <button className="chip" disabled={!valid} onClick={() => onStart(buildSpec(u.family, u.tier), "lesson")}>
          Lesson · {TIER_LABEL[u.tier]}
        </button>
        <button
          className={u.prova_ready ? "chip on" : "chip"}
          disabled={!valid || !u.prova_ready}
          title={u.prova_ready ? "The test is the fixed (intermediate) check that updates your energy" : "Do 3 lessons to unlock it"}
          onClick={() => onStart(buildSpec(u.family, "intermediario"), "prova")}
        >
          Test
        </button>
      </div>
    </div>
  );
}

// ------------------------------------------------------------ quests and league

function QuestsPanel({ p }: { p: Progress }) {
  return (
    <section className="panel">
      <h2>Today's quests</h2>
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
      <h2>Weekly league</h2>
      <p className="muted small">
        Whoever IMPROVED their Score the most this week, not whoever aims best. Ends in {days} {days === 1 ? "day" : "days"}.
      </p>
      <ol className="league">
        {league.rows.map((r) => (
          <li key={r.id} className={r.me ? "me" : ""}>
            <span className="pos">{r.position}</span>
            <span className="name">{r.name}</span>
            <span className={r.pct === null ? "muted" : r.pct >= 0 ? "up" : "down"}>
              {r.pct === null ? "no data" : `${r.pct >= 0 ? "+" : ""}${r.pct}%`}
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
    <span className="crowns" aria-label={`${n} of 3 stars`}>
      {"★".repeat(n)}
      <span className="off">{"★".repeat(3 - n)}</span>
    </span>
  );
}

function CollectionPanel({ p, gen, valid, onStart }: { p: Progress; gen: ScenarioSpec[]; valid: boolean; onStart: Props["onStart"] }) {
  return (
    <section className="panel">
      <h2>Maps from your matches</h2>
      <p className="muted small">
        Stars for the target size you settle at, compared with the enemies' real head size: ★ up to 2×, ★★ up to 1.5×, ★★★ at
        real head size.
      </p>
      <ul className="collection">
        {p.collection.map((c) => {
          const spec = gen.find((g) => g.id === c.id);
          return (
            <li key={c.id}>
              <Stars n={c.stars} />
              <span>{c.name}</span>
              <small className="muted">
                {c.plays} {c.plays === 1 ? "play" : "plays"}
                {c.best_equilibrium && c.head_deg ? ` · ${(c.best_equilibrium / c.head_deg).toFixed(2)}× head size` : ""}
              </small>
              {spec && (
                <button className="chip" disabled={!valid} onClick={() => onStart(spec, "livre")}>
                  Play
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
        Achievements <small className="muted">{got}/{p.achievements.length}</small>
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
      setMsg(`Account linked: ${r.bench?.played ?? 0} skills with benchmark scores.`);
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
      <h2>Goal and scale</h2>
      <div className="row">
        <span>Daily goal:</span>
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
          KovaaK's linked ({p.bench.played} of 9 skills with Voltaic S5 benchmark scores).{" "}
          <button className="link" onClick={() => game.unlinkBench().then(onChanged)}>
            unlink
          </button>
        </p>
      ) : (
        <form className="chat-form" onSubmit={link}>
          <input
            value={account}
            onChange={(e) => setAccount(e.target.value)}
            placeholder="Steam profile link, SteamID64 or custom URL name"
            aria-label="KovaaK's Steam account"
          />
          <button className="primary" disabled={busy || !account.trim()}>
            {busy ? "Looking it up…" : "Link KovaaK's"}
          </button>
        </form>
      )}
      {msg && <p className="muted small">{msg}</p>}
    </section>
  );
}
