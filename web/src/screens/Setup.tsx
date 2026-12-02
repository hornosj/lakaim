import { useEffect, useState } from "react";
import { type Appearance, type Background, type CrosshairStyle, type TargetStyle, PRESETS, preset } from "../trainer/appearance";
import { CATEGORIES, TIERS, families, familiesOf, type Category, type ScenarioSpec, type Tier } from "../trainer/catalog";
import { generatedScenarios } from "../recorder";
import Journey from "./Journey";
import ControlsPanel from "./ControlsPanel";
import type { Controls } from "../trainer/keys";
import Preview from "./Preview";
import KvkPanel from "./KvkPanel";
import ValCrosshairPanel from "./ValCrosshairPanel";
import MapsPanel from "./MapsPanel";
import PlayersPanel from "./PlayersPanel";
import type { SessionKind } from "../api";
import RoutinePanel from "./RoutinePanel";
import EvolutionPanel from "./EvolutionPanel";
import RecorderPanel from "./RecorderPanel";
import { KILL_SOUNDS, Sounds, kvkFile, soundLabel, type KillSound, type SoundSettings } from "../trainer/sound";
import type { GameSens, ScenarioId, Settings } from "../trainer/types";
import { cmPer360, degPerCount } from "../trainer/types";
import { t } from "../i18n";
import Home from "./Home";

// functions, not constants: they read the current language at render time
const GAMES = (): { id: GameSens; label: string }[] => [
  { id: "valorant", label: "Valorant" },
  { id: "cs2", label: "CS2 / Apex" },
  { id: "overwatch", label: "Overwatch" },
  { id: "cm360", label: t("cm/360 directly", "cm/360 direto") },
];

const DIAGNOSTIC = (): { id: ScenarioId; title: string; text: string }[] => [
  {
    id: "flick",
    title: "Flick",
    text: t(
      "One target at a time, in a random direction. Measures reaction, direction, overshoot and corrections.",
      "Um alvo por vez, numa direção sorteada. Mede reação, direção, overshoot e correções.",
    ),
  },
  {
    id: "tracking",
    title: "Tracking",
    text: t(
      "A target that changes direction. Measures time on target, error and realign delay.",
      "Um alvo que muda de direção. Mede tempo na mira, erro e atraso ao realinhar.",
    ),
  },
];

// labels of tables kept in other modules (appearance, sound), looked up by id at render time
function presetText(id: string, pr: { label: string; hint: string }): { label: string; hint: string } {
  const pt: Record<string, [string, string]> = {
    lakaim: ["Lakaim", "o padrão: parede com grade e alvo laranja"],
    estatico: ["Estático simples", "fundo liso e alvo chapado, sem distração"],
    tracking: ["Foco em tracking", "o alvo acende quando a mira está em cima; feedback contínuo"],
    contraste: ["Alto contraste", "preto, amarelo e verde: máxima leitura"],
    ceu: ["Céu", "claro, como um mapa aberto"],
  };
  const tr = pt[id];
  return tr ? { label: t(pr.label, tr[0]), hint: t(pr.hint, tr[1]) } : pr;
}

function killSoundText(id: string, label: string): string {
  const pt: Record<string, string> = { clique: "Clique", sino: "Sino", pop: "Pop", moeda: "Moeda", nenhum: "Sem som" };
  return pt[id] ? t(label, pt[id]) : label;
}

export type Tab = "trilha" | "cenarios" | "mapas" | "gravador" | "rotina" | "evolucao" | "aparencia" | "som" | "kovaaks" | "controles" | "jogadores";

interface Props {
  /** a played session that didn't reach the server: send it again */
  onResend?: () => void;
  tab: Tab;
  onTab(tab: Tab): void;
  /** the home's buttons: open a tab and bring it into view */
  onGo(tab: Tab): void;
  isOwner: boolean;
  settings: Settings;
  appearance: Appearance;
  sound: SoundSettings;
  error?: string;
  onChange(s: Settings): void;
  onAppearance(a: Appearance): void;
  onSound(s: SoundSettings): void;
  controls: Controls;
  onControls(c: Controls): void;
  onStart(s: ScenarioId, spec?: ScenarioSpec, ctx?: SessionKind): void;
  onPlacement(families: string[]): void;
}

