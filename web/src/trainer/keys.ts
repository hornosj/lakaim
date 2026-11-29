// Controls: each action accepts TWO keys or buttons (e.g. fire on left click
// and on Ctrl, to hold tracking without tiring your finger).
// A bind is "Mouse<n>" (n = MouseEvent.button) or the KeyboardEvent.code.

export type Bind = string;
export type Action = "fire" | "restart";

export interface Controls {
  fire: [Bind | null, Bind | null];
  restart: [Bind | null, Bind | null];
  fullscreen: boolean; // automatic fullscreen when a scenario opens
}

export const DEFAULT_CONTROLS: Controls = {
  fire: ["Mouse0", null],
  restart: ["KeyR", null],
  fullscreen: true,
};

export const ACTIONS: { id: Action; label: string; hint: string }[] = [
  { id: "fire", label: "Fire / hold", hint: "click in clicking scenarios; hold in tracking and switching" },
  { id: "restart", label: "Restart scenario", hint: "start over from scratch (the session in progress is discarded)" },
];

const MOUSE: Record<string, string> = {
  Mouse0: "Left click",
  Mouse1: "Middle button",
  Mouse2: "Right click",
  Mouse3: "Side (back)",
  Mouse4: "Side (forward)",
};

const KEYS: Record<string, string> = {
  ControlLeft: "Left Ctrl",
  ControlRight: "Right Ctrl",
  ShiftLeft: "Left Shift",
  ShiftRight: "Right Shift",
  AltLeft: "Left Alt",
  AltRight: "Right Alt",
  Space: "Space",
  Tab: "Tab",
  CapsLock: "Caps Lock",
  Enter: "Enter",
  Backquote: "`",
  Control: "Ctrl",
  Shift: "Shift",
  Alt: "Alt",
  " ": "Space",
};

export function bindLabel(b: Bind | null): string {
  if (!b) return "—";
  if (MOUSE[b]) return MOUSE[b];
  if (KEYS[b]) return KEYS[b];
  if (/^Key[A-Z]$/.test(b)) return b.slice(3);
  if (/^Digit\d$/.test(b)) return b.slice(5);
  if (/^Numpad/.test(b)) return "Num " + b.slice(6);
  return b;
}

export const mouseBind = (button: number): Bind => `Mouse${button}`;

/** Key -> bind: the `code` (physical position); without it (some virtual keyboards), the `key`. */
export function keyBind(e: KeyboardEvent): Bind | null {
  return e.code || e.key || null;
}

export function actionOf(c: Controls, b: Bind): Action | null {
  if (c.fire.includes(b)) return "fire";
  if (c.restart.includes(b)) return "restart";
  return null;
}

/** Puts `b` in slot `slot` of `action`, removing it from anywhere else (no duplicate binds). */
export function assign(c: Controls, action: Action, slot: 0 | 1, b: Bind | null): Controls {
  const strip = (pair: [Bind | null, Bind | null]): [Bind | null, Bind | null] =>
    [pair[0] === b ? null : pair[0], pair[1] === b ? null : pair[1]];
  const next: Controls = { ...c, fire: strip(c.fire), restart: strip(c.restart) };
  const pair: [Bind | null, Bind | null] = [...next[action]];
  pair[slot] = b;
  next[action] = pair;
  // fire is never left without a bind
  if (!next.fire[0] && !next.fire[1]) next.fire = ["Mouse0", null];
  return next;
}

export function normalizeControls(raw: Partial<Controls> | null | undefined): Controls {
  const pair = (v: unknown, d: [Bind | null, Bind | null]): [Bind | null, Bind | null] =>
    Array.isArray(v) && v.length === 2 ? [v[0] || null, v[1] || null] : d;
  const c: Controls = {
    fire: pair(raw?.fire, DEFAULT_CONTROLS.fire),
    restart: pair(raw?.restart, DEFAULT_CONTROLS.restart),
    fullscreen: typeof raw?.fullscreen === "boolean" ? raw.fullscreen : DEFAULT_CONTROLS.fullscreen,
  };
  if (!c.fire[0] && !c.fire[1]) c.fire = ["Mouse0", null];
  return c;
}

/** Enters fullscreen (needs a recent user gesture; fails silently). */
export function enterFullscreen() {
  if (document.fullscreenElement || !document.documentElement.requestFullscreen) return;
  document.documentElement.requestFullscreen({ navigationUI: "hide" }).catch(() => {
    /* no gesture or the browser refused: stay windowed */
  });
}
