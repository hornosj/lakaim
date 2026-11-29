import { useEffect, useState } from "react";
import { admin, type PlayerRow } from "../api";

// Só o dono vê: cria o código pessoal de um amigo (mostrado UMA vez), lista
// quem joga e revoga. Cada jogador tem o próprio coach (memória, chat,
// sessões, gravações, cenários), numa pasta só dele no Sprite.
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
    if (!window.confirm(`Revogar o código de ${p.name}? Ele perde o acesso; os dados dele ficam guardados.`)) return;
    try {
      await admin.revoke(p.id);
      refresh();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <section className="panel">
      <h3>Jogadores</h3>
      <p className="muted small">
        Cada código é de uma pessoa: ela entra com ele e tem o próprio coach (memória, chat, sessões, gravações e cenários gerados),
        sem ver os seus dados. Convidados têm um limite diário de conversas com o coach, porque os créditos do Claude são seus.
      </p>
      <form className="chat-form" onSubmit={create}>
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Nome do amigo" maxLength={40} aria-label="Nome do jogador" />
        <button className="primary" disabled={!name.trim()}>
          Criar código
        </button>
      </form>
      {fresh && (
        <div className="gen" role="status">
          <strong>Código de {fresh.name}</strong>
          <p className="small muted">Mande para ele por um canal privado. Ele só aparece agora: o Lakaim guarda só uma impressão do código.</p>
          <div className="chat-form">
            <input readOnly value={fresh.code} aria-label="Código gerado" onFocus={(e) => e.currentTarget.select()} />
            <button className="ghost" onClick={copy} type="button">
              {copied ? "Copiado" : "Copiar"}
            </button>
          </div>
        </div>
      )}
      {error && <p className="error small">{error}</p>}
      <table style={{ marginTop: 14 }}>
        <thead>
          <tr>
            <th>Jogador</th>
            <th>Desde</th>
            <th>Sessões</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {rows.map((p) => (
            <tr key={p.id}>
              <td>
                {p.name} {p.owner && <small className="muted">(você)</small>}
                {p.demo && <small className="muted"> (demo: anyone without a code; revoke to turn it off)</small>}
                {p.revoked && <small className="error"> revogado</small>}
              </td>
              <td className="muted">{p.created}</td>
              <td>{p.sessions}</td>
              <td>
                {!p.owner && !p.revoked && (
                  <button className="ghost" onClick={() => revoke(p)}>
                    Revogar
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
