import { useEffect, useState } from "react";
import { checkAccess, fetchSession, setCode, uploadSession, type Analysis } from "./api";
import Results from "./screens/Results";
import Setup from "./screens/Setup";
import Trainer from "./screens/Trainer";
import type { ScenarioId, SessionPayload, Settings } from "./trainer/types";
import { degPerCount } from "./trainer/types";
import { DEFAULT_APPEARANCE, type Appearance } from "./trainer/appearance";
import { DEFAULT_SOUND, type SoundSettings } from "./trainer/sound";
import type { ScenarioSpec } from "./trainer/catalog";

type Screen =
  | { kind: "setup"; error?: string }
  | { kind: "train"; scenario: ScenarioId; spec?: ScenarioSpec }
  | { kind: "sending" }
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

// Portão do site público: sem contas ainda, o código de acesso protege os
// créditos do Claude e a memória do coach.
export default function App() {
  const [state, setState] = useState<"checking" | "need" | "ok">("checking");
  const [draft, setDraft] = useState("");
  const [wrong, setWrong] = useState(false);

  useEffect(() => {
    checkAccess()
      .then((a) => setState(!a.required || a.ok ? "ok" : "need"))
      .catch(() => setState("ok"));
  }, []);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setCode(draft.trim());
    const a = await checkAccess();
    setWrong(!a.ok);
    if (a.ok) setState("ok");
  }

  if (state === "ok") return <Main />;
  return (
    <div className="app">
      <header className="top">
        <span className="brand">Lakaim</span>
        <span className="tag">seu coach de mira</span>
      </header>
      {state === "need" && (
        <main>
          <form className="panel gate" onSubmit={submit}>
            <h2>Código de acesso</h2>
            <p className="muted">O Lakaim está em demonstração fechada. Digite o código que você recebeu.</p>
            <div className="chat-form">
              <input value={draft} onChange={(e) => setDraft(e.target.value)} autoFocus aria-label="Código de acesso" />
              <button className="primary" disabled={!draft.trim()}>
                Entrar
              </button>
            </div>
            {wrong && <p className="error small">Código errado.</p>}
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

function Main() {
  const [settings, setSettings] = useState<Settings>(loadSettings);
  const [appearance, setAppearance] = useState<Appearance>(() => loadPref("lakaim.appearance", DEFAULT_APPEARANCE));
  const [sound, setSound] = useState<SoundSettings>(() => loadPref("lakaim.sound", DEFAULT_SOUND));
  const [screen, setScreen] = useState<Screen>({ kind: "setup" });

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
    setScreen({ kind: "sending" });
    try {
      const analysis = await uploadSession(payload);
      history.replaceState(null, "", `?s=${encodeURIComponent(analysis.session_id)}`);
      setScreen({ kind: "results", analysis });
    } catch (e) {
      setScreen({ kind: "setup", error: (e as Error).message });
    }
  }

  return (
    <div className="app">
      {screen.kind !== "train" && (
        <header className="top">
          <span className="brand">Lakaim</span>
          <span className="tag">seu coach de mira</span>
        </header>
      )}
      {screen.kind === "setup" && (
        <Setup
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
          onStart={(scenario, spec) => setScreen({ kind: "train", scenario, spec })}
        />
      )}
      {screen.kind === "train" && (
        <Trainer
          scenario={screen.scenario}
          settings={settings}
          prefs={{ appearance, sound, spec: screen.spec }}
          onDone={onDone}
          onAbort={(reason) => setScreen({ kind: "setup", error: reason })}
        />
      )}
      {screen.kind === "sending" && <main className="center">Analisando a sessão…</main>}
      {screen.kind === "results" && (
        <Results
          analysis={screen.analysis}
          onAgain={() => {
            history.replaceState(null, "", location.pathname);
            setScreen({ kind: "setup" });
          }}
        />
      )}
    </div>
  );
}
