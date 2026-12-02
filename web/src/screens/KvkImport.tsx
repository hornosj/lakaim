// Reads the player's KovaaK's runs (ADR 0023): KovaaK's writes one "<scenario> - Challenge -
// <date> Stats.csv" per run in its stats folder. The browser cannot open a folder on its own:
// the player picks it once (Chrome/Edge read the whole folder), the files go to the server in
// batches and the ones already imported are skipped.

import { useRef, useState } from "react";
import { importKvkStats, refreshPage } from "../api";
import { t } from "../i18n";

export const KVK_STATS_DIR = String.raw`C:\Program Files (x86)\Steam\steamapps\common\FPSAimTrainer\FPSAimTrainer\stats`;

export default function KvkImport({ onDone, compact }: { onDone?: (added: number) => void; compact?: boolean }) {
  const folder = useRef<HTMLInputElement>(null);
  const files = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function send(list: FileList | null) {
    if (!list?.length) return;
    setError(null);
    setMsg(null);
    setBusy(t("reading…", "lendo…"));
    try {
      const out = await importKvkStats(Array.from(list), (d, n) => setBusy(t(`sending ${d} of ${n}…`, `enviando ${d} de ${n}…`)));
      setMsg(
        t(
          `${out.added} new KovaaK's runs imported (${out.skipped} were already here).`,
          `${out.added} partidas novas do KovaaK's importadas (${out.skipped} já estavam aqui).`,
        ),
      );
      refreshPage();
      onDone?.(out.added);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
      if (folder.current) folder.current.value = "";
      if (files.current) files.current.value = "";
    }
  }

  return (
    <div className={`kvk-import${compact ? " compact" : ""}`}>
      <div className="kvk-import-row">
        <button className="primary" disabled={!!busy} onClick={() => folder.current?.click()}>
          {t("Import my KovaaK's runs", "Importar minhas partidas do KovaaK's")}
        </button>
        <button className="link small" disabled={!!busy} onClick={() => files.current?.click()}>
          {t("or pick files", "ou escolher arquivos")}
        </button>
        {busy && <span className="muted small pulse">{busy}</span>}
      </div>
      {!compact && (
        <p className="muted small">
          {t("Pick KovaaK's stats folder: ", "Escolha a pasta stats do KovaaK's: ")}
          <code className="kvk-path">{KVK_STATS_DIR}</code>
          {t(
            ". Import again whenever you play more: only the new runs are added.",
            ". Importe de novo sempre que jogar mais: só as partidas novas entram.",
          )}
        </p>
      )}
      {msg && <p className="small">{msg}</p>}
      {error && <p className="error small">{error}</p>}
      <input
        ref={folder}
        type="file"
        hidden
        multiple
        {...({ webkitdirectory: "", directory: "" } as Record<string, string>)}
        onChange={(e) => send(e.target.files)}
      />
      <input ref={files} type="file" hidden multiple accept=".csv" onChange={(e) => send(e.target.files)} />
    </div>
  );
}
