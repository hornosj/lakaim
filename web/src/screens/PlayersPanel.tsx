import { useEffect, useState } from "react";
import { admin, type PlayerRow } from "../api";
import { t } from "../i18n";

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
    if (!window.confirm(t(`Revoke ${p.name}'s code? They lose access; their data is kept.`, `Revogar o código de ${p.name}? Ele perde o acesso; os dados dele ficam guardados.`))) return;
    try {
      await admin.revoke(p.id);
      refresh();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <section className="panel">
      <h3>{t("Players", "Jogadores")}</h3>
      <p className="muted small">
        {t(
          "Each code belongs to one person: they sign in with it and get their own coach (memory, chat, sessions, recordings and generated scenarios), without seeing your data. Guests have a daily limit on coach chats, since the Claude credits are yours.",
          "Cada código é de uma pessoa: ela entra com ele e tem o próprio coach (memória, chat, sessões, gravações e cenários gerados), sem ver os seus dados. Convidados têm um limite diário de conversas com o coach, porque os créditos do Claude são seus.",
        )}
      </p>
      <form className="chat-form" onSubmit={create}>
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder={t("Friend's name", "Nome do amigo")} maxLength={40} aria-label={t("Player name", "Nome do jogador")} />
        <button className="primary" disabled={!name.trim()}>
          {t("Create code", "Criar código")}
        </button>
      </form>
      {fresh && (
        <div className="gen" role="status">
          <strong>{t(`${fresh.name}'s code`, `Código de ${fresh.name}`)}</strong>
          <p className="small muted">
            {t(
              "Send it to them over a private channel. It's only shown now: Lakaim only keeps a fingerprint of the code.",
              "Mande para ele por um canal privado. Ele só aparece agora: o Lakaim guarda só uma impressão do código.",
            )}
          </p>
          <div className="chat-form">
            <input readOnly value={fresh.code} aria-label={t("Generated code", "Código gerado")} onFocus={(e) => e.currentTarget.select()} />
            <button className="ghost" onClick={copy} type="button">
              {copied ? t("Copied", "Copiado") : t("Copy", "Copiar")}
            </button>
          </div>
        </div>
      )}
      {error && <p className="error small">{error}</p>}
      <table style={{ marginTop: 14 }}>
        <thead>
          <tr>
            <th>{t("Player", "Jogador")}</th>
            <th>{t("Since", "Desde")}</th>
            <th>{t("Sessions", "Sessões")}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {rows.map((p) => (
            <tr key={p.id}>
              <td>
                {p.name} {p.owner && <small className="muted">{t("(you)", "(você)")}</small>}
                {p.demo && <small className="muted">{t(" (demo: anyone without a code; revoke to turn it off)", " (demo: qualquer pessoa sem código; revogue para desligar)")}</small>}
                {p.revoked && <small className="error">{t(" revoked", " revogado")}</small>}
              </td>
              <td className="muted">{p.created}</td>
              <td>{p.sessions}</td>
              <td>
                {!p.owner && !p.revoked && (
                  <button className="ghost" onClick={() => revoke(p)}>
                    {t("Revoke", "Revogar")}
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
