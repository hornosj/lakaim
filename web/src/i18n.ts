// Interface language: English or Brazilian Portuguese.
//
// Every visible string is written as t("English", "Português") at the place it
// is used: no keys to keep in sync, and an untranslated string simply shows in
// English. The choice is kept in this browser and goes to the server with every
// request (x-lakaim-lang), so the coach answers in the same language.
// Changing it re-mounts the app (App keys its tree on the language).

export type Lang = "en" | "pt";

const KEY = "lakaim.lang";

function initial(): Lang {
  try {
    const v = localStorage.getItem(KEY);
    if (v === "en" || v === "pt") return v;
  } catch {
    /* no storage: fall through to the browser's language */
  }
  return typeof navigator !== "undefined" && navigator.language?.toLowerCase().startsWith("pt") ? "pt" : "en";
}

let current: Lang = initial();
const listeners = new Set<(l: Lang) => void>();

export function getLang(): Lang {
  return current;
}

export function setLang(l: Lang): void {
  current = l;
  try {
    localStorage.setItem(KEY, l);
  } catch {
    /* the choice lasts for this tab only */
  }
  document.documentElement.lang = l === "pt" ? "pt-BR" : "en";
  listeners.forEach((f) => f(l));
}

export function onLang(f: (l: Lang) => void): () => void {
  listeners.add(f);
  return () => listeners.delete(f);
}

/** the string in the current language */
export function t(en: string, pt: string): string {
  return current === "pt" ? pt : en;
}

/** numbers with the current language's decimal separator */
export function num(v: number, digits = 1): string {
  return v.toLocaleString(current === "pt" ? "pt-BR" : "en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}
