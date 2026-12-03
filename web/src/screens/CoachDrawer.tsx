// The side coach (ADR 0023): one conversation, open on every page, with the player's whole
// context (matches over time, KovaaK's runs, routines). It can act: change or rebuild the
// routine, start/finish/evaluate it, process recordings; and it asks the browser for what only
// the browser can do (send the recorder's new recordings, pick KovaaK's stats folder, open a
// tab, refresh the page). After the browser does it, the page tells the coach what happened
// ("[browser] ...") so it can read and comment on its own.

import { useEffect, useRef, useState } from "react";
import { fetchChat, refreshPage, sendCoach, type ChatLine, type CoachAction } from "../api";
import { t } from "../i18n";
import { sendNewRecordings } from "../recorder";
import type { ScenarioSpec } from "../trainer/catalog";
import { PlayChips } from "./Coach";
import KvkImport from "./KvkImport";
import Markdown from "./Markdown";

type Line = ChatLine & { auto?: boolean; kvk?: boolean };

const OPEN_KEY = "lakaim.coachOpen";

export default function CoachDrawer({
  page,
  onOpenTab,
  onPlay,
}: {
  page: string;
  onOpenTab(tab: string): void;
  onPlay?: (spec: ScenarioSpec) => void;
}) {
  const [open, setOpen] = useState(() => {
    try {
      return localStorage.getItem(OPEN_KEY) === "1";
    } catch {
      return false;
    }
  });
  const [lines, setLines] = useState<Line[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    try {
      localStorage.setItem(OPEN_KEY, open ? "1" : "0");
    } catch {
      /* no storage */
    }
  }, [open]);
  useEffect(() => {
    fetchChat().then((h) => setLines(h.slice(-20).map((l) => ({ ...l, auto: l.text.startsWith("[browser]") }))));
  }, []);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [lines, busy, open]);

  async function talk(text: string, auto = false) {
    setError(null);
    setLines((l) => [...l, { role: "player", text, auto }]);
    setBusy(t("thinking…", "pensando…"));
    try {
      const { reply, actions } = await sendCoach(text, page);
      setLines((l) => [...l, { role: "coach", text: reply }]);
      setBusy(null);
      await run(actions);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(null);
    }
  }

  async function run(actions: CoachAction[]) {
    for (const a of actions) {
      if (a.action === "open_tab" && a.tab) onOpenTab(a.tab);
      else if (a.action === "refresh") refreshPage();
      else if (a.action === "import_kovaaks_stats") setLines((l) => [...l, { role: "coach", text: "", kvk: true }]);
      else if (a.action === "upload_new_recordings") {
        setBusy(t("sending your new recordings…", "enviando suas gravações novas…"));
        const out = await sendNewRecordings((m) => setBusy(t(`sending: ${m}`, `enviando: ${m}`)));
        setBusy(null);
        refreshPage();
        const msg = out.offline
          ? "[browser] The recorder is not running on this PC (http://127.0.0.1:47800 did not answer): nothing was sent."
          : out.sent.length === 0 && out.failed.length === 0
            ? "[browser] No new recording on this PC: everything recorded is already in the account."
            : `[browser] Sent and processed ${out.sent.length} new recording(s): ${out.sent
                .map((s) => `${s.id} (${s.duels} duels)`)
                .join(", ")}${out.failed.length ? `. Failed: ${out.failed.join("; ")}` : ""}. Read them and tell the player what the hand did.`;
        await talk(msg, true);
      }
    }
  }

  function send(e: React.FormEvent) {
    e.preventDefault();
    const text = draft.trim();
    if (!text || busy) return;
    setDraft("");
    talk(text);
  }

  if (!open)
    return (
      <button className="coach-fab primary" onClick={() => setOpen(true)} aria-label={t("Open the coach", "Abrir o coach")}>
        {t("Coach", "Coach")}
      </button>
    );

  return (
    <aside className="coach-drawer" aria-label={t("Your coach", "Seu coach")}>
      <header>
        <strong>{t("Your coach", "Seu coach")}</strong>
        <span className="muted small">{t("knows your matches, KovaaK's and routines", "conhece suas partidas, KovaaK's e rotinas")}</span>
        <button className="link" onClick={() => setOpen(false)} aria-label={t("Close", "Fechar")}>
          ✕
        </button>
      </header>
      <div className="coach-lines">
        {lines.length === 0 && (
          <div className="muted small coach-hints">
            <p>{t("Ask anything, or tell it what you did:", "Pergunte qualquer coisa, ou conte o que você fez:")}</p>
            {[
              t("Read my new recordings", "Lê minhas gravações novas"),
              t("I started the routine today", "Comecei a rotina hoje"),
              t("I finished the 3 days and played 2 DMs: did it work?", "Terminei os 3 dias e joguei 2 DMs: funcionou?"),
              t("Swap the tracking maps for clicking ones", "Troca os mapas de tracking por clicking"),
              t("Am I improving? What changed since last week?", "Estou melhorando? O que mudou desde semana passada?"),
            ].map((s) => (
              <button key={s} className="chip" onClick={() => talk(s)} disabled={!!busy}>
                {s}
              </button>
            ))}
          </div>
        )}
        {lines.map((l, i) =>
          l.kvk ? (
            <div key={i} className="bubble coach">
              <KvkImport
                compact
                onDone={(n) => talk(`[browser] Imported ${n} new KovaaK's run(s) from the player's stats folder. Read them (get_kovaaks_runs) and comment.`, true)}
              />
            </div>
          ) : l.auto ? (
            <div key={i} className="bubble auto muted small">
              {l.text.replace(/^\[browser\]\s*/, "")}
            </div>
          ) : (
            <div key={i} className={`bubble ${l.role}`}>
              {l.role === "coach" ? (
                <>
                  <Markdown text={l.text} />
                  <PlayChips text={l.text} onPlay={onPlay} />
                </>
              ) : (
                l.text
              )}
            </div>
          ),
        )}
        {busy && <div className="bubble coach muted pulse small">{busy}</div>}
        <div ref={end} />
      </div>
      {error && <p className="error small">{error}</p>}
      <form className="chat-form" onSubmit={send}>
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder={t("Talk to your coach…", "Fale com o seu coach…")}
          maxLength={2000}
          disabled={!!busy}
        />
        <button className="primary" disabled={!!busy || !draft.trim()}>
          {t("Send", "Enviar")}
        </button>
      </form>
    </aside>
  );
}
