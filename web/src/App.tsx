import { useEffect, useState } from "react";
import { checkAccess, fetchSession, forgetCode, setCode, uploadSession, type Analysis, type Me, type SessionKind } from "./api";
import Results from "./screens/Results";
import { placementSpec } from "./screens/Journey";
import { RewardsPanel, Reveal } from "./screens/Rewards";
import { skillShort } from "./screens/Radar";
import Setup from "./screens/Setup";
import Trainer from "./screens/Trainer";
import type { ScenarioId, SessionPayload, Settings } from "./trainer/types";
import { degPerCount } from "./trainer/types";
import { DEFAULT_APPEARANCE, type Appearance } from "./trainer/appearance";
import { DEFAULT_SOUND, type SoundSettings } from "./trainer/sound";
import type { ScenarioSpec } from "./trainer/catalog";
import { type Controls, enterFullscreen, normalizeControls } from "./trainer/keys";

type Screen =
  | { kind: "setup"; error?: string }
  | { kind: "train"; scenario: ScenarioId; spec?: ScenarioSpec; ctx?: SessionKind; queue?: string[]; total?: number; run?: number }
  | { kind: "sending" }
  | { kind: "between"; analysis: Analysis; queue: string[]; total: number }
  | { kind: "reveal" }
  | { kind: "results"; analysis: Analysis };

const STORE = "lakaim.settings";

function loadSettings(): Settings {
  try {
    const raw = localStorage.getItem(STORE);
    if (raw) return JSON.parse(raw) as Settings;
  } catch {
    /* sem storage: segue com o padrão */
  }
  return { dpi: 800, game: "valorant", sens: 0.4, degPerCount: degPerCount("valorant", 0.4, 800), fovH: 103 };
}

// Portão do site: cada jogador entra com o CÓDIGO PESSOAL dele, e o código diz
// de quem é o coach (memória, sessões, gravações). O dono gerencia os códigos.
export default function App() {
  const [state, setState] = useState<"checking" | "need" | "ok">("checking");
  const [me, setMe] = useState<Me | null>(null);
  const [draft, setDraft] = useState("");
  const [wrong, setWrong] = useState(false);

  useEffect(() => {
    checkAccess()
      .then((a) => {
        setMe(a.player);
        setState(!a.required || a.ok ? "ok" : "need");
      })
      .catch(() => setState("ok"));
  }, []);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setCode(draft.trim());
    const a = await checkAccess();
    setWrong(!a.ok);
    if (a.ok) {
      setMe(a.player);
      setState("ok");
    }
  }

  function logout() {
    forgetCode();
    setMe(null);
    setDraft("");
    setWrong(false);
    setState("need");
  }

  // no code = the shared demo account (when the server has it on)
  async function tryDemo() {
    forgetCode();
    const a = await checkAccess();
    setWrong(!a.ok);
    if (a.ok) {
      setMe(a.player);
      setState("ok");
    }
  }

  if (state === "ok") return <Main me={me} onLogout={logout} />;
  return (
    <div className="app">
      <header className="top">
        <span className="brand">Lakaim</span>
        <span className="tag">seu coach de mira</span>
      </header>
      {state === "need" && (
        <main>
          <form className="panel gate" onSubmit={submit}>
            <h2>Seu código</h2>
            <p className="muted">Entre com o código pessoal que você recebeu. Ele é só seu: é o que separa o seu coach do dos outros.</p>
            <div className="chat-form">
              <input value={draft} onChange={(e) => setDraft(e.target.value)} autoFocus aria-label="Código de acesso" />
              <button className="primary" disabled={!draft.trim()}>
                Entrar
              </button>
            </div>
            {wrong && <p className="error small">Código errado.</p>}
            <p className="muted small">
              No code?{" "}
              <button type="button" className="link" onClick={tryDemo}>
                Try the demo account
              </button>
            </p>
          </form>
        </main>
      )}
    </div>
  );
}

function loadPref<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    if (raw) return { ...fallback, ...(JSON.parse(raw) as T) };
  } catch {
    /* sem storage: padrão */
  }
  return fallback;
}

function savePref(key: string, v: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(v));
  } catch {
    /* ignora */
  }
}

