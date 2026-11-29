import { useEffect, useRef, useState } from "react";
import { fetchChat, fetchCoach, fetchKvkLibrary, fetchKvkVariants, retryCoach, sendChat, type ChatLine, type CoachReading } from "../api";
import type { ScenarioSpec } from "../trainer/catalog";
import { kvkSpec, type KvkMap, type KvkVariant } from "../trainer/kvkMaps";
import Markdown from "./Markdown";

type Play = (spec: ScenarioSpec) => void;

function escapeRe(s: string) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** The KovaaK's maps (and the coach's variants) mentioned by exact name in the text. */
export function mentionedMaps(text: string, maps: KvkMap[], variants: KvkVariant[]): { label: string; spec: ScenarioSpec }[] {
  const out: { label: string; spec: ScenarioSpec }[] = [];
  const seen = new Set<string>();
  const byId = new Map(maps.map((m) => [m.id, m]));
  let rest = text;
  const take = (name: string) => {
    if (name.trim().length < 4) return false;
    const re = new RegExp(`(^|[^\\p{L}\\p{N}])${escapeRe(name)}(?=$|[^\\p{L}\\p{N}])`, "iu");
    if (!re.test(rest)) return false;
    rest = rest.replace(re, "$1"); // the long name keeps the short one from matching inside it
    return true;
  };
  for (const v of [...variants].sort((a, b) => b.name.length - a.name.length)) {
    const m = byId.get(v.map_id);
    if (m && take(v.name) && !seen.has(v.id)) {
      seen.add(v.id);
      out.push({ label: v.name, spec: kvkSpec(m, v) });
    }
  }
  for (const m of [...maps].sort((a, b) => b.name.length - a.name.length)) {
    if (take(m.name) && !seen.has(m.id)) {
      seen.add(m.id);
      out.push({ label: m.name, spec: kvkSpec(m) });
    }
  }
  return out.slice(0, 4);
}

/** "Play" buttons for the maps the coach mentioned. */
function PlayChips({ text, onPlay }: { text: string; onPlay?: Play }) {
  const [found, setFound] = useState<{ label: string; spec: ScenarioSpec }[]>([]);
  useEffect(() => {
    if (!onPlay) return;
    let alive = true;
    Promise.all([fetchKvkLibrary(), fetchKvkVariants()])
      .then(([lib, vs]) => alive && setFound(mentionedMaps(text, lib.maps, vs)))
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [text, onPlay]);
  if (!onPlay || !found.length) return null;
  return (
    <div className="play-chips">
      {found.map((f) => (
        <button key={f.spec.id} className="chip" onClick={() => onPlay(f.spec)} title="An approximation of the map in the Lakaim engine">
          ▶ Play {f.label}
        </button>
      ))}
    </div>
  );
}

const POLL_MS = 2000;
const POLL_LIMIT_MS = 4 * 60 * 1000;

export function CoachReadingPanel({ sessionId, onPlay }: { sessionId: string; onPlay?: Play }) {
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
      <h3>Coach's read</h3>
      {failed && <p className="error">{failed}</p>}
      {reading.status === "pending" && <p className="muted pulse">The coach is reading your session and your history…</p>}
      {reading.status === "done" && reading.text && (
        <>
          <Markdown text={reading.text} />
          <PlayChips text={reading.text} onPlay={onPlay} />
        </>
      )}
      {reading.status === "off" && <p className="muted">The coach is turned off on this server. The measurements above still stand.</p>}
      {reading.status === "limit" && (
        <p className="muted">The coach has read the most guest sessions it can for today. The measurements above still stand; it'll be back tomorrow.</p>
      )}
      {reading.status === "none" && <p className="muted">This session doesn't have a read yet.</p>}
      {(reading.status === "error" || reading.status === "none") && (
        <>
          {reading.error && <p className="error small">{reading.error}</p>}
          <button className="ghost" onClick={retry}>
            Ask for a read
          </button>
        </>
      )}
    </section>
  );
}

export function CoachChat({ sessionId, onPlay }: { sessionId?: string; onPlay?: Play }) {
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
      <h3>Chat with the coach</h3>
      <div className="chat-lines">
        {lines.length === 0 && <p className="muted small">Ask about this session, your history or what to train.</p>}
        {lines.map((l, i) => (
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
        ))}
        {busy && <div className="bubble coach muted pulse">thinking…</div>}
        <div ref={end} />
      </div>
      {error && <p className="error small">{error}</p>}
      <form className="chat-form" onSubmit={send}>
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="e.g. why do I miss more on close targets?"
          maxLength={2000}
          disabled={busy}
        />
        <button className="primary" disabled={busy || !draft.trim()}>
          Send
        </button>
      </form>
    </section>
  );
}
