import { useEffect, useMemo, useState } from "react";
import type { Appearance } from "../trainer/appearance";
import {
  KVK_BASE,
  type KvkManifest,
  type KvkTheme,
  loadManifest,
  loadThemes,
  preloadSound,
  surfaceColor,
  themeAppearance,
} from "../trainer/kvk";
import { type KillSound, type SlotSound, type SoundSettings, kvkFile, soundLabel } from "../trainer/sound";
import type { Settings } from "../trainer/types";
import Preview from "./Preview";
import { t } from "../i18n";

interface Props {
  settings: Settings;
  onSettings(patch: Partial<Settings>): void;
  appearance: Appearance;
  onAppearance(a: Appearance): void;
  sound: SoundSettings;
  onSound(s: SoundSettings): void;
}

type Slot = "kill" | "spawn" | "missSound" | "tickSound";
// built at render time, so the labels follow the current language
function slots(): { id: Slot; label: string; hint: string }[] {
  return [
    { id: "kill", label: t("Kill", "Abate"), hint: t("plays on every target you kill", "toca a cada alvo abatido") },
    { id: "spawn", label: "Spawn", hint: t("plays when a target spawns", "toca quando um alvo nasce") },
    { id: "missSound", label: t("Miss", "Erro"), hint: t("a click that misses (turns the miss sound on)", "o clique que erra (liga o som de erro)") },
    {
      id: "tickSound",
      label: t("Tick", "Tique"),
      hint: t("continuous while on target, in tracking and switching", "contínuo com a mira no alvo, no tracking e no switching"),
    },
  ];
}

let previewCtx: AudioContext | null = null;

/** Plays a sound from the pack right now (on a click: the browser unlocks audio). */
async function play(file: string, volume: number) {
  try {
    previewCtx ??= new AudioContext({ latencyHint: "interactive" });
    if (previewCtx.state === "suspended") await previewCtx.resume();
    const buf = await preloadSound(previewCtx, file);
    if (!buf) return;
    const src = previewCtx.createBufferSource();
    src.buffer = buf;
    const g = previewCtx.createGain();
    g.gain.value = Math.max(0.05, volume);
    src.connect(g);
    g.connect(previewCtx.destination);
    src.start();
  } catch {
    /* no audio: just don't play */
  }
}

