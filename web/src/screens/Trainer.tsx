import { useEffect, useRef } from "react";
import { runSession, type Prefs } from "../trainer/engine";
import type { ScenarioId, SessionPayload, Settings } from "../trainer/types";

interface Props {
  scenario: ScenarioId;
  settings: Settings;
  prefs: Prefs;
  onDone(p: SessionPayload): void;
  onAbort(reason: string): void;
}

export default function Trainer({ scenario, settings, prefs, onDone, onAbort }: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  const cbs = useRef({ onDone, onAbort });
  cbs.current = { onDone, onAbort };
  // as preferências valem do início ao fim da sessão
  const fixed = useRef(prefs);

  useEffect(() => {
    const handle = runSession(ref.current!, scenario, settings, fixed.current, {
      onDone: (p) => cbs.current.onDone(p),
      onAbort: (r) => cbs.current.onAbort(r),
    });
    return () => handle.stop();
  }, [scenario, settings]);

  return <canvas ref={ref} className="arena" />;
}
