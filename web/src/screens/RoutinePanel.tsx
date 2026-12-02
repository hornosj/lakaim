// "Your routine" (ADR 0022): every recorded match read together (the dossier), and
// the routine the planner built from it: a few days of short sessions mixing real
// KovaaK's maps that train the technique the hand misses, a drill generated for
// this player, one check map that shows the routine working, and the next
// deathmatch, recorded, which closes the loop.
//
// The player ticks the recordings to read (the latest 10 by default) and "Make
// routine" builds two from them, side by side: one with KovaaK's maps only, one
// that also has drills generated from their matches.

import { useEffect, useState } from "react";
import {
  buildRoutines,
  fetchDossier,
  fetchRoutines,
  type Dossier,
  type DossierGap,
  type Routine,
  type RoutineBlock,
  type RoutinePair,
  type RoutineVariant,
} from "../api";
import { generatedScenarios, serverRecordings, type GameMode, type ServerRecording } from "../recorder";
import { t } from "../i18n";
import type { ScenarioSpec } from "../trainer/catalog";
import { whileWorking } from "../freshness";
import { partName, partSize, techSay } from "./BodyCard";
import { PlayChips } from "./Coach";
import Markdown from "./Markdown";
import RoutineLife from "./RoutineLife";
import { REFRESH_EVENT } from "../api";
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
        {d.selected
          ? t(`The ${d.matches} matches you picked, read together: ${d.duels} duels`, `As ${d.matches} partidas que você escolheu, lidas juntas: ${d.duels} duelos`)
          : t(`Your ${d.matches} latest matches read together: ${d.duels} duels`, `Suas ${d.matches} últimas partidas lidas juntas: ${d.duels} duelos`)}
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
      <RoutineLife id={r.id} basedOn={r.based_on.recordings ?? []} />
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

const DEFAULT_PICK = 10; // the dossier's window: the latest 10 matches

/** "rec-20261201-153738-ab12cd" → "01/12 15:37" */
function recWhen(id: string): string {
  const m = /^rec-(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})/.exec(id);
  return m ? `${m[3]}/${m[2]} ${m[4]}:${m[5]}` : id;
}

function RecordingPicker({
  recs,
  picked,
  onChange,
}: {
  recs: ServerRecording[];
  picked: Set<string>;
  onChange(next: Set<string>): void;
}) {
  function toggle(id: string) {
    const next = new Set(picked);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    onChange(next);
  }
  return (
    <div className="rt-pick">
      <div className="rt-pick-head">
        <strong>{t("Recordings to read", "Gravações para ler")}</strong>
        <span className="muted small">{t(`${picked.size} of ${recs.length} picked`, `${picked.size} de ${recs.length} escolhidas`)}</span>
        <button className="chip" onClick={() => onChange(new Set(recs.map((r) => r.id)))}>
          {t("All", "Todas")}
        </button>
        <button className="chip" onClick={() => onChange(new Set(recs.slice(0, DEFAULT_PICK).map((r) => r.id)))}>
          {t("Latest 10", "Últimas 10")}
        </button>
        <button className="chip" onClick={() => onChange(new Set())}>
          {t("None", "Nenhuma")}
        </button>
      </div>
      <ul>
        {recs.map((r) => (
          <li key={r.id}>
            <label className={picked.has(r.id) ? "on" : ""}>
              <input type="checkbox" checked={picked.has(r.id)} onChange={() => toggle(r.id)} />
              <span className="rt-pick-when">{r.title ? r.title : recWhen(r.id)}</span>
              {r.title && <span className="muted small">{recWhen(r.id)}</span>}
              <span className="muted small">
                {r.mode ? modeLabel(r.mode) : t("mode not set", "sem modo")} · {r.summary?.duels ?? 0} {t("duels", "duelos")}
              </span>
            </label>
          </li>
        ))}
      </ul>
    </div>
  );
}

const variantLabel = (): Record<RoutineVariant, string> => ({
  kovaaks: t("KovaaK's maps only", "Só mapas do KovaaK's"),
  mixed: t("With drills made for you", "Com mapas gerados para você"),
});