export default function KvkPanel(p: Props) {
  const [manifest, setManifest] = useState<KvkManifest | null | undefined>(undefined);
  const [themes, setThemes] = useState<KvkTheme[]>([]);
  const [themeQ, setThemeQ] = useState("");
  const [soundQ, setSoundQ] = useState("");
  const [slot, setSlot] = useState<Slot>("kill");
  const [withSens, setWithSens] = useState(false);
  const [applied, setApplied] = useState("");

  useEffect(() => {
    void loadManifest().then(setManifest);
    void loadThemes().then(setThemes);
  }, []);

  const shownThemes = useMemo(() => {
    const q = themeQ.trim().toLowerCase();
    return q ? themes.filter((t) => t.name.toLowerCase().includes(q) || t.id.toLowerCase().includes(q)) : themes;
  }, [themes, themeQ]);

  const shownSounds = useMemo(() => {
    const q = soundQ.trim().toLowerCase();
    const all = manifest?.sounds ?? [];
    return q ? all.filter((s) => s.name.toLowerCase().includes(q)) : all;
  }, [manifest, soundQ]);

  if (manifest === undefined) return <section className="panel muted">{t("Loading the pack…", "Carregando o pacote…")}</section>;
  if (manifest === null) {
    return (
      <section className="panel">
        <p className="muted">{t("The KovaaK's pack isn't published on this site (/kvk is missing).", "O pacote do KovaaK's não está publicado neste site (falta /kvk).")}</p>
      </section>
    );
  }

  const a = p.appearance;
  const s = p.sound;
  const author = manifest.author;
  const fileOf = (name: string | null) => (name ? manifest.sounds.find((x) => x.name === name)?.file ?? null : null);

  function applyTheme(t: KvkTheme) {
    p.onAppearance(themeAppearance(t, a));
  }

  function setSlotSound(id: Slot, value: SlotSound | KillSound) {
    const next = { ...s, [id]: value } as SoundSettings;
    if (id === "missSound") next.miss = value !== "nenhum";
    if (id === "tickSound") next.trackTick = value !== "nenhum";
    p.onSound(next);
  }

  function applyAuthor() {
    if (!author) return;
    const done: string[] = [];
    const th = themes.find((x) => x.id === author.theme || x.name === author.theme);
    if (th) {
      applyTheme(th);
      done.push(t(`theme ${th.name}`, `tema ${th.name}`));
    }
    const kill = fileOf(author.killSound);
    const spawn = fileOf(author.spawnSound);
    const next: SoundSettings = { ...s };
    if (kill) {
      next.kill = `kvk:${kill}`;
      done.push(t(`kill ${author.killSound}`, `abate ${author.killSound}`));
    }
    if (spawn) {
      next.spawn = `kvk:${spawn}`;
      done.push(`spawn ${author.spawnSound}`);
    }
    if (author.missVolume === 0) {
      next.miss = false;
      done.push(t("no miss sound", "sem som de erro"));
    }
    p.onSound(next);
    if (withSens && author.sensScale === "cm/360" && author.sens && author.dpi) {
      p.onSettings({ game: "cm360", sens: author.sens, dpi: author.dpi, ...(author.fov ? { fovH: author.fov } : {}) });
      done.push(`${author.sens} cm/360, ${author.dpi} DPI, FOV ${author.fov}`);
    }
    setApplied(t(`Applied: ${done.join(", ")}.`, `Aplicado: ${done.join(", ")}.`));
  }

  const current = (id: Slot): string => {
    const v = s[id];
    if (id === "missSound" && !s.miss) return t("No sound", "Sem som");
    if (id === "tickSound" && !s.trackTick) return t("No sound", "Sem som");
    if (!v) return id === "spawn" ? t("No sound", "Sem som") : t("Synthesized", "Sintetizado");
    return soundLabel(v);
  };

  const slotList = slots();

  return (
    <>
      <section className="panel">
        <h3>{manifest.name}</h3>
        <p className="muted small">
          {t(
            `${manifest.themes} themes, ${manifest.crosshairs.length} crosshairs and ${manifest.sounds.length} sounds from KovaaK's. Everything is saved in this browser, like the rest of your appearance settings.`,
            `${manifest.themes} temas, ${manifest.crosshairs.length} miras e ${manifest.sounds.length} sons do KovaaK's. Tudo fica salvo neste navegador, como o resto da aparência.`,
          )}
        </p>
        {author && (
          <div className="kvk-author">
            <p>
              {t("The pack's settings: theme", "As settings do pacote: tema")} <b>{author.theme}</b>, {t("kill", "abate")}{" "}
              <b>{author.killSound}</b>, spawn <b>{author.spawnSound}</b>
              {author.missVolume === 0 ? t(", no miss sound", ", sem som de erro") : ""}.
            </p>
            <label className="check">
              <input type="checkbox" checked={withSens} onChange={(e) => setWithSens(e.target.checked)} />
              {t(
                `Also the pack's sensitivity and FOV (${author.sens} ${author.sensScale}, ${author.dpi} DPI, FOV ${author.fov}). Only check this if they're yours: Lakaim measures your arm.`,
                `Também a sensibilidade e o FOV do pacote (${author.sens} ${author.sensScale}, ${author.dpi} DPI, FOV ${author.fov}). Só marque se forem os seus: o Lakaim mede o seu braço.`,
              )}
            </label>
            <button className="ghost" onClick={applyAuthor} disabled={!themes.length}>
              {t("Apply the pack's settings", "Aplicar as settings do pacote")}
            </button>
            {applied && <p className="ok small">{applied}</p>}
          </div>
        )}
      </section>

      <section className="panel">
        <h3>{t("Theme", "Tema")}</h3>
        <Preview a={a} />
        <input
          className="kvk-search"
          type="search"
          placeholder={t(`Search ${themes.length} themes`, `Buscar entre ${themes.length} temas`)}
          value={themeQ}
          onChange={(e) => setThemeQ(e.target.value)}
        />
        <div className="kvk-themes">
          {shownThemes.map((th) => {
            const wall = surfaceColor(th.wall).color;
            const floor = surfaceColor(th.floor).color;
            return (
              <button
                key={th.id}
                className={a.kvkTheme === th.id ? "kvk-theme on" : "kvk-theme"}
                onClick={() => applyTheme(th)}
                title={t(
                  `wall ${th.wall.material ?? "?"} · floor ${th.floor.material ?? "?"}`,
                  `parede ${th.wall.material ?? "?"} · chão ${th.floor.material ?? "?"}`,
                )}
              >
                <span className="kvk-swatch" style={{ background: `linear-gradient(${wall} 62%, ${floor} 62%)` }}>
                  <span className="kvk-dot" style={{ background: th.enemy.body ?? "#000" }} />
                </span>
                <span className="kvk-name">{th.name}</span>
              </button>
            );
          })}
        </div>
      </section>

      <section className="panel">
        <h3>{t("Crosshair", "Mira")}</h3>
        <div className="fields">
          <label>
            {t("Crosshair scale", "Escala da mira")} ({(a.crosshairScale ?? 1).toFixed(2)}×)
            <input
              type="range"
              min={0.25}
              max={3}
              step={0.05}
              value={a.crosshairScale ?? 1}
              onChange={(e) => p.onAppearance({ ...a, crosshairScale: Number(e.target.value) })}
            />
          </label>
        </div>
        <div className="kvk-crosshairs">
          {manifest.crosshairs.map((c) => {
            const on = a.crosshair === "imagem" && a.crosshairImage === c.file;
            const overlay = c.w > 400;
            return (
              <button
                key={c.file}
                className={on ? "kvk-xh on" : "kvk-xh"}
                onClick={() => p.onAppearance({ ...a, crosshair: "imagem", crosshairImage: c.file })}
                title={`${c.name} (${c.w}×${c.h}${overlay ? t(", full screen", ", tela inteira") : ""})`}
              >
                <img
                  src={`${KVK_BASE}/crosshairs/${encodeURIComponent(c.file)}`}
                  alt={c.name}
                  loading="lazy"
                  style={overlay ? undefined : { width: Math.min(56, c.w), height: Math.min(56, c.h), imageRendering: "pixelated" }}
                />
                <span>{c.name}</span>
              </button>
            );
          })}
        </div>
      </section>

      <section className="panel">
        <h3>{t("Sounds", "Sons")}</h3>
        <div className="presets">
          {slotList.map((sl) => (
            <button key={sl.id} className={slot === sl.id ? "chip on" : "chip"} onClick={() => setSlot(sl.id)} title={sl.hint}>
              {sl.label}: {current(sl.id)}
            </button>
          ))}
        </div>
        <p className="muted small">
          {t(
            `Pick a type above and click a sound: it plays and becomes your ${slotList.find((x) => x.id === slot)!.label.toLowerCase()} sound.`,
            `Escolha o tipo acima e clique num som: ele toca e fica como o som de ${slotList.find((x) => x.id === slot)!.label.toLowerCase()}.`,
          )}
        </p>
        <div className="presets">
          {slot !== "kill" && (
            <button className="chip" onClick={() => setSlotSound(slot, "nenhum")}>
              {t("No sound", "Sem som")}
            </button>
          )}
          {slot !== "spawn" && (
            <button className="chip" onClick={() => setSlotSound(slot, slot === "kill" ? "clique" : "sintetico")}>
              {t("Synthesized", "Sintetizado")}
            </button>
          )}
          <input
            className="kvk-search"
            type="search"
            placeholder={t(`Search ${manifest.sounds.length} sounds`, `Buscar entre ${manifest.sounds.length} sons`)}
            value={soundQ}
            onChange={(e) => setSoundQ(e.target.value)}
          />
        </div>
        <div className="kvk-sounds">
          {shownSounds.map((snd) => {
            const on = kvkFile(s[slot] as string | undefined) === snd.file;
            return (
              <button
                key={snd.file}
                className={on ? "chip on" : "chip"}
                onClick={() => {
                  void play(snd.file, s.volume);
                  setSlotSound(slot, `kvk:${snd.file}`);
                }}
              >
                {snd.name}
              </button>
            );
          })}
        </div>
      </section>
    </>
  );
}
