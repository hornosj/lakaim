import { useEffect, useState } from "react";
import { admin, type PlayerRow } from "../api";

// Owner only: creates a friend's personal code (shown ONCE), lists who plays
// and revokes. Each player has their own coach (memory, chat, sessions,
// recordings, scenarios), in a folder of their own on the Sprite.
export default function PlayersPanel() {
  const [rows, setRows] = useState<PlayerRow[]>([]);
  const [name, setName] = useState("");
  const [fresh, setFresh] = useState<{ name: string; code: string } | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    try {
      setRows(await admin.list());
    } catch (e) {
      setError((e as Error).message);
    }
  }

  useEffect(() => {
    refresh();
  }, []);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setCopied(false);
    try {
      const p = await admin.create(name.trim());
      setFresh({ name: p.name, code: p.code });
      setName("");
      refresh();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function copy() {
    if (!fresh) return;
    try {
      await navigator.clipboard.writeText(fresh.code);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  async function revoke(p: PlayerRow) {
    if (!window.confirm(`Revoke ${p.name}'s code? They lose access; their data is kept.`)) return;
    try {
      await admin.revoke(p.id);
      refresh();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <section className="panel">
      <h3>Players</h3>
      <p className="muted small">
        Each code belongs to one person: they sign in with it and get their own coach (memory, chat, sessions, recordings and generated
        scenarios), without seeing your data. Guests have a daily limit on coach chats, since the Claude credits are yours.
      </p>
      <form className="chat-form" onSubmit={create}>
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Friend's name" maxLength={40} aria-label="Player name" />
        <button className="primary" disabled={!name.trim()}>
          Create code
        </button>
      </form>
      {fresh && (
        <div className="gen" role="status">
          <strong>{fresh.name}'s code</strong>
          <p className="small muted">Send it to them over a private channel. It's only shown now: Lakaim only keeps a fingerprint of the code.</p>
          <div className="chat-form">
            <input readOnly value={fresh.code} aria-label="Generated code" onFocus={(e) => e.currentTarget.select()} />
            <button className="ghost" onClick={copy} type="button">
              {copied ? "Copied" : "Copy"}
            </button>
          </div>
        </div>
      )}
      {error && <p className="error small">{error}</p>}
      <table style={{ marginTop: 14 }}>
        <thead>
          <tr>
            <th>Player</th>
            <th>Since</th>
            <th>Sessions</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {rows.map((p) => (
            <tr key={p.id}>
              <td>
                {p.name} {p.owner && <small className="muted">(you)</small>}
                {p.demo && <small className="muted"> (demo: anyone without a code; revoke to turn it off)</small>}
                {p.revoked && <small className="error"> revoked</small>}
              </td>
              <td className="muted">{p.created}</td>
              <td>{p.sessions}</td>
              <td>
                {!p.owner && !p.revoked && (
                  <button className="ghost" onClick={() => revoke(p)}>
                    Revoke
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
