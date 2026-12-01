// "Your routine" (ADR 0022): every recorded match read together (the dossier), and
// the routine the planner built from it: a few days of short sessions mixing real
// KovaaK's maps that train the technique the hand misses, a drill generated for
// this player, one check map that shows the routine working, and the next
// deathmatch, recorded, which closes the loop.

import { useEffect, useState } from "react";
import { buildRoutine, fetchDossier, fetchRoutine, type Dossier, type DossierGap, type Routine, type RoutineBlock } from "../api";
import { generatedScenarios, type GameMode } from "../recorder";
import { t } from "../i18n";
import type { ScenarioSpec } from "../trainer/catalog";
import { whileWorking } from "../freshness";
import { partName, partSize, techSay } from "./BodyCard";
import { PlayChips } from "./Coach";
import Markdown from "./Markdown";
import { modeLabel } from "./RecorderPanel";

type Play = (spec: ScenarioSpec) => void;

const kindLabel = (): Record<RoutineBlock["kind"], string> => ({
  warmup: t("Warm-up", "Aquecimento"),
  technique: t("Technique", "Técnica"),
  drill: t("Your drill", "Seu drill"),
  check: t("Check", "Medição"),
  game: t("In the game", "No jogo"),
});

function techName(id: string | null | undefined, fallback = ""): string {
  return (id && techSay()[id]) || fallback || id || "";
}

function GapLine({ g }: { g: DossierGap }) {
  const trend =
    g.trend === null
      ? null
      : g.trend <= -0.1
        ? t("getting better", "melhorando")
        : g.trend >= 0.1
          ? t("getting worse", "piorando")
          : t("steady", "estável");
  return (
    <li>
      <strong>{techName(g.technique, g.name)}</strong>{" "}
      <span className="muted">
        {t(`· in ${g.seen_in} of ${g.of} matches`, `· em ${g.seen_in} de ${g.of} partidas`)}
        {trend && ` · ${trend}`}
      </span>
    </li>
  );
}

function DossierCard({ d }: { d: Dossier }) {
  const modes = Object.entries(d.modes)
    .map(([m, n]) => `${n} ${m === "unknown" ? t("not set", "sem modo") : modeLabel(m as GameMode)}`)
    .join(" · ");
  const parts = d.hand?.parts;
  const weak = parts?.weakest ?? null;
  const consistent = d.gaps.filter((g) => g.consistent && g.gap >= 0.4).slice(0, 4);
  const signs = d.hand?.tension?.signs ?? [];
  return (
    <div className="dossier">
      <p>
        {t(
          `Your ${d.matches} latest matches read together: ${d.duels} duels`,
          `Suas ${d.matches} últimas partidas lidas juntas: ${d.duels} duelos`,
        )}
        {modes && <span className="muted"> ({modes})</span>}.
      </p>
      {consistent.length > 0 ? (
        <>
          <h4>{t("What keeps showing up", "O que se repete")}</h4>
          <ul className="small">
            {consistent.map((g) => (
              <GapLine key={g.technique} g={g} />
            ))}
          </ul>
        </>
      ) : (
        d.matches > 0 && <p className="muted small">{t("No weakness repeats across your matches yet.", "Nenhum ponto fraco se repete entre as suas partidas ainda.")}</p>
      )}
      {weak && (
        <p className="small">
          {t("Where the aim breaks: ", "Onde a mira quebra: ")}
          <strong>{partName()[weak]}</strong> <span className="muted">({partSize()[weak]})</span>
          {parts?.by_part[weak]?.moves !== undefined &&
            t(`, from ${parts.by_part[weak]!.moves} moves across your matches`, `, em ${parts.by_part[weak]!.moves} movimentos somando as partidas`)}
          .
        </p>
      )}
      {signs.length > 0 && (
        <p className="small muted">
          {t(
            "A tension hint came back in more than one match (shaky stops or moves in steps). It's a hint, not a measurement: notice whether you squeeze the mouse when you brake.",
            "Um indício de tensão voltou em mais de uma partida (paradas tremidas ou movimentos em degraus). É um indício, não uma medida: repare se você aperta o mouse ao frear.",
          )}
        </p>
      )}
    </div>
  );
}

function BlockRow({ b, drills, onPlay }: { b: RoutineBlock; drills: ScenarioSpec[]; onPlay: Play }) {
  const drill = b.drill_id ? drills.find((d) => d.id === b.drill_id) : undefined;
  return (
    <li className={`rt-block rt-${b.kind}`}>
      <div className="rt-head">
        <span className="rt-kind">{kindLabel()[b.kind]}</span>
        <span className="muted small">{b.minutes} min</span>
        {b.technique && <span className="muted small">· {techName(b.technique)}</span>}
      </div>
      <div className="rt-what">
        {b.kind === "game" ? (
          <span>{b.task}</span>
        ) : b.kind === "drill" ? (
          <>
            <strong>{b.name ?? b.drill_id}</strong>{" "}
            {drill && (
              <button className="chip" onClick={() => onPlay(drill)}>
                ▶ {t("Play", "Jogar")}
              </button>
            )}
          </>
        ) : (
          <>
            <strong>{b.map}</strong>
            {b.map && <PlayChips text={b.map} onPlay={onPlay} />}
          </>
        )}
      </div>
      {b.cue && <p className="small rt-cue">{b.cue}</p>}
    </li>
  );
}

