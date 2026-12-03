import { useEffect, useState } from "react";
import { checkAccess, createGuest, currentCode, fetchSession, forgetCode, getCode, setCode, uploadSession, type Analysis, type Me, type SessionKind } from "./api";
import Results from "./screens/Results";
import { placementSpec } from "./screens/Journey";
import { RewardsPanel, Reveal } from "./screens/Rewards";
import { skillShort } from "./screens/Radar";
import Setup, { type Tab } from "./screens/Setup";
import CoachDrawer from "./screens/CoachDrawer";
import { Doodles } from "./screens/Home";
import Trainer from "./screens/Trainer";
import type { ScenarioId, SessionPayload, Settings } from "./trainer/types";
import { degPerCount } from "./trainer/types";
import { DEFAULT_APPEARANCE, type Appearance } from "./trainer/appearance";
import { DEFAULT_SOUND, type SoundSettings } from "./trainer/sound";
import type { ScenarioSpec } from "./trainer/catalog";
import { type Controls, enterFullscreen, normalizeControls } from "./trainer/keys";
import { getLang, onLang, setLang, t, type Lang } from "./i18n";

type Screen =
  | { kind: "setup"; error?: string; resend?: () => void }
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
    /* no storage: use the defaults */
  }
  return { dpi: 800, game: "valorant", sens: 0.4, degPerCount: degPerCount("valorant", 0.4, 800), fovH: 103 };
}

// The language switch: re-mounting on a change re-renders every t("en", "pt").
export default function App() {
  const [lang, setL] = useState<Lang>(getLang);
  useEffect(() => onLang(setL), []);
  return <Gate key={lang} />;
}

// A guest's data lives under the code this browser keeps: shown on request, so the
// player can continue on another device (sign in with it there).
function GuestCode() {
  const [open, setOpen] = useState(false);
  const code = currentCode();
  if (!code) return null;
  return open ? (
    <small className="muted">
      {" · "}
      {t("your code", "seu código")}: <code className="guest-code">{code}</code>{" "}
      <button
        className="link"
        onClick={() => {
          navigator.clipboard?.writeText(code).catch(() => undefined);
        }}
      >
        {t("copy", "copiar")}
      </button>
    </small>
  ) : (
    <button className="link" onClick={() => setOpen(true)} title={t("to continue on another device", "para continuar em outro aparelho")}>
      {t("my code", "meu código")}
    </button>
  );
}

function LangSwitch() {
  const lang = getLang();
  return (
    <span className="lang" role="group" aria-label={t("Language", "Idioma")}>
      {(["en", "pt"] as Lang[]).map((l) => (
        <button key={l} className={lang === l ? "chip on" : "chip"} aria-pressed={lang === l} onClick={() => setLang(l)}>
          {l === "en" ? "EN" : "PT"}
        </button>
      ))}
    </span>
  );
}

// Site gate: each player signs in with their PERSONAL CODE, and the code says
// whose coach it is (memory, sessions, recordings). The owner manages the codes.
function Gate() {
  const [state, setState] = useState<"checking" | "need" | "ok">("checking");
  const [me, setMe] = useState<Me | null>(null);
  const [draft, setDraft] = useState("");
  const [wrong, setWrong] = useState(false);

  useEffect(() => {
    (async () => {
      let a = await checkAccess();
      // first visit without a code: this browser gets an account of its own (ADR 0017);
      // if the server refuses, the shared demo account is the fallback
      if (a.required && a.guests && !getCode() && (await createGuest())) a = await checkAccess();
      setMe(a.player);
      setState(!a.required || a.ok ? "ok" : "need");
    })().catch(() => setState("ok"));
  }, []);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const previous = getCode(); // a guest's code: put back if the typed one is refused
    setCode(draft.trim());
    const a = await checkAccess();
    setWrong(!a.ok);
    if (a.ok) {
      setMe(a.player);
      setState("ok");
    } else if (previous) {
      setCode(previous);
    } else {
      forgetCode();
    }
  }

  function logout() {
    // a guest's code is kept until another code signs in: it is the only way back to their data
    if (!me?.guest) forgetCode();
    setMe(null);
    setDraft("");
    setWrong(false);
    setState("need");
  }

  // no code: an account of its own for this browser, or else the shared demo account
  async function tryDemo() {
    // back to this browser's guest account if it has one; else a new one (or the demo)
    if (!getCode()) await createGuest();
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
        <span className="tag">{t("your aim coach", "seu coach de mira")}</span>
        <LangSwitch />
      </header>
      {state === "need" && (
        <main>
          <form className="panel gate" onSubmit={submit}>
            <h2>{t("Your code", "Seu código")}</h2>
            <p className="muted">
              {t(
                "Sign in with the personal code you were given. It's yours alone: it keeps your coach separate from everyone else's.",
                "Entre com o código pessoal que você recebeu. Ele é só seu: mantém o seu coach separado do de todo mundo.",
              )}
            </p>
            <div className="chat-form">
              <input value={draft} onChange={(e) => setDraft(e.target.value)} autoFocus aria-label={t("Access code", "Código de acesso")} />
              <button className="primary" disabled={!draft.trim()}>
                {t("Sign in", "Entrar")}
              </button>
            </div>
            {wrong && <p className="error small">{t("Wrong code.", "Código errado.")}</p>}
            <p className="muted small">
              {t("No code?", "Sem código?")}{" "}
              <button type="button" className="link" onClick={tryDemo}>
                {t("Try it without a code", "Experimente sem código")}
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
    /* no storage: defaults */
  }
  return fallback;
}

function savePref(key: string, v: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(v));
  } catch {
    /* ignore */
  }
}

