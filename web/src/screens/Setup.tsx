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
  { id: "cm360", label: "cm/360 direto" },
];

const DIAGNOSTIC: { id: ScenarioId; title: string; text: string }[] = [
  { id: "flick", title: "Flick", text: "Um alvo por vez, numa direção sorteada. Mede reação, direção, overshoot e correções." },
  { id: "tracking", title: "Tracking", text: "Um alvo que muda de direção. Mede tempo na mira, erro e atraso ao realinhar." },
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
        <h2>Sua sensibilidade</h2>
        <p className="muted">Use a mesma do seu jogo: o Lakaim mede o seu braço, não o do jogo.</p>
        <div className="fields">
          <label>
            DPI do mouse
            <input type="number" min={100} step={50} value={settings.dpi} onChange={(e) => update({ dpi: Number(e.target.value) })} />
          </label>
          <label>
            Jogo
            <select value={settings.game} onChange={(e) => update({ game: e.target.value as GameSens })}>
              {GAMES.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            {settings.game === "cm360" ? "cm/360" : "Sens no jogo"}
            <input type="number" min={0.01} step={0.01} value={settings.sens} onChange={(e) => update({ sens: Number(e.target.value) })} />
          </label>
          <label>
            FOV horizontal
            <input type="number" min={60} max={130} value={settings.fovH} onChange={(e) => update({ fovH: Number(e.target.value) })} />
          </label>
        </div>
        <p className="muted small">{Number.isFinite(cm) ? `${cm.toFixed(1)} cm/360` : "Preencha os campos"}</p>
      </section>

      {p.error && <p className="error">{p.error}</p>}

      <nav className="tabs" role="tablist">
        {(
          [
            ["trilha", "Trilha"],
            ["cenarios", "Cenários"],
            ["mapas", "Mapas"],
            ["gravador", "Gravador"],
            ["aparencia", "Aparência"],
            ["som", "Som"],
            ["kovaaks", "KovaaK's"],
            ["controles", "Controles"],
            ...(p.isOwner ? [["jogadores", "Jogadores"]] : []),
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
        Funciona melhor no Chrome ou no Edge, que leem o mouse cru (sem a aceleração do Windows). Esc interrompe a sessão.
      </p>
    </main>
  );
}

// ------------------------------------------------------------ cenários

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
            <h3>Gerados para você</h3>
          </div>
          <div className="scenarios">
            {generated.slice(0, 6).map((g) => (
              <button key={g.id} className="scenario adaptive" disabled={!valid} onClick={() => onStart(g.id, g)}>
                <strong>{g.name}</strong>
                <span>{g.blurb}</span>
                <em>
                  {g.motion.kind === "static" ? "alvo parado" : `strafe a ${"speed" in g.motion ? Math.round(g.motion.speed) : 0}°/s`} ·
                  cabeça de {g.radiusDeg.toFixed(2)}° · {g.source?.created_at}
                </em>
              </button>
            ))}
          </div>
        </section>
      )}
      <div className="tiers" role="radiogroup" aria-label="Nível dos cenários">
        <span className="muted small">Nível:</span>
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
                    <em>40 segundos · alimenta o coach com medidas finas</em>
                  </button>
                ))
              : familiesOf(c.id as Exclude<Category, "diagnostico">).map((f) => (
                  <button key={f.family} className="scenario" disabled={!valid} onClick={() => onStart(`${f.family}-${tier}`)}>
                    <strong>
                      {f.kvk[tier]} <small className="muted">· {f.subcategory}</small>
                    </strong>
                    <span>{f.blurb}</span>
                    <em>
                      {TIERS.find((t) => t.id === tier)!.label} · 60 s · na mesma categoria: {f.voltaic[1]}
                    </em>
                  </button>
                ))}
          </div>
        </section>
      ))}
      <section className="cat">
        <div className="cat-head">
          <h3>Adaptativo</h3>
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
                  A velocidade do alvo se ajusta a você, alvo a alvo, até você acertar ~70%. O resultado é a velocidade em que você
                  estabiliza.
                </span>
                <em>60 s · cada alvo é um teste: sem errar tiro e em até 2 s</em>
              </button>
            ))}
        </div>
      </section>
      <p className="muted small">
        Nomes e categorias do benchmark Voltaic S5 do KovaaK's (nível {TIERS.find((t) => t.id === tier)!.voltaic}). Os
        parâmetros são do motor do Lakaim, no navegador: o placar daqui não se compara um a um com o do KovaaK's.
      </p>
    </>
  );
}