function Main({ me, onLogout }: { me: Me | null; onLogout(): void }) {
  const [settings, setSettings] = useState<Settings>(loadSettings);
  const [appearance, setAppearance] = useState<Appearance>(() => loadPref("lakaim.appearance", DEFAULT_APPEARANCE));
  const [sound, setSound] = useState<SoundSettings>(() => loadPref("lakaim.sound", DEFAULT_SOUND));
  const [controls, setControls] = useState<Controls>(() => normalizeControls(loadPref<Partial<Controls>>("lakaim.controls", {})));
  // #revelacao reabre a revelação do Score (para mostrar de novo, ou na demo)
  const [screen, setScreen] = useState<Screen>(() => (location.hash === "#revelacao" ? { kind: "reveal" } : { kind: "setup" }));

  // ?s=<id> reabre uma sessão já analisada (link de compartilhar, histórico)
  useEffect(() => {
    const sid = new URLSearchParams(location.search).get("s");
    if (!sid) return;
    fetchSession(sid)
      .then((analysis) => setScreen({ kind: "results", analysis }))
      .catch((e) => setScreen({ kind: "setup", error: (e as Error).message }));
  }, []);

  function save(s: Settings) {
    setSettings(s);
    try {
      localStorage.setItem(STORE, JSON.stringify(s));
    } catch {
      /* ignora */
    }
  }

  async function onDone(payload: SessionPayload) {
    const cur = screen.kind === "train" ? screen : null;
    if (cur?.ctx) payload.context = { kind: cur.ctx };
    setScreen({ kind: "sending" });
    try {
      const analysis = await uploadSession(payload);
      if (cur?.ctx === "placement") {
        // avaliação: um cenário depois do outro, e a revelação no fim
        if (cur.queue && cur.queue.length) {
          setScreen({ kind: "between", analysis, queue: cur.queue, total: cur.total ?? 9 });
        } else {
          setScreen({ kind: "reveal" });
        }
        return;
      }
      history.replaceState(null, "", `?s=${encodeURIComponent(analysis.session_id)}`);
      setScreen({ kind: "results", analysis });
    } catch (e) {
      setScreen({ kind: "setup", error: (e as Error).message });
    }
  }

  // tela cheia no PRÓPRIO clique que abre o cenário (o requestFullscreen
  // consome o gesto; o clique na arena fica só para travar o mouse)
  function fullscreenNow() {
    if (controls.fullscreen) enterFullscreen();
  }

  function startPlacement(families: string[], total = 9) {
    fullscreenNow();
    if (!families.length) return setScreen({ kind: "reveal" });
    const [first, ...rest] = families;
    const spec = placementSpec(first);
    setScreen({ kind: "train", scenario: spec.id, spec, ctx: "placement", queue: rest, total });
  }

  return (
    <div className="app">
      {screen.kind !== "train" && (
        <header className="top">
          <span className="brand">Lakaim</span>
          <span className="tag">seu coach de mira</span>
          {me && (
            <span className="me">
              {me.demo ? "Demo account" : me.name}
              {me.owner && <small className="muted"> · dono</small>}
              <button className="link" onClick={onLogout}>
                {me.demo ? "sign in with a code" : "sair"}
              </button>
            </span>
          )}
        </header>
      )}
      {screen.kind === "setup" && (
        <Setup
          isOwner={!!me?.owner}
          settings={settings}
          appearance={appearance}
          sound={sound}
          error={screen.error}
          onChange={save}
          onAppearance={(a) => {
            setAppearance(a);
            savePref("lakaim.appearance", a);
          }}
          onSound={(s) => {
            setSound(s);
            savePref("lakaim.sound", s);
          }}
          controls={controls}
          onControls={(c) => {
            setControls(c);
            savePref("lakaim.controls", c);
          }}
          onStart={(scenario, spec, ctx) => {
            fullscreenNow();
            setScreen({ kind: "train", scenario, spec, ctx });
          }}
          onPlacement={(families) => startPlacement(families)}
        />
      )}
      {screen.kind === "train" && (
        <Trainer
          key={screen.run ?? 0}
          scenario={screen.scenario}
          settings={settings}
          prefs={{ appearance, sound, spec: screen.spec, controls }}
          onDone={onDone}
          onAbort={(reason) => setScreen({ kind: "setup", error: reason })}
          onRestart={() => setScreen({ ...screen, run: (screen.run ?? 0) + 1 })}
        />
      )}
      {screen.kind === "sending" && <main className="center">Analisando a sessão…</main>}
      {screen.kind === "between" && (
        <main className="between">
          <p className="muted">
            Avaliação · {screen.total - screen.queue.length} de {screen.total}
          </p>
          {screen.analysis.rewards && <RewardsPanel r={screen.analysis.rewards} />}
          <h2>Próximo: {skillShort(screen.queue[0])}</h2>
          <p className="muted">{placementSpec(screen.queue[0]).blurb}</p>
          <div className="row">
            <button className="primary big" autoFocus onClick={() => startPlacement(screen.queue, screen.total)}>
              Continuar
            </button>
            <button className="ghost" onClick={() => setScreen({ kind: "setup" })}>
              Parar aqui (continua depois)
            </button>
          </div>
        </main>
      )}
      {screen.kind === "reveal" && (
        <Reveal
          onTrail={() => {
            history.replaceState(null, "", location.pathname);
            setScreen({ kind: "setup" });
          }}
        />
      )}
      {screen.kind === "results" && (
        <Results
          analysis={screen.analysis}
          onAgain={() => {
            history.replaceState(null, "", location.pathname);
            setScreen({ kind: "setup" });
          }}
          onPlay={(spec) => {
            fullscreenNow();
            history.replaceState(null, "", location.pathname);
            setScreen({ kind: "train", scenario: spec.id, spec });
          }}
        />
      )}
    </div>
  );
}
