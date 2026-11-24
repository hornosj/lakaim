import { useEffect, useRef, useState } from "react";
import { fetchChat, fetchCoach, retryCoach, sendChat, type ChatLine, type CoachReading } from "../api";
import Markdown from "./Markdown";

const POLL_MS = 2000;
const POLL_LIMIT_MS = 4 * 60 * 1000;

export function CoachReadingPanel({ sessionId }: { sessionId: string }) {
  const [reading, setReading] = useState<CoachReading>({ status: "pending" });
  const [failed, setFailed] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    const started = Date.now();
    let timer = 0;
    async function tick() {
      try {
        const r = await fetchCoach(sessionId);
        if (!alive) return;
        setReading(r);
        if (r.status === "pending" && Date.now() - started < POLL_LIMIT_MS) timer = window.setTimeout(tick, POLL_MS);
      } catch (e) {
        if (alive) setFailed((e as Error).message);
      }
    }
    tick();
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [sessionId]);

  async function retry() {
    setFailed(null);
    setReading(await retryCoach(sessionId));
  }

  return (
    <section className="panel coach">
      <h3>Leitura do coach</h3>
      {failed && <p className="error">{failed}</p>}
      {reading.status === "pending" && <p className="muted pulse">O coach está lendo a sua sessão e o seu histórico…</p>}
      {reading.status === "done" && reading.text && <Markdown text={reading.text} />}
      {reading.status === "off" && <p className="muted">O coach está desligado neste servidor. As medidas acima continuam valendo.</p>}
      {reading.status === "limit" && (
        <p className="muted">O coach já leu o máximo de sessões de hoje para convidados. As medidas acima continuam valendo; amanhã ele volta.</p>
      )}
      {reading.status === "none" && <p className="muted">Esta sessão ainda não tem leitura.</p>}
      {(reading.status === "error" || reading.status === "none") && (
        <>
          {reading.error && <p className="error small">{reading.error}</p>}
          <button className="ghost" onClick={retry}>
            Pedir a leitura
          </button>
        </>
      )}
    </section>
  );
}

export function CoachChat({ sessionId }: { sessionId?: string }) {
  const [lines, setLines] = useState<ChatLine[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    fetchChat().then((h) => setLines(h.slice(-10)));
  }, []);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [lines, busy]);

  async function send(e: React.FormEvent) {
    e.preventDefault();
    const text = draft.trim();
    if (!text || busy) return;
    setDraft("");
    setError(null);
    setLines((l) => [...l, { role: "player", text }]);
    setBusy(true);
    try {
      const reply = await sendChat(text, sessionId);
      setLines((l) => [...l, { role: "coach", text: reply }]);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel chat">
      <h3>Converse com o coach</h3>
      <div className="chat-lines">
        {lines.length === 0 && <p className="muted small">Pergunte sobre esta sessão, o seu histórico ou o que treinar.</p>}
        {lines.map((l, i) => (
          <div key={i} className={`bubble ${l.role}`}>
            {l.role === "coach" ? <Markdown text={l.text} /> : l.text}
          </div>
        ))}
        {busy && <div className="bubble coach muted pulse">pensando…</div>}
        <div ref={end} />
      </div>
      {error && <p className="error small">{error}</p>}
      <form className="chat-form" onSubmit={send}>
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Ex.: por que eu erro mais nos alvos perto?"
          maxLength={2000}
          disabled={busy}
        />
        <button className="primary" disabled={busy || !draft.trim()}>
          Enviar
        </button>
      </form>
    </section>
  );
}