export default function RoutinePanel({ onPlay }: { onPlay: Play }) {
  const [recs, setRecs] = useState<ServerRecording[] | null>(null);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [dossier, setDossier] = useState<Dossier | null>(null);
  const [routines, setRoutines] = useState<RoutinePair>({ kovaaks: null, mixed: null });
  const [show, setShow] = useState<RoutineVariant>("kovaaks");
  const [request, setRequest] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [errors, setErrors] = useState<Partial<Record<RoutineVariant, string>>>({});

  useEffect(() => {
    serverRecordings().then(
      (all) => {
        const done = all.filter((r) => (r.summary?.duels ?? 0) > 0);
        setRecs(done);
        setPicked(new Set(done.slice(0, DEFAULT_PICK).map((r) => r.id)));
      },
      () => setRecs([]),
    );
    fetchRoutines().then(
      (p) => {
        setRoutines(p);
        if (!p.kovaaks && p.mixed) setShow("mixed");
      },
      () => undefined,
    );
    // the side coach changed or rebuilt a routine
    const reload = () => fetchRoutines().then(setRoutines, () => undefined);
    window.addEventListener(REFRESH_EVENT, reload);
    return () => window.removeEventListener(REFRESH_EVENT, reload);
  }, []);

  const ids = recs === null ? null : recs.filter((r) => picked.has(r.id)).map((r) => r.id);
  const key = ids === null ? null : ids.join(",");
  useEffect(() => {
    if (key === null) return;
    let live = true;
    fetchDossier(key ? key.split(",") : []).then(
      (d) => live && setDossier(d),
      (e) => live && setError((e as Error).message),
    );
    return () => {
      live = false;
    };
  }, [key]);

  async function make() {
    if (!ids?.length) return;
    setBusy(true);
    setError(null);
    setErrors({});
    try {
      await whileWorking(async () => {
        const out = await buildRoutines(request, ids);
        setRoutines(out.routines);
        setErrors(out.errors);
        if (!out.routines[show]) setShow(show === "kovaaks" ? "mixed" : "kovaaks");
      });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const has = Boolean(routines.kovaaks || routines.mixed);
  const current = routines[show];
  return (
    <section className="panel">
      <h3>{t("Your routine", "Sua rotina")}</h3>
      <p className="muted small">
        {t(
          "Pick the recorded matches to read. Lakaim reads them together: a weakness that shows up in most of them is yours, one that showed up once may be that match. From that, it builds two routines of a few days: one with KovaaK's maps only, and one that also has drills it made from your matches. Both keep one map to check that it works.",
          "Escolha as partidas gravadas que entram. O Lakaim lê todas juntas: um ponto fraco que aparece na maioria delas é seu, um que apareceu uma vez pode ser daquela partida. A partir disso ele monta duas rotinas de alguns dias: uma só com mapas do KovaaK's e outra que também tem mapas que ele gerou das suas partidas. As duas têm um mapa para medir se está funcionando.",
        )}
      </p>
      {recs !== null && recs.length === 0 && (
        <p className="warn small">
          {t(
            "No processed recording in your account yet. Record a deathmatch in the Recorder tab and send it.",
            "Nenhuma gravação processada na sua conta ainda. Grave um deathmatch na aba Gravador e envie.",
          )}
        </p>
      )}
      {recs !== null && recs.length > 0 && <RecordingPicker recs={recs} picked={picked} onChange={setPicked} />}
      {dossier && dossier.matches > 0 && <DossierCard d={dossier} />}
      {dossier?.thin && dossier.matches > 0 && (
        <p className="warn small">
          {t(
            "Few matches or duels picked (a solid read needs 3 matches and 150 duels): the routine will be a first guess.",
            "Poucas partidas ou duelos escolhidos (uma leitura firme pede 3 partidas e 150 duelos): a rotina vai ser um primeiro palpite.",
          )}
        </p>
      )}
      {recs !== null && recs.length > 0 && (
        <div className="rt-make">
          <input
            type="text"
            value={request}
            maxLength={300}
            placeholder={t("Anything to consider? (optional: time per day, maps you like…)", "Algo a considerar? (opcional: tempo por dia, mapas que você curte…)")}
            onChange={(e) => setRequest(e.target.value)}
          />
          <button className="primary" disabled={busy || !ids?.length} onClick={make}>
            {t("Make routine", "Fazer rotina")}
          </button>
          {busy && (
            <span className="muted small pulse">
              {t("reading your matches and building both routines… (2–4 min)", "lendo suas partidas e montando as duas rotinas… (2–4 min)")}
            </span>
          )}
        </div>
      )}
      {error && <p className="error small">{error}</p>}
      {has && (
        <div className="rt-variants" role="tablist">
          {(["kovaaks", "mixed"] as RoutineVariant[]).map((v) => (
            <button key={v} role="tab" aria-selected={show === v} className={show === v ? "on" : ""} onClick={() => setShow(v)}>
              {variantLabel()[v]}
            </button>
          ))}
        </div>
      )}
      {has && errors[show] && <p className="error small">{errors[show]}</p>}
      {has && current && <RoutineView r={current} onPlay={onPlay} />}
      {has && !current && !errors[show] && (
        <p className="muted small">{t("This one hasn't been built yet: click Make routine.", "Esta ainda não foi montada: clique em Fazer rotina.")}</p>
      )}
    </section>
  );
}
