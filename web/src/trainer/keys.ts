// Controles: cada ação aceita DUAS teclas ou botões (ex.: atirar no clique
// esquerdo e no Ctrl, para segurar o tracking sem cansar o dedo).
// Um bind é "Mouse<n>" (n = MouseEvent.button) ou o KeyboardEvent.code.

export type Bind = string;
export type Action = "fire" | "restart";

export interface Controls {
  fire: [Bind | null, Bind | null];
  restart: [Bind | null, Bind | null];
  fullscreen: boolean; // tela cheia automática ao abrir um cenário
}

export const DEFAULT_CONTROLS: Controls = {
  fire: ["Mouse0", null],
  restart: ["KeyR", null],
  fullscreen: true,
};

export const ACTIONS: { id: Action; label: string; hint: string }[] = [
  { id: "fire", label: "Atirar / segurar", hint: "clique nos cenários de clicking; segurar no tracking e no switching" },
  { id: "restart", label: "Recomeçar o cenário", hint: "joga de novo do zero (a sessão em andamento é descartada)" },
];

const MOUSE: Record<string, string> = {
  Mouse0: "Clique esquerdo",
  Mouse1: "Botão do meio",
  Mouse2: "Clique direito",
  Mouse3: "Lateral (voltar)",
  Mouse4: "Lateral (avançar)",
};

const KEYS: Record<string, string> = {
  ControlLeft: "Ctrl esquerdo",
  ControlRight: "Ctrl direito",
  ShiftLeft: "Shift esquerdo",
  ShiftRight: "Shift direito",
  AltLeft: "Alt esquerdo",
  AltRight: "Alt direito",
  Space: "Espaço",
  Tab: "Tab",
  CapsLock: "Caps Lock",
  Enter: "Enter",
  Backquote: "`",
  Control: "Ctrl",
  Shift: "Shift",
  Alt: "Alt",
  " ": "Espaço",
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

/** Tecla -> bind: o `code` (posição física); sem ele (alguns teclados virtuais), o `key`. */
export function keyBind(e: KeyboardEvent): Bind | null {
  return e.code || e.key || null;
}

export function actionOf(c: Controls, b: Bind): Action | null {
  if (c.fire.includes(b)) return "fire";
  if (c.restart.includes(b)) return "restart";
  return null;
}

/** Põe `b` no slot `slot` de `action`, tirando-o de qualquer outro lugar (sem bind duplicado). */
export function assign(c: Controls, action: Action, slot: 0 | 1, b: Bind | null): Controls {
  const strip = (pair: [Bind | null, Bind | null]): [Bind | null, Bind | null] =>
    [pair[0] === b ? null : pair[0], pair[1] === b ? null : pair[1]];
  const next: Controls = { ...c, fire: strip(c.fire), restart: strip(c.restart) };
  const pair: [Bind | null, Bind | null] = [...next[action]];
  pair[slot] = b;
  next[action] = pair;
  // atirar nunca fica sem nenhum bind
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

/** Entra em tela cheia (precisa de um gesto recente do usuário; falhar é silencioso). */
export function enterFullscreen() {
  if (document.fullscreenElement || !document.documentElement.requestFullscreen) return;
  document.documentElement.requestFullscreen({ navigationUI: "hide" }).catch(() => {
    /* sem gesto ou o navegador recusou: segue em janela */
  });
}
