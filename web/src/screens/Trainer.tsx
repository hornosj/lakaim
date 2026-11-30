import { useEffect, useRef, useState } from "react";
import { fetchSce } from "../api";
import { runSession, type Prefs } from "../trainer/engine";
import type { ScenarioId, SessionPayload, Settings } from "../trainer/types";
import { t } from "../i18n";

interface Props {
  scenario: ScenarioId;
  settings: Settings;
  prefs: Prefs;
  onDone(p: SessionPayload): void;
  onAbort(reason: string): void;
  onRestart(): void;
}

export default function Trainer({ scenario, settings, prefs, onDone, onAbort, onRestart }: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  const cbs = useRef({ onDone, onAbort, onRestart });
  cbs.current = { onDone, onAbort, onRestart };
  // preferences hold from start to end of the session
  const fixed = useRef(prefs);
  // a KovaaK's map with a known .sce: load it before starting (the engine runs the real map)
  const sce = prefs.spec?.origin?.sce;
  const [ready, setReady] = useState(!sce);

  useEffect(() => {
    if (!sce) return;
    let alive = true;
    fetchSce(sce)
      .catch(() => null) // without the file the engine falls back to the approximation in the spec
      .then(() => alive && setReady(true));
    return () => {
      alive = false;
    };
  }, [sce]);

  useEffect(() => {
    if (!ready) return;
    const handle = runSession(ref.current!, scenario, settings, fixed.current, {
      onDone: (p) => cbs.current.onDone(p),
      onAbort: (r) => cbs.current.onAbort(r),
      onRestart: () => cbs.current.onRestart(),
    });
    return () => handle.stop();
  }, [scenario, settings, ready]);

  return (
    <>
      <canvas ref={ref} className="arena" />
      {!ready && <p className="arena-loading muted">{t("Loading the map…", "Carregando o mapa…")}</p>}
    </>
  );
}
