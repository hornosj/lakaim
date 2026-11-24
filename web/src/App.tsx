import { useEffect, useState } from "react";
import { fetchSession, uploadSession, type Analysis } from "./api";
import Results from "./screens/Results";
import Setup from "./screens/Setup";
import Trainer from "./screens/Trainer";
import type { ScenarioId, SessionPayload, Settings } from "./trainer/types";
import { degPerCount } from "./trainer/types";

type Screen =
  | { kind: "setup"; error?: string }
  | { kind: "train"; scenario: ScenarioId }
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

export default function App() {
  const [settings, setSettings] = useState<Settings>(loadSettings);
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
          error={screen.error}
          onChange={save}
          onStart={(scenario) => setScreen({ kind: "train", scenario })}
        />
      )}
      {screen.kind === "train" && (
        <Trainer
          scenario={screen.scenario}
          settings={settings}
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
