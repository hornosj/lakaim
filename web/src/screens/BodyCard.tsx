// "How your hand played": the body read (backend/lakaim/body.py) in plain
// words. Nobody measures a flick in degrees: here a move is small (fingers),
// medium (wrist) or big (arm) by its size on the mousepad at the player's
// sensitivity, errors are counts, reaction is seconds, and tension shows up as
// hints with a question, never as a verdict. Plus "since last time", the honest
// before-and-after that makes training feel like it works.

import type { BodyPart, BodyRead, SinceLast, TrainMaps } from "../api";
import { t } from "../i18n";
import type { ScenarioSpec } from "../trainer/catalog";
import { PlayChips } from "./Coach";

/** what each defect is called, for "this map punishes ..." */
const defectSay = (): Record<string, string> => ({
  overflick: t("going past the target", "passar do alvo"),
  heavy_underflick: t("stopping well short", "parar muito antes do alvo"),
  no_predict: t("trailing behind a moving target", "ficar atrás de um alvo em movimento"),
  over_predict: t("betting on where the target will turn", "apostar na virada do alvo"),
  over_confirm: t("waiting too long to click", "esperar demais para clicar"),
  shoot_through: t("clicking while still sliding", "clicar ainda deslizando"),
  slow_correction: t("slow fixes", "ajustes lentos"),
  tension_stop: t("braking the flick by tensing", "frear o flick tensionando"),
  death_grip: t("a tense grip", "pegada tensa"),
  loose_grip: t("a grip too loose for the click", "pegada solta demais para o clique"),
  micro_noise: t("shaky small fixes", "ajustes pequenos tremidos"),
  finger_noise: t("imprecise finger moves", "movimentos de dedo imprecisos"),
  arm_noise: t("imprecise arm moves", "movimentos de braço imprecisos"),
  flick_noise: t("imprecise flicks", "flicks imprecisos"),
  vertical: t("height errors", "erros de altura"),
  slow_reaction: t("slow reaction", "reação lenta"),
  jerky_pursuit: t("jerky following", "acompanhar aos trancos"),
});

export const techSay = (): Record<string, string> => ({
  reaction: t("reaction", "reação"),
  flick_start: t("the start of the flick", "o começo do flick"),
  braking: t("braking on the target", "frear no alvo"),
  commit: t("committing to the flick", "comprometer o flick"),
  micro: t("micro-adjustment", "microajuste"),
  shot_timing: t("shot timing", "timing do tiro"),
  vertical: t("height control", "controle de altura"),
  placement: t("crosshair placement", "posicionamento da mira"),
  strafe_follow: t("following a strafe", "acompanhar strafe"),
  grip: t("a light grip", "pegada leve"),
  smooth_tracking: t("smooth tracking", "tracking suave"),
  switching: t("switching targets", "troca de alvo"),
  arm_control: t("arm control", "controle de braço"),
});

function TrainList({ train, onPlay }: { train?: TrainMaps | null; onPlay?: (spec: ScenarioSpec) => void }) {
  if (!train || !train.maps.length) return null;
  return (
    <div className="body-train">
      <h4>{t("Maps that train this", "Mapas que treinam isso")}</h4>
      <p className="small muted">
        {t(
          "Not maps that look like the game: maps that train the technique behind your mistakes, with moves on the part of your arm that fails at your sens.",
          "Não são mapas que parecem o jogo: são mapas que treinam a técnica por trás dos seus erros, com movimentos na parte do braço que falha na sua sens.",
        )}
      </p>
      <ul className="small">
        {train.maps.slice(0, 3).map((m) => (
          <li key={m.id}>
            <strong>{m.name}</strong>
            {" — "}
            {t(`trains ${techSay()[m.trains] ?? m.trains_name}`, `treina ${techSay()[m.trains] ?? m.trains_name}`)}
            {m.defect && t(` (fixes ${defectSay()[m.defect] ?? m.punishes})`, ` (corrige ${defectSay()[m.defect] ?? m.punishes})`)}
            {m.at_player_sens &&
              t(
                ` · at your sens, moves of ~${m.at_player_sens.typical_move_cm.toFixed(1)} cm (${m.at_player_sens.trains})`,
                ` · na sua sens, movimentos de ~${m.at_player_sens.typical_move_cm.toFixed(1).replace(".", ",")} cm (${{ fingers: "dedos", wrist: "punho", arm: "braço" }[m.at_player_sens.trains]})`,
              )}
          </li>
        ))}
      </ul>
      <PlayChips text={train.maps.slice(0, 3).map((m) => m.name).join(" · ")} onPlay={onPlay} />
    </div>
  );
}