function Main({ me, onLogout }: { me: Me | null; onLogout(): void }) {
  const [settings, setSettings] = useState<Settings>(loadSettings);
  const [appearance, setAppearance] = useState<Appearance>(() => loadPref("lakaim.appearance", DEFAULT_APPEARANCE));
  const [sound, setSound] = useState<SoundSettings>(() => loadPref("lakaim.sound", DEFAULT_SOUND));
  const [controls, setControls] = useState<Controls>(() => normalizeControls(loadPref<Partial<Controls>>("lakaim.controls", {})));
  // #revelacao reopens the Score reveal (to show it again, or for a demo)
  const [tab, setTab] = useState<Tab>("trilha");
  // the header's sections and the home's buttons: open the tab and bring it into view
  // (`top` = back to the page's top, the home)
  function go(id: Tab, top = false) {
    setTab(id);
    setScreen((sc) => (sc.kind === "setup" ? sc : { kind: "setup" }));
    requestAnimationFrame(() => {
      if (top) window.scrollTo({ top: 0, behavior: "smooth" });
      else document.getElementById("tabs")?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }
  const [screen, setScreen] = useState<Screen>(() => (location.hash === "#revelacao" ? { kind: "reveal" } : { kind: "setup" }));

  // ?s=<id> reopens an already analyzed session (share link, history)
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
      /* ignore */
    }
  }

  async function onDone(payload: SessionPayload, again?: Extract<Screen, { kind: "train" }> | null) {
    const cur = again !== undefined ? again : screen.kind === "train" ? screen : null;
    if (cur?.ctx) payload.context = { kind: cur.ctx };
    setScreen({ kind: "sending" });
    try {
      const analysis = await uploadSession(payload);
      if (cur?.ctx === "placement") {
        // placement: one scenario after another, with the reveal at the end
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
      // the session was played once: keep it and offer to send it again
      setScreen({ kind: "setup", error: (e as Error).message, resend: () => onDone(payload, cur) });
    }
  }

  // fullscreen on the SAME click that opens the scenario (requestFullscreen
  // consumes the gesture; the click in the arena is only for locking the mouse)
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
          <a className="brand" href="#" onClick={(e) => { e.preventDefault(); go("trilha", true); }}>
            <img src="/art/logo-star.png" alt="" width="30" height="30" />
            LAKAIM
          </a>
          <nav className="mainnav" aria-label={t("Sections", "Seções")}>
            {(
              [
                ["trilha", t("Train", "Treinar")],
                ["cenarios", t("Scenarios", "Cenários")],
                ["mapas", t("Maps", "Mapas")],
                ["gravador", t("Recorder", "Gravador")],
                ["rotina", t("Routine", "Rotina")],
                ["evolucao", t("Evolution", "Evolução")],
              ] as [Tab, string][]
            ).map(([id, label]) => (
              <button key={id} className={tab === id && screen.kind === "setup" ? "on" : ""} onClick={() => go(id)}>
                {label}
              </button>
            ))}
          </nav>
          {me && (
            <span className="me">
              {me.demo ? t("Demo account", "Conta demo") : me.guest ? t("Guest", "Convidado") : me.name}
              {me.owner && <small className="muted"> · {t("owner", "dono")}</small>}
              {me.guest && <GuestCode />}
              <button className="link" onClick={onLogout}>
                {me.demo || me.guest ? t("sign in with a code", "entrar com um código") : t("sign out", "sair")}
              </button>
            </span>
          )}
          <LangSwitch />
          {screen.kind === "setup" && (
            <button className="primary cta" onClick={() => go("trilha")}>
              {t("Start training", "Começar a treinar")}
            </button>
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
          onResend={screen.resend}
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
          tab={tab}
          onTab={setTab}
          onGo={(id) => go(id)}
        />
      )}
      {screen.kind === "setup" && <Doodles />}
      {screen.kind !== "train" && (
        <CoachDrawer
          page={screen.kind === "setup" ? `tab ${tab}` : screen.kind}
          onOpenTab={(id) => go(id as Tab)}
          onPlay={(spec) => {
            fullscreenNow();
            setScreen({ kind: "train", scenario: spec.id, spec });
          }}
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
      {screen.kind === "sending" && <main className="center">{t("Analyzing your session…", "Analisando a sessão…")}</main>}
      {screen.kind === "between" && (
        <main className="between">
          <p className="muted">
            {t(
              `Placement · ${screen.total - screen.queue.length} of ${screen.total}`,
              `Avaliação · ${screen.total - screen.queue.length} de ${screen.total}`,
            )}
          </p>
          {screen.analysis.rewards && <RewardsPanel r={screen.analysis.rewards} />}
          <h2>
            {t("Next up:", "Próximo:")} {skillShort(screen.queue[0])}
          </h2>
          <p className="muted">{placementSpec(screen.queue[0]).blurb}</p>
          <div className="row">
            <button className="primary big" autoFocus onClick={() => startPlacement(screen.queue, screen.total)}>
              {t("Continue", "Continuar")}
            </button>
            <button className="ghost" onClick={() => setScreen({ kind: "setup" })}>
              {t("Stop here (resume later)", "Parar aqui (continua depois)")}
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
