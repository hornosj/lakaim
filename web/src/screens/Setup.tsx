import { useEffect, useState } from "react";
import { type Appearance, type Background, type CrosshairStyle, type TargetStyle, PRESETS, preset } from "../trainer/appearance";
import { CATEGORIES, TIERS, families, familiesOf, type Category, type ScenarioSpec, type Tier } from "../trainer/catalog";
import { generatedScenarios } from "../recorder";
import Journey from "./Journey";
import ControlsPanel from "./ControlsPanel";
import type { Controls } from "../trainer/keys";
import Preview from "./Preview";
import KvkPanel from "./KvkPanel";
import MapsPanel from "./MapsPanel";
import PlayersPanel from "./PlayersPanel";
import type { SessionKind } from "../api";
import RecorderPanel from "./RecorderPanel";
import { KILL_SOUNDS, Sounds, kvkFile, soundLabel, type KillSound, type SoundSettings } from "../trainer/sound";
import type { GameSens, ScenarioId, Settings } from "../trainer/types";
import { cmPer360, degPerCount } from "../trainer/types";

const GAMES: { id: GameSens; label: string }[] = [
  { id: "valorant", label: "Valorant" },
  { id: "cs2", label: "CS2 / Apex" },
  { id: "overwatch", label: "Overwatch" },
  { id: "cm360", label: "cm/360 directly" },
];

const DIAGNOSTIC: { id: ScenarioId; title: string; text: string }[] = [
  { id: "flick", title: "Flick", text: "One target at a time, in a random direction. Measures reaction, direction, overshoot and corrections." },
  { id: "tracking", title: "Tracking", text: "A target that changes direction. Measures time on target, error and realign delay." },
];

type Tab = "trilha" | "cenarios" | "mapas" | "gravador" | "aparencia" | "som" | "kovaaks" | "controles" | "jogadores";

interface Props {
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
  const { settings } = p;
  const [tab, setTab] = useState<Tab>("trilha");

  function update(patch: Partial<Settings>) {
    const next = { ...settings, ...patch };
    next.degPerCount = degPerCount(next.game, next.sens, next.dpi);
    p.onChange(next);
  }

  const valid = settings.dpi > 0 && settings.sens > 0 && settings.fovH >= 60 && settings.fovH <= 130;
  const cm = valid ? cmPer360(settings.degPerCount, settings.dpi) : NaN;

