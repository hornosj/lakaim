// A tab left open across a deploy keeps running the old JavaScript (seen on 2026-11-30: a
// drill with humanoid scenes played as spheres in the old room). The site checks which
// bundle the server serves now and reloads itself when it changed, but never mid-drill.

const EVERY_MS = 5 * 60 * 1000;

function loadedBundle(): string | null {
  const s = document.querySelector<HTMLScriptElement>('script[type="module"][src*="/assets/index-"]');
  return s ? new URL(s.src).pathname : null;
}

// long work the page is doing (uploading and processing a recording, building a drill)
let working = 0;
export async function whileWorking<T>(job: () => Promise<T>): Promise<T> {
  working++;
  try {
    return await job();
  } finally {
    working--;
  }
}

function busy(): boolean {
  // a drill holds the pointer (and usually the whole screen)
  return working > 0 || !!document.pointerLockElement || !!document.fullscreenElement;
}

async function check(current: string) {
  if (busy() || document.visibilityState !== "visible") return;
  try {
    const html = await (await fetch("/", { cache: "no-store" })).text();
    const served = /\/assets\/index-[\w-]+\.js/.exec(html)?.[0];
    if (served && served !== current && !busy()) location.reload();
  } catch {
    // offline or the server is waking up: try again later
  }
}

export function watchForNewVersion() {
  const current = loadedBundle();
  if (!current) return; // dev server: no hashed bundle
  setInterval(() => void check(current), EVERY_MS);
  document.addEventListener("visibilitychange", () => void check(current));
  window.addEventListener("focus", () => void check(current));
}