function RoutineView({ r, onPlay }: { r: Routine; onPlay: Play }) {
  const [drills, setDrills] = useState<ScenarioSpec[]>([]);
  useEffect(() => {
    generatedScenarios().then(setDrills, () => undefined);
  }, [r.id]);
  return (
    <div className="routine">
      <h3>{r.title}</h3>
      <p className="muted small">
        {t(
          `${r.per_week}× a week · built on ${r.created_at} from ${r.based_on.matches} matches (${r.based_on.duels} duels)`,
          `${r.per_week}× por semana · montada em ${r.created_at} a partir de ${r.based_on.matches} partidas (${r.based_on.duels} duelos)`,
        )}
      </p>
      {(r.explanation || r.summary) && (
        <div className="small rt-expl">
          <Markdown text={r.explanation || r.summary} />
        </div>
      )}
      <div className="rt-focus">
        {r.focus.map((f) => (
          <span key={f.technique} className="chip" title={f.why}>
            {techName(f.technique)}
          </span>
        ))}
      </div>
      <div className="rt-days">
        {r.days.map((d) => (
          <section key={d.name} className="rt-day">
            <h4>
              {d.name} <span className="muted small">· {d.minutes} min</span>
            </h4>
            <ol>
              {d.blocks.map((b, i) => (
                <BlockRow key={i} b={b} drills={drills} onPlay={onPlay} />
              ))}
            </ol>
          </section>
        ))}
      </div>
      <p className="small">
        <strong>{t("Check: ", "Medição: ")}</strong>
        {r.check.map} <span className="muted">— {r.check.how}</span>
        <PlayChips text={r.check.map} onPlay={onPlay} />
      </p>
      {r.review_when && (
        <p className="small muted">
          {t("New routine: ", "Nova rotina: ")}
          {r.review_when}
        </p>
      )}
    </div>
  );
}

export default function RoutinePanel({ onPlay }: { onPlay: Play }) {
  const [dossier, setDossier] = useState<Dossier | null>(null);
  const [routine, setRoutine] = useState<Routine | null>(null);
  const [request, setRequest] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchDossier().then(setDossier, (e) => setError((e as Error).message));
    fetchRoutine().then(setRoutine, () => undefined);
  }, []);

  async function make() {
    setBusy(true);
    setError(null);
    try {
      await whileWorking(async () => setRoutine(await buildRoutine(request)));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel">
      <h3>{t("Your routine", "Sua rotina")}</h3>
      <p className="muted small">
        {t(
          "Lakaim reads all your recorded matches together: a weakness that shows up in most of them is yours, one that showed up once may be that match. From that, it builds a few days of training with KovaaK's maps that train the technique your hand misses, a drill made for you, and one map to check that it works.",
          "O Lakaim lê todas as suas partidas gravadas juntas: um ponto fraco que aparece na maioria delas é seu, um que apareceu uma vez pode ser daquela partida. A partir disso ele monta alguns dias de treino com mapas do KovaaK's que treinam a técnica que falta na sua mão, um drill feito para você e um mapa para medir se está funcionando.",
        )}
      </p>
      {dossier && <DossierCard d={dossier} />}
      {dossier && !dossier.ready && (
        <p className="warn small">
          {t(
            `To build a routine, record ${dossier.missing.matches > 0 ? `${dossier.missing.matches} more match(es)` : "a bit more"}${dossier.missing.duels > 0 ? ` (about ${dossier.missing.duels} more duels)` : ""} in the Recorder tab. Deathmatches count.`,
            `Para montar uma rotina, grave ${dossier.missing.matches > 0 ? `mais ${dossier.missing.matches} partida(s)` : "um pouco mais"}${dossier.missing.duels > 0 ? ` (uns ${dossier.missing.duels} duelos a mais)` : ""} na aba Gravador. Deathmatch conta.`,
          )}
        </p>
      )}
      {dossier?.ready && (
        <div className="rt-make">
          <input
            type="text"
            value={request}
            maxLength={300}
            placeholder={t("Anything to consider? (optional: time per day, maps you like…)", "Algo a considerar? (opcional: tempo por dia, mapas que você curte…)")}
            onChange={(e) => setRequest(e.target.value)}
          />
          <button className="primary" disabled={busy} onClick={make}>
            {routine ? t("Build a new routine", "Montar uma rotina nova") : t("Build my routine", "Montar minha rotina")}
          </button>
          {busy && (
            <span className="muted small pulse">
              {t("reading your matches and picking the maps… (1–3 min)", "lendo suas partidas e escolhendo os mapas… (1–3 min)")}
            </span>
          )}
        </div>
      )}
      {error && <p className="error small">{error}</p>}
      {routine && <RoutineView r={routine} onPlay={onPlay} />}
    </section>
  );
}