  return (
    <main className="setup">
      <section className="panel">
        <h2>Your sensitivity</h2>
        <p className="muted">Use the same one as in your game: Lakaim measures your arm, not the game.</p>
        <div className="fields">
          <label>
            Mouse DPI
            <input type="number" min={100} step={50} value={settings.dpi} onChange={(e) => update({ dpi: Number(e.target.value) })} />
          </label>
          <label>
            Game
            <select value={settings.game} onChange={(e) => update({ game: e.target.value as GameSens })}>
              {GAMES.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            {settings.game === "cm360" ? "cm/360" : "In-game sens"}
            <input type="number" min={0.01} step={0.01} value={settings.sens} onChange={(e) => update({ sens: Number(e.target.value) })} />
          </label>
          <label>
            Horizontal FOV
            <input type="number" min={60} max={130} value={settings.fovH} onChange={(e) => update({ fovH: Number(e.target.value) })} />
          </label>
        </div>
        <p className="muted small">{Number.isFinite(cm) ? `${cm.toFixed(1)} cm/360` : "Fill in the fields"}</p>
      </section>

      {p.error && <p className="error">{p.error}</p>}

      <nav className="tabs" role="tablist">
        {(
          [
            ["trilha", "Path"],
            ["cenarios", "Scenarios"],
            ["mapas", "Maps"],
            ["gravador", "Recorder"],
            ["aparencia", "Appearance"],
            ["som", "Sound"],
            ["kovaaks", "KovaaK's"],
            ["controles", "Controls"],
            ...(p.isOwner ? [["jogadores", "Players"]] : []),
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
        Works best in Chrome or Edge, which read raw mouse input (without Windows acceleration). Esc stops the session.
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
            <h3>Made for you</h3>
          </div>
          <div className="scenarios">
            {generated.slice(0, 6).map((g) => (
              <button key={g.id} className="scenario adaptive" disabled={!valid} onClick={() => onStart(g.id, g)}>
                <strong>{g.name}</strong>
                <span>{g.blurb}</span>
                {g.phases?.length ? (
                  <em>
                    {g.phases.length === 1 ? "1 phase" : `${g.phases.length} phases`}:{" "}
                    {g.phases.map((p) => `${p.name} (${Math.round(p.durationMs / 1000)} s)`).join(" → ")} · {g.source?.created_at}
                  </em>
                ) : (
                  <em>
                    {g.motion.kind === "static" ? "static target" : `strafe at ${"speed" in g.motion ? Math.round(g.motion.speed) : 0}°/s`} ·
                    {g.radiusDeg.toFixed(2)}° head · {g.source?.created_at}
                  </em>
                )}
              </button>
            ))}
          </div>
        </section>
      )}
      <div className="tiers" role="radiogroup" aria-label="Scenario level">
        <span className="muted small">Level:</span>
        {TIERS.map((t) => (
          <button
            key={t.id}
            role="radio"
            aria-checked={tier === t.id}
            className={tier === t.id ? "chip on" : "chip"}
            onClick={() => setTier(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>
      {CATEGORIES.map((c) => (
        <section key={c.id} className="cat">
          <div className="cat-head">
            <h3>{c.label}</h3>
          </div>
          <div className="scenarios">
            {c.id === "diagnostico"
              ? DIAGNOSTIC.map((s) => (
                  <button key={s.id} className="scenario" disabled={!valid} onClick={() => onStart(s.id)}>
                    <strong>{s.title}</strong>
                    <span>{s.text}</span>
                    <em>40 seconds · feeds the coach fine-grained measurements</em>
                  </button>
                ))
              : familiesOf(c.id as Exclude<Category, "diagnostico">).map((f) => (
                  <button key={f.family} className="scenario" disabled={!valid} onClick={() => onStart(`${f.family}-${tier}`)}>
                    <strong>
                      {f.kvk[tier]} <small className="muted">· {f.subcategory}</small>
                    </strong>
                    <span>{f.blurb}</span>
                    <em>
                      {TIERS.find((t) => t.id === tier)!.label} · 60 s · same category as: {f.voltaic[1]}
                    </em>
                  </button>
                ))}
          </div>
        </section>
      ))}
      <section className="cat">
        <div className="cat-head">
          <h3>Adaptive</h3>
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
                  The target speed adjusts to you, target by target, until you hit ~70%. Your result is the speed you settle
                  at.
                </span>
                <em>60 s · each target is a trial: no missed shots, within 2 s</em>
              </button>
            ))}
        </div>
      </section>
      <p className="muted small">
        Names and categories from KovaaK's Voltaic S5 benchmark ({TIERS.find((t) => t.id === tier)!.voltaic} level). The
        parameters come from the Lakaim engine, in the browser: scores here don't compare one-to-one with KovaaK's.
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
          <button key={id} className={a.preset === id ? "chip on" : "chip"} onClick={() => onChange(preset(id))} title={pr.hint}>
            {pr.label}
          </button>
        ))}
        {a.preset === "custom" && <span className="chip on">Custom</span>}
        {a.preset.startsWith("kvk:") && <span className="chip on">KovaaK's: {a.preset.slice(4)}</span>}
      </div>
      <Preview a={a} />
      <div className="fields">
        <label>
          Background
          <select value={a.background} onChange={(e) => set({ background: e.target.value as Background })}>
            <option value="grade">Grid</option>
            <option value="liso">Plain</option>
            <option value="pontos">Dots</option>
            <option value="ceu">Gradient</option>
          </select>
        </label>
        <label>
          Background color
          <input type="color" value={a.bgColor} onChange={(e) => set({ bgColor: e.target.value })} />
        </label>
        <label>
          Grid / gradient color
          <input type="color" value={a.bgColor2} onChange={(e) => set({ bgColor2: e.target.value })} />
        </label>
        <label>
          Target
          <select value={a.targetStyle} onChange={(e) => set({ targetStyle: e.target.value as TargetStyle })}>
            <option value="esfera">Sphere</option>
            <option value="plano">Flat</option>
            <option value="anel">Ring</option>
            <option value="contorno">Outline only</option>
          </select>
        </label>
        <label>
          Target color
          <input type="color" value={a.targetColor} onChange={(e) => set({ targetColor: e.target.value })} />
        </label>
        <label>
          Color with crosshair on it
          <input type="color" value={a.onTargetColor} onChange={(e) => set({ onTargetColor: e.target.value })} />
        </label>
        <label>
          Crosshair
          <select value={a.crosshair} onChange={(e) => set({ crosshair: e.target.value as CrosshairStyle })}>
            <option value="cruz">Cross</option>
            <option value="ponto">Dot</option>
            <option value="cruz-ponto">Cross with dot</option>
            <option value="circulo">Circle</option>
            {a.crosshairImage && <option value="imagem">From the pack: {a.crosshairImage.replace(/\.png$/i, "")}</option>}
          </select>
        </label>
        <label>
          Crosshair color
          <input type="color" value={a.crosshairColor} onChange={(e) => set({ crosshairColor: e.target.value })} />
        </label>
        <label>
          Crosshair size ({a.crosshairSize}px)
          <input type="range" min={2} max={16} value={a.crosshairSize} onChange={(e) => set({ crosshairSize: Number(e.target.value) })} />
        </label>
        <label className="check">
          <input type="checkbox" checked={a.showHp} onChange={(e) => set({ showHp: e.target.checked })} />
          Health ring in switching
        </label>
        <label className="check">
          <input type="checkbox" checked={a.room} onChange={(e) => set({ room: e.target.checked })} />
          Room walls (floor, ceiling and sides)
        </label>
      </div>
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
      <h3>Kill hitsound</h3>
      <div className="presets">
        {kvkFile(s.kill) && <span className="chip on">From the pack: {soundLabel(s.kill)}</span>}
        {KILL_SOUNDS.map((k) => (
          <button
            key={k.id}
            className={s.kill === k.id ? "chip on" : "chip"}
            onClick={() => {
              set({ kill: k.id });
              test(k.id);
            }}
          >
            {k.label}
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
          Continuous tick while on target (tracking and switching)
        </label>
        <label className="check">
          <input type="checkbox" checked={s.miss} onChange={(e) => set({ miss: e.target.checked })} />
          Sound on a missed click
        </label>
      </div>
      <button className="ghost" onClick={() => test()}>
        Test
      </button>
      <p className="muted small">Over 400 KovaaK's sounds (kill, spawn, miss and tick) are in the KovaaK's tab.</p>
    </section>
  );
}