export default function Setup(p: Props) {
  const { settings, tab, onTab: setTab } = p;

  function update(patch: Partial<Settings>) {
    const next = { ...settings, ...patch };
    next.degPerCount = degPerCount(next.game, next.sens, next.dpi);
    p.onChange(next);
  }

  const valid = settings.dpi > 0 && settings.sens > 0 && settings.fovH >= 60 && settings.fovH <= 130;
  const cm = valid ? cmPer360(settings.degPerCount, settings.dpi) : NaN;

  return (
    <main className="setup">
      <Home onGo={(target) => p.onGo(target)} />

      <section className="panel sens" id="sens">
        <h2>{t("Your sensitivity", "Sua sensibilidade")}</h2>
        <p className="muted">
          {t(
            "Use the same one as in your game: Lakaim measures your arm, not the game.",
            "Use a mesma do seu jogo: o Lakaim mede o seu braço, não o do jogo.",
          )}
        </p>
        <div className="fields">
          <label>
            {t("Mouse DPI", "DPI do mouse")}
            <input type="number" min={100} step={50} value={settings.dpi} onChange={(e) => update({ dpi: Number(e.target.value) })} />
          </label>
          <label>
            {t("Game", "Jogo")}
            <select value={settings.game} onChange={(e) => update({ game: e.target.value as GameSens })}>
              {GAMES().map((g) => (
                <option key={g.id} value={g.id}>
                  {g.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            {settings.game === "cm360" ? "cm/360" : t("In-game sens", "Sens no jogo")}
            <input type="number" min={0.01} step={0.01} value={settings.sens} onChange={(e) => update({ sens: Number(e.target.value) })} />
          </label>
          <label>
            {t("Horizontal FOV", "FOV horizontal")}
            <input type="number" min={60} max={130} value={settings.fovH} onChange={(e) => update({ fovH: Number(e.target.value) })} />
          </label>
        </div>
        <p className="muted small">
          {Number.isFinite(cm)
            ? t(
                `${cm.toFixed(1)} cm/360: a quarter turn is ${(cm / 4).toFixed(1)} cm of mousepad. With your real DPI, Lakaim can tell which part of your arm (fingers, wrist or arm) makes each move.`,
                `${cm.toFixed(1).replace(".", ",")} cm/360: um quarto de volta são ${(cm / 4).toFixed(1).replace(".", ",")} cm de mousepad. Com o seu DPI real, o Lakaim diz qual parte do braço (dedos, punho ou braço) faz cada movimento.`,
              )
            : t("Fill in the fields", "Preencha os campos")}
        </p>
      </section>

      {p.error && (
        <p className="error">
          {p.error}
          {p.onResend && (
            <>
              {" "}
              <button className="link" onClick={p.onResend}>
                {t("Send the session again", "Enviar a sessão de novo")}
              </button>
            </>
          )}
        </p>
      )}

      <nav className="tabs" role="tablist" id="tabs">
        {(
          [
            ["trilha", t("Path", "Trilha")],
            ["cenarios", t("Scenarios", "Cenários")],
            ["mapas", t("Maps", "Mapas")],
            ["gravador", t("Recorder", "Gravador")],
            ["aparencia", t("Appearance", "Aparência")],
            ["som", t("Sound", "Som")],
            ["kovaaks", "KovaaK's"],
            ["controles", t("Controls", "Controles")],
            ...(p.isOwner ? [["jogadores", t("Players", "Jogadores")]] : []),
          ] as [Tab, string][]
        ).map(([id, label]) => (
          <button key={id} role="tab" aria-selected={tab === id} className={tab === id ? "tab on" : "tab"} onClick={() => setTab(id)}>
            {label}
          </button>
        ))}
      </nav>

      {tab === "trilha" && (
        <Journey valid={valid} onStart={(spec, kind) => p.onStart(spec.id, spec, kind)} onPlacement={p.onPlacement} />
      )}
      {tab === "cenarios" && <Scenarios valid={valid} onStart={p.onStart} />}
      {tab === "mapas" && <MapsPanel valid={valid} onPlay={(spec) => p.onStart(spec.id, spec)} />}
      {tab === "gravador" && <RecorderPanel settings={settings} onPlay={(spec) => p.onStart(spec.id, spec)} />}
      {tab === "rotina" && <RoutinePanel onPlay={(spec) => p.onStart(spec.id, spec)} />}
      {tab === "evolucao" && <EvolutionPanel />}
      {tab === "aparencia" && <AppearancePanel value={p.appearance} onChange={p.onAppearance} />}
      {tab === "som" && <SoundPanel value={p.sound} onChange={p.onSound} />}
      {tab === "kovaaks" && (
        <KvkPanel
          settings={settings}
          onSettings={update}
          appearance={p.appearance}
          onAppearance={p.onAppearance}
          sound={p.sound}
          onSound={p.onSound}
        />
      )}
      {tab === "controles" && <ControlsPanel value={p.controls} onChange={p.onControls} />}
      {tab === "jogadores" && p.isOwner && <PlayersPanel />}

      <p className="muted small">
        {t(
          "Works best in Chrome or Edge, which read raw mouse input (without Windows acceleration). Esc stops the session.",
          "Funciona melhor no Chrome ou no Edge, que leem o mouse cru (sem a aceleração do Windows). Esc interrompe a sessão.",
        )}
      </p>
    </main>
  );
}

// ------------------------------------------------------------ scenarios

function Scenarios({ valid, onStart }: { valid: boolean; onStart(id: ScenarioId, spec?: ScenarioSpec): void }) {
  const [tier, setTier] = useState<Tier>("novato");
  const [generated, setGenerated] = useState<ScenarioSpec[]>([]);
  useEffect(() => {
    generatedScenarios().then(setGenerated).catch(() => setGenerated([]));
  }, []);
  return (
    <>
      {generated.length > 0 && (
        <section className="cat">
          <div className="cat-head">
            <h3>{t("Made for you", "Gerados para você")}</h3>
          </div>
          <div className="scenarios">
            {generated.slice(0, 6).map((g) => (
              <button key={g.id} className="scenario adaptive" disabled={!valid} onClick={() => onStart(g.id, g)}>
                <strong>{g.name}</strong>
                <span>{g.blurb}</span>
                {g.phases?.length ? (
                  <em>
                    {g.phases.length === 1 ? t("1 phase", "1 fase") : t(`${g.phases.length} phases`, `${g.phases.length} fases`)}:{" "}
                    {g.phases.map((p) => `${p.name} (${Math.round(p.durationMs / 1000)} s)`).join(" → ")} · {g.source?.created_at}
                  </em>
                ) : (
                  <em>
                    {g.motion.kind === "static"
                      ? t("static target", "alvo parado")
                      : t(
                          `strafe at ${"speed" in g.motion ? Math.round(g.motion.speed) : 0}°/s`,
                          `strafe a ${"speed" in g.motion ? Math.round(g.motion.speed) : 0}°/s`,
                        )}{" "}
                    · {t(`${g.radiusDeg.toFixed(2)}° head`, `cabeça de ${g.radiusDeg.toFixed(2)}°`)} · {g.source?.created_at}
                  </em>
                )}
              </button>
            ))}
          </div>
        </section>
      )}
      <div className="tiers" role="radiogroup" aria-label={t("Scenario level", "Nível dos cenários")}>
        <span className="muted small">{t("Level:", "Nível:")}</span>
        {TIERS.map((x) => (
          <button
            key={x.id}
            role="radio"
            aria-checked={tier === x.id}
            className={tier === x.id ? "chip on" : "chip"}
            onClick={() => setTier(x.id)}
          >
            {x.label}
          </button>
        ))}
      </div>
      {CATEGORIES.map((c) => (
        <section key={c.id} className="cat">
          <div className="cat-head">
            <h3>{c.id === "diagnostico" ? t("Lakaim Diagnostic", "Diagnóstico do Lakaim") : c.label}</h3>
          </div>
          <div className="scenarios">
            {c.id === "diagnostico"
              ? DIAGNOSTIC().map((s) => (
                  <button key={s.id} className="scenario" disabled={!valid} onClick={() => onStart(s.id)}>
                    <strong>{s.title}</strong>
                    <span>{s.text}</span>
                    <em>{t("40 seconds · feeds the coach fine-grained measurements", "40 segundos · alimenta o coach com medidas finas")}</em>
                  </button>
                ))
              : familiesOf(c.id as Exclude<Category, "diagnostico">).map((f) => (
                  <button key={f.family} className="scenario" disabled={!valid} onClick={() => onStart(`${f.family}-${tier}`)}>
                    <strong>
                      {f.kvk[tier]} <small className="muted">· {f.subcategory}</small>
                    </strong>
                    <span>{f.blurb}</span>
                    <em>
                      {TIERS.find((x) => x.id === tier)!.label} · 60 s · {t("same category as:", "na mesma categoria:")} {f.voltaic[1]}
                    </em>
                  </button>
                ))}
          </div>
        </section>
      ))}
      <section className="cat">
        <div className="cat-head">
          <h3>{t("Adaptive", "Adaptativo")}</h3>
        </div>
        <div className="scenarios">
          {families()
            .filter((f) => f.adaptive)
            .map((f) => (
              <button key={f.family} className="scenario adaptive" disabled={!valid} onClick={() => onStart(`${f.family}-adaptativo`)}>
                <strong>
                  {f.name} Adaptive <small className="muted">· {f.subcategory}</small>
                </strong>
                <span>
                  {t(
                    "The target speed adjusts to you, target by target, until you hit ~70%. Your result is the speed you settle at.",
                    "A velocidade do alvo se ajusta a você, alvo a alvo, até você acertar ~70%. O resultado é a velocidade em que você estabiliza.",
                  )}
                </span>
                <em>{t("60 s · each target is a trial: no missed shots, within 2 s", "60 s · cada alvo é um teste: sem errar tiro e em até 2 s")}</em>
              </button>
            ))}
        </div>
      </section>
      <p className="muted small">
        {t(
          `Names and categories from KovaaK's Voltaic S5 benchmark (${TIERS.find((x) => x.id === tier)!.voltaic} level). The parameters come from the Lakaim engine, in the browser: scores here don't compare one-to-one with KovaaK's.`,
          `Nomes e categorias do benchmark Voltaic S5 do KovaaK's (nível ${TIERS.find((x) => x.id === tier)!.voltaic}). Os parâmetros são do motor do Lakaim, no navegador: o placar daqui não se compara um a um com o do KovaaK's.`,
        )}
      </p>
    </>
  );
}

// ----------------------------------------------------------- appearance

function AppearancePanel({ value: a, onChange }: { value: Appearance; onChange(a: Appearance): void }) {
  const set = (patch: Partial<Appearance>) => onChange({ ...a, ...patch, preset: "custom" });
  return (
    <section className="panel">
      <div className="presets">
        {Object.entries(PRESETS).map(([id, pr]) => (
          <button key={id} className={a.preset === id ? "chip on" : "chip"} onClick={() => onChange(preset(id))} title={presetText(id, pr).hint}>
            {presetText(id, pr).label}
          </button>
        ))}
        {a.preset === "custom" && <span className="chip on">{t("Custom", "Personalizado")}</span>}
        {a.preset.startsWith("kvk:") && <span className="chip on">KovaaK's: {a.preset.slice(4)}</span>}
      </div>
      <Preview a={a} />
      <div className="fields">
        <label>
          {t("Background", "Fundo")}
          <select value={a.background} onChange={(e) => set({ background: e.target.value as Background })}>
            <option value="grade">{t("Grid", "Grade")}</option>
            <option value="liso">{t("Plain", "Liso")}</option>
            <option value="pontos">{t("Dots", "Pontos")}</option>
            <option value="ceu">{t("Gradient", "Gradiente")}</option>
          </select>
        </label>
        <label>
          {t("Background color", "Cor do fundo")}
          <input type="color" value={a.bgColor} onChange={(e) => set({ bgColor: e.target.value })} />
        </label>
        <label>
          {t("Grid / gradient color", "Cor da grade / gradiente")}
          <input type="color" value={a.bgColor2} onChange={(e) => set({ bgColor2: e.target.value })} />
        </label>
        <label>
          {t("Target", "Alvo")}
          <select value={a.targetStyle} onChange={(e) => set({ targetStyle: e.target.value as TargetStyle })}>
            <option value="esfera">{t("Sphere", "Esfera")}</option>
            <option value="plano">{t("Flat", "Chapado")}</option>
            <option value="anel">{t("Ring", "Anel")}</option>
            <option value="contorno">{t("Outline only", "Só contorno")}</option>
          </select>
        </label>
        <label>
          {t("Target color", "Cor do alvo")}
          <input type="color" value={a.targetColor} onChange={(e) => set({ targetColor: e.target.value })} />
        </label>
        <label>
          {t("Color with crosshair on it", "Cor com a mira em cima")}
          <input type="color" value={a.onTargetColor} onChange={(e) => set({ onTargetColor: e.target.value })} />
        </label>
        <label>
          {t("Crosshair", "Mira")}
          <select value={a.crosshair} onChange={(e) => set({ crosshair: e.target.value as CrosshairStyle })}>
            <option value="cruz">{t("Cross", "Cruz")}</option>
            <option value="ponto">{t("Dot", "Ponto")}</option>
            <option value="cruz-ponto">{t("Cross with dot", "Cruz com ponto")}</option>
            <option value="circulo">{t("Circle", "Círculo")}</option>
            {a.crosshairImage && <option value="imagem">
                {t("From the pack:", "Do pacote:")} {a.crosshairImage.replace(/\.png$/i, "")}
              </option>}
            {a.valorant && <option value="valorant">{t("My Valorant crosshair", "Minha mira do Valorant")}</option>}
          </select>
        </label>
        <label>
          {t("Crosshair color", "Cor da mira")}
          <input type="color" value={a.crosshairColor} onChange={(e) => set({ crosshairColor: e.target.value })} />
        </label>
        <label>
          {t("Crosshair size", "Tamanho da mira")} ({a.crosshairSize}px)
          <input type="range" min={2} max={16} value={a.crosshairSize} onChange={(e) => set({ crosshairSize: Number(e.target.value) })} />
        </label>
        <label className="check">
          <input type="checkbox" checked={a.showHp} onChange={(e) => set({ showHp: e.target.checked })} />
          {t("Health ring in switching", "Anel de vida no switching")}
        </label>
        <label className="check">
          <input type="checkbox" checked={a.room} onChange={(e) => set({ room: e.target.checked })} />
          {t("Room walls (floor, ceiling and sides)", "Paredes da sala (chão, teto e laterais)")}
        </label>
      </div>
      <ValCrosshairPanel appearance={a} onAppearance={(x) => onChange({ ...x, preset: "custom" })} />
    </section>
  );
}

// ---------------------------------------------------------------- sound

function SoundPanel({ value: s, onChange }: { value: SoundSettings; onChange(s: SoundSettings): void }) {
  const set = (patch: Partial<SoundSettings>) => onChange({ ...s, ...patch });
  function test(kind?: KillSound) {
    const snd = new Sounds({ ...s, kill: kind ?? s.kill, trackTick: true, miss: true });
    snd.unlock();
    snd.kill();
    window.setTimeout(() => snd.close(), 600);
  }
  return (
    <section className="panel">
      <h3>{t("Kill hitsound", "Hitsound do abate")}</h3>
      <div className="presets">
        {kvkFile(s.kill) && <span className="chip on">
            {t("From the pack:", "Do pacote:")} {soundLabel(s.kill)}
          </span>}
        {KILL_SOUNDS.map((k) => (
          <button
            key={k.id}
            className={s.kill === k.id ? "chip on" : "chip"}
            onClick={() => {
              set({ kill: k.id });
              test(k.id);
            }}
          >
            {killSoundText(k.id, k.label)}
          </button>
        ))}
      </div>
      <div className="fields">
        <label>
          Volume ({Math.round(s.volume * 100)}%)
          <input type="range" min={0} max={1} step={0.05} value={s.volume} onChange={(e) => set({ volume: Number(e.target.value) })} />
        </label>
        <label className="check">
          <input type="checkbox" checked={s.trackTick} onChange={(e) => set({ trackTick: e.target.checked })} />
          {t("Continuous tick while on target (tracking and switching)", "Tique contínuo com a mira no alvo (tracking e switching)")}
        </label>
        <label className="check">
          <input type="checkbox" checked={s.miss} onChange={(e) => set({ miss: e.target.checked })} />
          {t("Sound on a missed click", "Som no clique que erra")}
        </label>
      </div>
      <button className="ghost" onClick={() => test()}>
        {t("Test", "Testar")}
      </button>
      <p className="muted small">
        {t(
          "Over 400 KovaaK's sounds (kill, spawn, miss and tick) are in the KovaaK's tab.",
          "Mais de 400 sons do KovaaK's (abate, spawn, erro e tique) estão na aba KovaaK's.",
        )}
      </p>
    </section>
  );
}