// ----------------------------------------------------------- aparência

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
        {a.preset === "custom" && <span className="chip on">Personalizado</span>}
        {a.preset.startsWith("kvk:") && <span className="chip on">KovaaK's: {a.preset.slice(4)}</span>}
      </div>
      <Preview a={a} />
      <div className="fields">
        <label>
          Fundo
          <select value={a.background} onChange={(e) => set({ background: e.target.value as Background })}>
            <option value="grade">Grade</option>
            <option value="liso">Liso</option>
            <option value="pontos">Pontos</option>
            <option value="ceu">Gradiente</option>
          </select>
        </label>
        <label>
          Cor do fundo
          <input type="color" value={a.bgColor} onChange={(e) => set({ bgColor: e.target.value })} />
        </label>
        <label>
          Cor da grade / gradiente
          <input type="color" value={a.bgColor2} onChange={(e) => set({ bgColor2: e.target.value })} />
        </label>
        <label>
          Alvo
          <select value={a.targetStyle} onChange={(e) => set({ targetStyle: e.target.value as TargetStyle })}>
            <option value="esfera">Esfera</option>
            <option value="plano">Chapado</option>
            <option value="anel">Anel</option>
            <option value="contorno">Só contorno</option>
          </select>
        </label>
        <label>
          Cor do alvo
          <input type="color" value={a.targetColor} onChange={(e) => set({ targetColor: e.target.value })} />
        </label>
        <label>
          Cor com a mira em cima
          <input type="color" value={a.onTargetColor} onChange={(e) => set({ onTargetColor: e.target.value })} />
        </label>
        <label>
          Mira
          <select value={a.crosshair} onChange={(e) => set({ crosshair: e.target.value as CrosshairStyle })}>
            <option value="cruz">Cruz</option>
            <option value="ponto">Ponto</option>
            <option value="cruz-ponto">Cruz com ponto</option>
            <option value="circulo">Círculo</option>
            {a.crosshairImage && <option value="imagem">Do pacote: {a.crosshairImage.replace(/\.png$/i, "")}</option>}
          </select>
        </label>
        <label>
          Cor da mira
          <input type="color" value={a.crosshairColor} onChange={(e) => set({ crosshairColor: e.target.value })} />
        </label>
        <label>
          Tamanho da mira ({a.crosshairSize}px)
          <input type="range" min={2} max={16} value={a.crosshairSize} onChange={(e) => set({ crosshairSize: Number(e.target.value) })} />
        </label>
        <label className="check">
          <input type="checkbox" checked={a.showHp} onChange={(e) => set({ showHp: e.target.checked })} />
          Anel de vida no switching
        </label>
        <label className="check">
          <input type="checkbox" checked={a.room} onChange={(e) => set({ room: e.target.checked })} />
          Paredes da sala (chão, teto e laterais)
        </label>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------- som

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
      <h3>Hitsound do abate</h3>
      <div className="presets">
        {kvkFile(s.kill) && <span className="chip on">Do pacote: {soundLabel(s.kill)}</span>}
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
          Tique contínuo com a mira no alvo (tracking e switching)
        </label>
        <label className="check">
          <input type="checkbox" checked={s.miss} onChange={(e) => set({ miss: e.target.checked })} />
          Som no clique que erra
        </label>
      </div>
      <button className="ghost" onClick={() => test()}>
        Testar
      </button>
      <p className="muted small">Mais de 400 sons do KovaaK's (abate, spawn, erro e tique) estão na aba KovaaK's.</p>
    </section>
  );
}