export const partName = (): Record<BodyPart, string> => ({
  fingers: t("Fingers", "Dedos"),
  wrist: t("Wrist", "Punho"),
  arm: t("Arm", "Braço"),
});

export const partSize = (): Record<BodyPart, string> => ({
  fingers: t("small moves, under ~1 cm on the pad", "movimentos pequenos, até ~1 cm no mousepad"),
  wrist: t("medium moves, ~1–5 cm on the pad", "movimentos médios, ~1–5 cm no mousepad"),
  arm: t("big moves, over ~5 cm on the pad", "movimentos grandes, mais de ~5 cm no mousepad"),
});

const partTip = (): Record<BodyPart, string> => ({
  arm: t(
    "Move from the elbow and shoulder with the forearm resting lightly so it slides; keep the wrist quiet and let the arm slow down a little earlier.",
    "Mova a partir do cotovelo e do ombro, com o antebraço apoiado de leve para deslizar; deixe o punho quieto e o braço desacelerar um pouco antes.",
  ),
  wrist: t(
    "Let the wrist pivot freely on the pad (don't lock it), and hand long moves over to the arm before the wrist runs out.",
    "Deixe o punho girar solto no mousepad (sem travar), e passe os movimentos longos para o braço antes do punho acabar.",
  ),
  fingers: t(
    "A lighter fingertip contact lets the fingers nudge the mouse, especially up and down; small targets train it.",
    "Um toque mais leve na ponta dos dedos deixa eles empurrarem o mouse, principalmente para cima e para baixo; alvos pequenos treinam isso.",
  ),
});

function count(rate: number | null | undefined, n: number | undefined): string {
  if (rate === null || rate === undefined || !n) return "—";
  return t(`${Math.round(rate * n)} of ${n}`, `${Math.round(rate * n)} de ${n}`);
}

function secs(ms: number): string {
  return `${(ms / 1000).toFixed(2).replace(".", t(".", ","))} s`;
}

function Change({ c }: { c: SinceLast["changes"][number] }) {
  const label: Record<string, string> = {
    kills_per_minute: t("Kills per minute", "Abates por minuto"),
    accuracy: t("Accuracy", "Acerto"),
    time_on_target: t("Time on target", "Tempo na mira"),
    reaction: t("Reaction", "Reação"),
    flicks_past: t("Flicks going past the target", "Flicks passando do alvo"),
    two_plus_fixes: t("Flicks needing 2+ fixes", "Flicks com 2+ ajustes"),
    tension_signs: t("Tension hints", "Indícios de tensão"),
    clean_fingers: t("Clean small moves (fingers)", "Movimentos pequenos limpos (dedos)"),
    clean_wrist: t("Clean medium moves (wrist)", "Movimentos médios limpos (punho)"),
    clean_arm: t("Clean big moves (arm)", "Movimentos grandes limpos (braço)"),
  };
  const fmt = (v: number) =>
    c.unit === "%" ? `${Math.round(v * 100)}%` : c.unit === "ms" ? secs(v) : c.unit === "per_min" ? v.toFixed(0) : String(v);
  return (
    <li className={c.better ? "body-better" : "body-worse"}>
      <span aria-hidden>{c.better ? "▲" : "▼"}</span> {label[c.key] ?? c.key}: {fmt(c.before)} → <strong>{fmt(c.after)}</strong>
    </li>
  );
}

