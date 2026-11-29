import { useEffect, useState } from "react";
import { ACTIONS, type Action, type Controls, DEFAULT_CONTROLS, assign, bindLabel, keyBind, mouseBind } from "../trainer/keys";

// Each action has 2 binds. Clicking a slot waits for the next key or mouse
// button (right click and the side buttons count too). Esc cancels; Backspace
// or Delete clears the slot.

type Waiting = { action: Action; slot: 0 | 1 } | null;

export default function ControlsPanel({ value: c, onChange }: { value: Controls; onChange(c: Controls): void }) {
  const [waiting, setWaiting] = useState<Waiting>(null);

  useEffect(() => {
    if (!waiting) return;
    const done = (b: string | null) => {
      onChange(assign(c, waiting.action, waiting.slot, b));
      setWaiting(null);
    };
    const onKey = (e: KeyboardEvent) => {
      e.preventDefault();
      if (e.code === "Escape") return setWaiting(null);
      if (e.code === "Backspace" || e.code === "Delete") return done(null);
      const b = keyBind(e);
      if (b) done(b);
    };
    const onMouse = (e: MouseEvent) => {
      e.preventDefault();
      e.stopPropagation();
      done(mouseBind(e.button));
    };
    const block = (e: Event) => e.preventDefault();
    // the click that started the wait is already over (the slot reacts to "click"); we listen from here on
    document.addEventListener("keydown", onKey, true);
    document.addEventListener("mousedown", onMouse, true);
    document.addEventListener("contextmenu", block, true);
    document.addEventListener("auxclick", block, true);
    return () => {
      document.removeEventListener("keydown", onKey, true);
      document.removeEventListener("mousedown", onMouse, true);
      document.removeEventListener("contextmenu", block, true);
      document.removeEventListener("auxclick", block, true);
    };
  }, [waiting, c, onChange]);

  return (
    <section className="panel controls">
      <h3>Keys</h3>
      <p className="muted small">
        Two per action. E.g. shoot on left click <em>and</em> Ctrl, so you can hold tracking with whichever finger tires less.
        Click a field and press the key or mouse button; Backspace clears, Esc cancels.
      </p>
      <div className="binds">
        <span />
        <span className="muted small">Primary</span>
        <span className="muted small">Secondary</span>
        {ACTIONS.map((a) => (
          <Row key={a.id} label={a.label} hint={a.hint}>
            {([0, 1] as const).map((slot) => {
              const on = waiting?.action === a.id && waiting.slot === slot;
              return (
                <button
                  key={slot}
                  className={on ? "bind on" : "bind"}
                  onClick={() => setWaiting(on ? null : { action: a.id, slot })}
                  aria-label={`${a.label}, ${slot === 0 ? "primary" : "secondary"} key`}
                >
                  {on ? "Press a key…" : bindLabel(c[a.id][slot])}
                </button>
              );
            })}
          </Row>
        ))}
      </div>
      <p className="muted small">Esc belongs to the browser: it always releases the mouse and stops the session.</p>
      <label className="check">
        <input type="checkbox" checked={c.fullscreen} onChange={(e) => onChange({ ...c, fullscreen: e.target.checked })} />
        Go fullscreen automatically when a scenario opens
      </label>
      <div className="row">
        <button className="ghost" onClick={() => onChange(DEFAULT_CONTROLS)}>
          Reset to defaults
        </button>
      </div>
    </section>
  );
}

function Row({ label, hint, children }: { label: string; hint: string; children: React.ReactNode }) {
  return (
    <>
      <span>
        {label}
        <br />
        <small className="muted">{hint}</small>
      </span>
      {children}
    </>
  );
}
