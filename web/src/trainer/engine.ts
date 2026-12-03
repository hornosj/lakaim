// The session loop: locks the pointer, reads raw mouse movement, moves the
// camera, draws, and records everything in the session format (types.ts).

import { type Appearance, drawCrosshair, drawTarget, withAlpha } from "./appearance";
import type { ScenarioSpec } from "./catalog";
import { makeScenario, type Scenario } from "./scenarios";
import { Sounds, type SoundSettings } from "./sound";
import type { KovaaksScore, ScenarioId, SessionPayload, Settings } from "./types";
import { TRAINER_VERSION, cmPer360 } from "./types";
import { type Bind, type Controls, DEFAULT_CONTROLS, actionOf, bindLabel, keyBind, mouseBind } from "./keys";
import { drawScene, roomFor } from "./room";
import { type Camera, project } from "./world";
import { t } from "../i18n";

const COUNTDOWN_MS = 3000;
const FLASH_MS = 90;

export interface RunHandle {
  stop(): void;
}

export interface RunCallbacks {
  onDone(payload: SessionPayload): void;
  onAbort(reason: string): void;
  /** the player pressed the restart bind */
  onRestart?(): void;
}

export interface Prefs {
  appearance: Appearance;
  sound: SoundSettings;
  /** generated scenario: the full specification (the id alone is not in the catalog) */
  spec?: ScenarioSpec | null;
  controls?: Controls;
}

type LockOpts = { unadjustedMovement?: boolean };

async function lockPointer(el: HTMLElement): Promise<boolean> {
  // unadjustedMovement turns off OS acceleration: movementX becomes the raw count.
  try {
    await (el.requestPointerLock as (o?: LockOpts) => Promise<void>)({ unadjustedMovement: true });
    return true;
  } catch {
    await (el.requestPointerLock as (o?: LockOpts) => Promise<void> | void)();
    return false;
  }
}

function isLight(c: string): boolean {
  const m = /^#?([0-9a-f]{6})$/i.exec(c.trim());
  if (!m) return false;
  const n = parseInt(m[1], 16);
  return 0.299 * ((n >> 16) & 255) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255) > 150;
}

// the last finished run's KovaaK's score, for the results screen (the analysis comes back
// from the server without it until the backend echoes `kovaaks_score`)
let lastKovaaks: { scenario: ScenarioId; at: number; score: KovaaksScore } | null = null;

/** The KovaaK's score of the run just played on `scenario` (within the last 10 min), if any. */
export function lastKovaaksScore(scenario: ScenarioId): KovaaksScore | null {
  return lastKovaaks && lastKovaaks.scenario === scenario && Date.now() - lastKovaaks.at < 600_000 ? lastKovaaks.score : null;
}