export function SinceLastCard({ since }: { since?: SinceLast | null }) {
  if (!since) return null;
  const better = since.changes.filter((c) => c.better);
  return (
    <div className="body-since">
      <h4>{t("Since last time", "Desde a última vez")}</h4>
      {since.changes.length === 0 ? (
        <p className="small muted">
          {t(
            "About the same as last time: nothing moved beyond the usual day-to-day swing. Steady is fine; the change shows over several sessions.",
            "Parecido com a última vez: nada mudou além da variação normal de um dia para o outro. Firme está bom; a mudança aparece ao longo de várias sessões.",
          )}
        </p>
      ) : (
        <>
          {better.length > 0 && (
            <p className="small">
              {better.length === 1
                ? t("1 thing got better since your last run of this scenario.", "1 coisa melhorou desde a sua última vez neste cenário.")
                : t(
                    `${better.length} things got better since your last run of this scenario.`,
                    `${better.length} coisas melhoraram desde a sua última vez neste cenário.`,
                  )}
            </p>
          )}
          <ul className="body-changes small">
            {since.changes.map((c) => (
              <Change key={c.key} c={c} />
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

export default function BodyCard({
  body,
  since,
  context,
  train,
  onPlay,
}: {
  body?: BodyRead | null;
  since?: SinceLast | null;
  context: "session" | "match";
  train?: TrainMaps | null;
  onPlay?: (spec: ScenarioSpec) => void;
}) {
  if (!body || body.error) return null;
  const parts = body.parts;
  const tension = body.tension;
  const lines: { tone: "good" | "bad" | "info"; text: string }[] = [];

  // flick habit
  const fl = body.flicks;
  if (fl) {
    if (fl.habit === "past")
      lines.push({ tone: "bad", text: t(`${count(fl.past, fl.moves)} flicks went past the target.`, `${count(fl.past, fl.moves)} flicks passaram do alvo.`) });
    else if (fl.habit === "short")
      lines.push({
        tone: "bad",
        text: t(`${count(fl.short, fl.moves)} flicks stopped well short (a little short is fine; this much costs time).`, `${count(fl.short, fl.moves)} flicks pararam bem antes (um pouco antes é bom; isso tudo custa tempo).`),
      });
    else if (fl.past < 0.2)
      lines.push({ tone: "good", text: t(`Your flicks land well: ${count(fl.past, fl.moves)} went past.`, `Seus flicks pousam bem: ${count(fl.past, fl.moves)} passaram.`) });
    else
      lines.push({ tone: "info", text: t(`${count(fl.past, fl.moves)} flicks went past the target.`, `${count(fl.past, fl.moves)} flicks passaram do alvo.`) });
    if (fl.two_plus_fixes !== null && fl.two_plus_fixes >= 0.3)
      lines.push({ tone: "bad", text: t(`${count(fl.two_plus_fixes, fl.moves)} needed two or more fixes.`, `${count(fl.two_plus_fixes, fl.moves)} precisaram de dois ou mais ajustes.`) });
  }
  // reaction
  const rx = body.reaction;
  if (rx) {
    const word = { fast: t("fast", "rápida"), normal: t("normal", "normal"), slow: t("slower than usual", "mais lenta que o normal") }[rx.band];
    lines.push({
      tone: rx.band === "slow" ? "bad" : rx.band === "fast" ? "good" : "info",
      text: t(`Reaction ${secs(rx.median_ms)}: ${word} (0.20–0.25 s is normal).`, `Reação de ${secs(rx.median_ms)}: ${word} (0,20–0,25 s é o normal).`),
    });
  }
  // clicks
  const ck = body.clicks;
  if (ck) {
    if ((ck.sliding ?? 0) >= 0.3)
      lines.push({ tone: "bad", text: t(`${count(ck.sliding, ck.clicks)} shots left with the crosshair still sliding.`, `${count(ck.sliding, ck.clicks)} tiros saíram com a mira ainda deslizando.`) });
    if ((ck.hesitating ?? 0) >= 0.3)
      lines.push({ tone: "bad", text: t(`${count(ck.hesitating, ck.clicks)} shots waited too long on the target: click when you're on it.`, `${count(ck.hesitating, ck.clicks)} tiros esperaram demais no alvo: clique quando estiver em cima.`) });
    if ((ck.before_reaching ?? 0) >= 0.3)
      lines.push({ tone: "bad", text: t(`${count(ck.before_reaching, ck.clicks)} first shots left before reaching the head.`, `${count(ck.before_reaching, ck.clicks)} primeiros tiros saíram antes de chegar na cabeça.`) });
  }
  // tracking
  const tk = body.tracking;
  if (tk?.pattern === "behind")
    lines.push({ tone: "bad", text: t("Your crosshair trails behind the target: move with it, at its speed.", "Sua mira fica atrás do alvo: mova junto com ele, na velocidade dele.") });
  else if (tk?.pattern === "ahead")
    lines.push({ tone: "bad", text: t("Your crosshair runs ahead of the target: don't bet on the turn, react to it.", "Sua mira vai à frente do alvo: não aposte na virada, reaja a ela.") });
  else if (tk?.pattern === "on_it") lines.push({ tone: "good", text: t("Your crosshair stays with the target.", "Sua mira fica junto do alvo.") });
  if (tk?.turn_ms !== undefined)
    lines.push({ tone: tk.turn_ms > 350 ? "bad" : "info", text: t(`When it turns, you're back on it in ${secs(tk.turn_ms)}.`, `Quando ele vira, você volta nele em ${secs(tk.turn_ms)}.`) });
  if (tk?.strafe_gap_in_heads !== undefined)
    lines.push({
      tone: tk.strafe_gap_in_heads > 1 ? "bad" : "info",
      text: t(`On strafing enemies the crosshair sat ~${tk.strafe_gap_in_heads.toFixed(1)} heads away from the head.`, `Em inimigos fazendo strafe a mira ficou a ~${tk.strafe_gap_in_heads.toFixed(1).replace(".", ",")} cabeças da cabeça.`),
    });

  const tensionLines: string[] = [];
  for (const s of tension?.signs ?? []) {
    if (s.sign === "shaky_landing")
      tensionLines.push(
        t(
          `Your hand shook right after ${count(s.rate, s.n)} flicks stopped. That often means braking the flick by tensing: put the effort at the start and let it slow down by itself.`,
          `Sua mão tremeu logo depois que ${count(s.rate, s.n)} flicks pararam. Isso costuma ser frear o flick tensionando: ponha a força no começo e deixe ele desacelerar sozinho.`,
        ),
      );
    if (s.sign === "stepped_moves")
      tensionLines.push(
        t(
          "Slow moves came out in little steps. That often means pressing the mouse into the pad: let it glide.",
          "Movimentos lentos saíram em degraus. Isso costuma ser o mouse apertado contra o mousepad: deixe ele deslizar.",
        ),
      );
    if (s.sign === "tremor_holding")
      tensionLines.push(
        t(
          "More shake than usual while holding still: a tight grip makes the natural tremor bigger. Try the squeeze test: grip hard for 3 s, let go, and play at a third of that.",
          "Mais tremor que o normal com a mira parada: a pegada apertada aumenta o tremor natural. Faça o teste: aperte forte por 3 s, solte e jogue com um terço dessa força.",
        ),
      );
  }
  if (tension?.loose_click)
    tensionLines.push(
      t(
        `The mouse moved ~${tension.loose_click.mm.toFixed(1)} mm when you clicked: the grip may be too loose for the click.`,
        `O mouse andou ~${tension.loose_click.mm.toFixed(1).replace(".", ",")} mm quando você clicou: a pegada pode estar solta demais para o clique.`,
      ),
    );

  const shown = (["fingers", "wrist", "arm"] as BodyPart[]).filter((p) => parts?.by_part[p]);
  return (
    <section className="panel body-card">
      <h3>{context === "match" ? t("How your hand played the match", "Como sua mão jogou a partida") : t("How your hand played", "Como sua mão jogou")}</h3>
      <SinceLastCard since={since} />

      {parts && parts.kind === "pursuit" && (
        <div className="body-parts">
          <p className="small muted">
            {t(
              `Following the target, your hand moved at ~${(parts.median_cm_s ?? 0).toFixed(0)} cm/s on the pad. Who carried it:`,
              `Seguindo o alvo, sua mão andou a ~${(parts.median_cm_s ?? 0).toFixed(0)} cm/s no mousepad. Quem carregou:`,
            )}
          </p>
          {shown.map((p) => (
            <div key={p} className="body-part">
              <span className="body-part-name">{partName()[p]}</span>
              <span className="body-bar">
                <span style={{ width: `${Math.round((parts.by_part[p]?.share ?? 0) * 100)}%` }} />
              </span>
              <span className="small muted">{Math.round((parts.by_part[p]?.share ?? 0) * 100)}%</span>
            </div>
          ))}
        </div>
      )}

      {parts && parts.kind !== "pursuit" && (
        <div className="body-parts">
          <p className="small muted">
            {t(
              `At your sensitivity (${body.cm_per_360?.toFixed(0)} cm per 360°), each move's size on the pad says which part of the arm made it:`,
              `Na sua sensibilidade (${body.cm_per_360?.toFixed(0)} cm por 360°), o tamanho de cada movimento no mousepad diz que parte do braço fez:`,
            )}
          </p>
          {shown.map((p) => {
            const v = parts.by_part[p]!;
            const weak = parts.weakest === p;
            return (
              <div key={p} className={`body-part${weak ? " weak" : ""}`}>
                <span className="body-part-name" title={partSize()[p]}>
                  {partName()[p]}
                </span>
                <span className="body-bar">
                  <span style={{ width: `${Math.round(v.share * 100)}%` }} />
                </span>
                <span className="small">
                  {v.moves} {t("moves", "movimentos")}
                  {v.past !== null && v.past !== undefined && <> · {t("past", "passou")} {count(v.past, v.moves)}</>}
                  {v.fixed !== null && v.fixed !== undefined && <> · {t("fixed", "ajustou")} {count(v.fixed, v.moves)}</>}
                </span>
              </div>
            );
          })}
          {parts.weakest && (
            <p className="body-focus">
              <strong>
                {t(`Your aim breaks most on ${partSize()[parts.weakest]}: work for the ${partName()[parts.weakest].toLowerCase()}.`, `Sua mira quebra mais nos ${partSize()[parts.weakest]}: trabalho ${{ fingers: "dos dedos", wrist: "do punho", arm: "do braço" }[parts.weakest]}.`)}
              </strong>{" "}
              {partTip()[parts.weakest]}
            </p>
          )}
        </div>
      )}

      {body.missing === "dpi" && (
        <p className="small muted">
          {t(
            "Tell us your mouse DPI (Setup) to see which part of your arm makes each move.",
            "Informe o DPI do seu mouse (Configuração) para ver qual parte do braço faz cada movimento.",
          )}
        </p>
      )}

      {lines.length > 0 && (
        <ul className="body-lines small">
          {lines.map((l) => (
            <li key={l.text} className={`body-${l.tone}`}>
              {l.text}
            </li>
          ))}
        </ul>
      )}

      {tensionLines.length > 0 && (
        <div className="body-tension">
          <h4>{t("Tension hints", "Indícios de tensão")}</h4>
          <ul className="small">
            {tensionLines.map((l) => (
              <li key={l}>{l}</li>
            ))}
          </ul>
          <p className="small muted">
            {t(
              "The mouse can't measure grip force: these are hints. How did your hand feel?",
              "O mouse não mede a força da pegada: são indícios. Como sua mão estava?",
            )}
          </p>
        </div>
      )}
      <TrainList train={train} onPlay={onPlay} />
    </section>
  );
}