export function runSession(
  canvas: HTMLCanvasElement,
  scenarioId: ScenarioId,
  settings: Settings,
  prefs: Prefs,
  cb: RunCallbacks,
): RunHandle {
  const ctx = canvas.getContext("2d")!;
  const scenario: Scenario = makeScenario(scenarioId, prefs.spec);
  const look = prefs.appearance;
  const sounds = new Sounds(prefs.sound);
  const cam: Camera = { yaw: 0, pitch: 0 };
  const useRaw = "onpointerrawupdate" in window;
  const mouse: [number, number, number][] = [];
  const clicks: [number, "down" | "up", number][] = [];
  const hudColor = isLight(look.bgColor) ? "#101418" : "#e8f0ff";
  const controls = prefs.controls ?? DEFAULT_CONTROLS;
  // the room around the target area (the diagnostic Flick spawns within ±55° × ±20°)
  const room = roomFor(scenario.spec?.box ?? (scenarioId === "flick" ? { yaw: 55, pitch: 20 } : { yaw: 40, pitch: 14 }));
  const pressed = new Set<Bind>(); // fire binds currently held

  let unadjusted = false;
  let t0 = 0; // session start (performance.now clock)
  let phase: "lock" | "countdown" | "live" | "done" = "lock";
  let countdownEnd = 0;
  let frames = 0;
  let raf = 0;
  let stopped = false;
  let flash = 0;
  let lastSpawnId = 0; // highest target id seen so far: new id = a target spawned (spawn sound)
  let holding = false;
  let onTarget = false;

  const rel = (ts: number) => Math.round((ts - t0) * 1000) / 1000;

  function resize() {
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(canvas.clientWidth * dpr);
    canvas.height = Math.round(canvas.clientHeight * dpr);
  }

  function onMove(e: PointerEvent) {
    if (phase !== "live" && phase !== "countdown") return;
    const events = !useRaw && e.getCoalescedEvents ? e.getCoalescedEvents() : [e];
    for (const ev of events) {
      const dx = ev.movementX;
      const dy = ev.movementY;
      if (dx === 0 && dy === 0) continue;
      cam.yaw += dx * settings.degPerCount;
      cam.pitch = Math.max(-89, Math.min(89, cam.pitch - dy * settings.degPerCount));
      if (phase === "live") mouse.push([rel(ev.timeStamp), dx, dy]);
    }
  }

  // fire: either of the two binds. The shot happens when the FIRST one is
  // pressed; release only counts when the last one is released (hold in tracking).
  function press(b: Bind, ts: number) {
    if (pressed.has(b)) return;
    pressed.add(b);
    if (pressed.size === 1) fireDown(ts);
  }

  function release(b: Bind, ts: number) {
    if (!pressed.delete(b)) return;
    if (pressed.size === 0) fireUp(ts);
  }

  function onInput(b: Bind, ts: number, down: boolean, ev: Event) {
    const act = actionOf(controls, b);
    if (!act) return;
    if (phase === "live" || phase === "countdown") ev.preventDefault();
    if (act === "restart") {
      if (down && phase !== "done" && cb.onRestart) {
        phase = "done";
        cleanup();
        cb.onRestart();
      }
      return;
    }
    if (down) press(b, ts);
    else release(b, ts);
  }

  function onMouseDown(e: MouseEvent) {
    onInput(mouseBind(e.button), e.timeStamp, true, e);
  }

  function onMouseUp(e: MouseEvent) {
    onInput(mouseBind(e.button), e.timeStamp, false, e);
  }

  function onKeyDown(e: KeyboardEvent) {
    const b = keyBind(e);
    if (!b) return;
    if (e.repeat) {
      if (actionOf(controls, b)) e.preventDefault();
      return;
    }
    onInput(b, e.timeStamp, true, e);
  }

  function onKeyUp(e: KeyboardEvent) {
    const b = keyBind(e);
    if (b) onInput(b, e.timeStamp, false, e);
  }

  function onWheel(e: WheelEvent) {
    // with Ctrl as fire, Ctrl + wheel would zoom the page mid-session
    if (phase === "live" || phase === "countdown") e.preventDefault();
  }

  function onContextMenu(e: Event) {
    if (phase !== "done") e.preventDefault(); // right click can be a bind
  }

  function fireDown(ts: number) {
    if (phase !== "live") return;
    holding = true;
    const t = rel(ts);
    const hit = scenario.fire(t, cam);
    if (hit >= 0) {
      flash = performance.now();
      sounds.kill();
    } else if (scenario.interaction === "click") {
      sounds.miss();
    }
    clicks.push([t, "down", hit]);
  }

  function fireUp(ts: number) {
    if (phase !== "live" || !holding) return;
    holding = false;
    clicks.push([rel(ts), "up", -1]);
  }

  function onLockChange() {
    if (document.pointerLockElement !== canvas && (phase === "live" || phase === "countdown")) {
      finish(false);
    }
  }

  function draw(now: number) {
    const w = canvas.width;
    const h = canvas.height;
    const fov = settings.fovH;
    const dpr = window.devicePixelRatio || 1;

    if (scenario.draw) scenario.draw(ctx, look, cam, w, h, fov, dpr, phase === "live");
    else drawScene(ctx, look, cam, w, h, fov, room, dpr);

    if (phase === "live" && !scenario.draw) {
      const tracky = scenario.interaction !== "click";
      for (const t of scenario.targets()) {
        const p = project(t.pos, cam, w, h, fov);
        if (!p) continue;
        const rad = (p.focal * t.rec.r) / p.depth;
        const on = tracky && Math.hypot(p.sx - w / 2, p.sy - h / 2) <= rad;
        drawTarget(ctx, look, p.sx, p.sy, rad, on, t.hp, dpr);
      }
    }

    drawCrosshair(ctx, look, w / 2, h / 2, dpr, now - flash < FLASH_MS);

    // HUD
    const cx = w / 2;
    const cy = h / 2;
    ctx.fillStyle = hudColor;
    ctx.textAlign = "center";
    ctx.font = `${600} ${16 * dpr}px system-ui, sans-serif`;
    if (phase === "countdown") {
      const left = Math.ceil((countdownEnd - now) / 1000);
      ctx.font = `${700} ${64 * dpr}px system-ui, sans-serif`;
      ctx.fillText(`${Math.max(left, 1)}`, cx, cy - 60 * dpr);
      ctx.font = `${500} ${15 * dpr}px system-ui, sans-serif`;
      ctx.fillText(scenario.title, cx, cy + 60 * dpr);
    } else if (phase === "live") {
      const left = Math.max(0, scenario.durationMs - (now - t0));
      const hud = scenario.hud();
      ctx.font = `${700} ${28 * dpr}px system-ui, sans-serif`;
      ctx.fillText(hud.score, cx, 44 * dpr);
      ctx.font = `${500} ${14 * dpr}px system-ui, sans-serif`;
      ctx.fillStyle = withAlpha(hudColor, 0.7);
      ctx.fillText(`${hud.detail} · ${(left / 1000).toFixed(1)} s`, cx, 66 * dpr);
    } else if (phase === "lock") {
      ctx.fillText(t(`${scenario.title}: click to lock the mouse and start`, `${scenario.title}: clique para travar o mouse e começar`), cx, cy - 40 * dpr);
      ctx.font = `${500} ${13 * dpr}px system-ui, sans-serif`;
      ctx.fillStyle = withAlpha(hudColor, 0.7);
      const fire = controls.fire.filter(Boolean).map(bindLabel).join(t(" or ", " ou "));
      const again = controls.restart.filter(Boolean).map(bindLabel).join(t(" or ", " ou "));
      ctx.fillText(
        t(`Fire: ${fire}${again ? ` · Restart: ${again}` : ""} · Esc exits`, `Atirar: ${fire}${again ? ` · Recomeçar: ${again}` : ""} · Esc sai`),
        cx,
        cy - 14 * dpr,
      );
    }
  }

  function loop(now: number) {
    if (stopped) return;
    frames++;
    if (phase === "countdown" && now >= countdownEnd) {
      phase = "live";
      t0 = now;
      cam.yaw = 0;
      cam.pitch = 0;
      scenario.start(0, cam);
    }
    if (phase === "live") {
      const t = now - t0;
      const ev = scenario.update(t, cam, holding);
      onTarget = ev.onTarget;
      if (ev.kills.length) {
        flash = now;
        sounds.kill();
      } else if (onTarget && holding && scenario.interaction !== "click") {
        sounds.tick(now);
      }
      let newest = lastSpawnId;
      for (const tg of scenario.targets()) newest = Math.max(newest, tg.rec.id);
      if (newest > lastSpawnId) {
        lastSpawnId = newest;
        sounds.spawn();
      }
      if (t >= scenario.durationMs || scenario.over?.(t)) {
        finish(true, Math.min(t, scenario.durationMs));
        return;
      }
    }
    draw(now);
    raf = requestAnimationFrame(loop);
  }

  function finish(completed: boolean, endMs?: number) {
    if (phase === "done") return;
    const wasLive = phase === "live";
    phase = "done";
    cleanup();
    if (document.pointerLockElement === canvas) document.exitPointerLock();
    if (!completed || !wasLive) {
      cb.onAbort(t("The session was interrupted (the mouse lock was released). Start again.", "A sessão foi interrompida (o mouse saiu da trava). Comece de novo."));
      return;
    }
    const duration = Math.round(endMs ?? scenario.durationMs);
    scenario.finish(duration);
    const kovaaks = scenario.kovaaks?.();
    lastKovaaks = kovaaks ? { scenario: scenarioId, at: Date.now(), score: kovaaks } : null;
    cb.onDone({
      schema: 1,
      trainer_version: TRAINER_VERSION,
      scenario: scenarioId,
      spec: scenario.spec,
      started_at: new Date(Date.now() - duration).toISOString(),
      duration_ms: duration,
      settings: {
        dpi: settings.dpi,
        game: settings.game,
        sens: settings.sens,
        deg_per_count: settings.degPerCount,
        fov_h: settings.fovH,
        cm_per_360: cmPer360(settings.degPerCount, settings.dpi),
      },
      client: {
        user_agent: navigator.userAgent,
        input_event: useRaw ? "pointerrawupdate" : "pointermove",
        unadjusted_movement: unadjusted,
        screen: [canvas.width, canvas.height],
        device_pixel_ratio: window.devicePixelRatio || 1,
        frames,
      },
      mouse,
      clicks,
      targets: scenario.records(),
      target_path: scenario.path(),
      adaptive_trace: scenario.trace(),
      ...(kovaaks ? { kovaaks_score: kovaaks } : {}),
    });
  }

  async function onCanvasClick() {
    if (phase !== "lock") return;
    sounds.unlock(); // audio can only start from a user gesture
    try {
      unadjusted = await lockPointer(canvas);
    } catch {
      phase = "done";
      cleanup();
      cb.onAbort(
        t(
          "This browser would not lock the mouse. Open Lakaim in Chrome or Edge, outside an iframe.",
          "Este navegador não deixou travar o mouse. Abra o Lakaim no Chrome ou no Edge, fora de iframe.",
        ),
      );
      return;
    }
    if (document.pointerLockElement !== canvas) return;
    phase = "countdown";
    countdownEnd = performance.now() + COUNTDOWN_MS;
  }

  const moveEvent = useRaw ? "pointerrawupdate" : "pointermove";
  function cleanup() {
    stopped = true;
    cancelAnimationFrame(raf);
    sounds.close();
    document.removeEventListener(moveEvent, onMove as EventListener);
    document.removeEventListener("mousedown", onMouseDown);
    document.removeEventListener("mouseup", onMouseUp);
    document.removeEventListener("keydown", onKeyDown);
    document.removeEventListener("keyup", onKeyUp);
    document.removeEventListener("contextmenu", onContextMenu);
    document.removeEventListener("wheel", onWheel);
    document.removeEventListener("pointerlockchange", onLockChange);
    canvas.removeEventListener("click", onCanvasClick);
    window.removeEventListener("resize", resize);
  }

  resize();
  window.addEventListener("resize", resize);
  document.addEventListener(moveEvent, onMove as EventListener);
  document.addEventListener("mousedown", onMouseDown);
  document.addEventListener("mouseup", onMouseUp);
  document.addEventListener("keydown", onKeyDown);
  document.addEventListener("keyup", onKeyUp);
  document.addEventListener("contextmenu", onContextMenu);
  document.addEventListener("wheel", onWheel, { passive: false });
  document.addEventListener("pointerlockchange", onLockChange);
  canvas.addEventListener("click", onCanvasClick);
  raf = requestAnimationFrame(loop);

  return {
    stop() {
      if (phase === "done") return;
      phase = "done";
      cleanup();
      if (document.pointerLockElement === canvas) document.exitPointerLock();
    },
  };
}
