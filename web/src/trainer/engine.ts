// O laço da sessão: trava o ponteiro, lê o movimento cru do mouse, move a
// câmera, desenha e grava tudo no formato da sessão (types.ts).

import { makeScenario, type Scenario } from "./scenarios";
import type { ScenarioId, SessionPayload, Settings } from "./types";
import { TRAINER_VERSION, cmPer360 } from "./types";
import { type Camera, WALL_Z, project } from "./world";

const COUNTDOWN_MS = 3000;

export interface RunHandle {
  stop(): void;
}

export interface RunCallbacks {
  onDone(payload: SessionPayload): void;
  onAbort(reason: string): void;
}

type LockOpts = { unadjustedMovement?: boolean };

async function lockPointer(el: HTMLElement): Promise<boolean> {
  // unadjustedMovement desliga a aceleração do SO: o movementX vira o count cru.
  try {
    await (el.requestPointerLock as (o?: LockOpts) => Promise<void>)({ unadjustedMovement: true });
    return true;
  } catch {
    await (el.requestPointerLock as (o?: LockOpts) => Promise<void> | void)();
    return false;
  }
}

export function runSession(
  canvas: HTMLCanvasElement,
  scenarioId: ScenarioId,
  settings: Settings,
  cb: RunCallbacks,
): RunHandle {
  const ctx = canvas.getContext("2d")!;
  const scenario: Scenario = makeScenario(scenarioId);
  const cam: Camera = { yaw: 0, pitch: 0 };
  const useRaw = "onpointerrawupdate" in window;
  const mouse: [number, number, number][] = [];
  const clicks: [number, "down" | "up", number][] = [];

  let unadjusted = false;
  let t0 = 0; // início da sessão (relógio do performance.now)
  let phase: "lock" | "countdown" | "live" | "done" = "lock";
  let countdownEnd = 0;
  let frames = 0;
  let raf = 0;
  let stopped = false;
  let flash = 0;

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

  function onDown(e: MouseEvent) {
    if (e.button !== 0) return;
    if (phase !== "live") return;
    const t = rel(e.timeStamp);
    const hit = scenario.fire(t, cam);
    if (hit >= 0) flash = performance.now();
    clicks.push([t, "down", hit]);
  }

  function onUp(e: MouseEvent) {
    if (e.button !== 0 || phase !== "live") return;
    clicks.push([rel(e.timeStamp), "up", -1]);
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
    const g = ctx.createLinearGradient(0, 0, 0, h);
    g.addColorStop(0, "#151a24");
    g.addColorStop(1, "#0b0e14");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, w, h);

    // grade da parede: dá referência de movimento ao girar a câmera
    ctx.strokeStyle = "rgba(120,140,180,0.13)";
    ctx.lineWidth = 1;
    const span = 40;
    for (let x = -span; x <= span; x += 2) {
      const a = project({ x, y: -span / 2, z: WALL_Z }, cam, w, h, fov);
      const b = project({ x, y: span / 2, z: WALL_Z }, cam, w, h, fov);
      if (a && b) {
        ctx.beginPath();
        ctx.moveTo(a.sx, a.sy);
        ctx.lineTo(b.sx, b.sy);
        ctx.stroke();
      }
    }
    for (let y = -span / 2; y <= span / 2; y += 2) {
      const a = project({ x: -span, y, z: WALL_Z }, cam, w, h, fov);
      const b = project({ x: span, y, z: WALL_Z }, cam, w, h, fov);
      if (a && b) {
        ctx.beginPath();
        ctx.moveTo(a.sx, a.sy);
        ctx.lineTo(b.sx, b.sy);
        ctx.stroke();
      }
    }

    if (phase === "live") {
      for (const t of scenario.targets()) {
        const p = project(t.pos, cam, w, h, fov);
        if (!p) continue;
        const rad = (p.focal * t.rec.r) / p.depth;
        const sg = ctx.createRadialGradient(p.sx - rad * 0.35, p.sy - rad * 0.35, rad * 0.1, p.sx, p.sy, rad);
        sg.addColorStop(0, "#ffd27a");
        sg.addColorStop(1, "#e0892b");
        ctx.fillStyle = sg;
        ctx.beginPath();
        ctx.arc(p.sx, p.sy, rad, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    // mira
    const cx = w / 2;
    const cy = h / 2;
    const dpr = window.devicePixelRatio || 1;
    const hitAge = now - flash;
    ctx.strokeStyle = hitAge < 90 ? "#7dffb0" : "#e8f0ff";
    ctx.lineWidth = 2 * dpr;
    const s = 7 * dpr;
    const gap = 3 * dpr;
    ctx.beginPath();
    ctx.moveTo(cx - s - gap, cy);
    ctx.lineTo(cx - gap, cy);
    ctx.moveTo(cx + gap, cy);
    ctx.lineTo(cx + s + gap, cy);
    ctx.moveTo(cx, cy - s - gap);
    ctx.lineTo(cx, cy - gap);
    ctx.moveTo(cx, cy + gap);
    ctx.lineTo(cx, cy + s + gap);
    ctx.stroke();

    // HUD
    ctx.fillStyle = "#e8f0ff";
    ctx.textAlign = "center";
    ctx.font = `${600} ${16 * dpr}px system-ui, sans-serif`;
    if (phase === "countdown") {
      const left = Math.ceil((countdownEnd - now) / 1000);
      ctx.font = `${700} ${64 * dpr}px system-ui, sans-serif`;
      ctx.fillText(`${Math.max(left, 1)}`, cx, cy - 60 * dpr);
    } else if (phase === "live") {
      const left = Math.max(0, scenario.durationMs - (now - t0));
      const hud = scenario.hud();
      ctx.font = `${700} ${28 * dpr}px system-ui, sans-serif`;
      ctx.fillText(hud.score, cx, 44 * dpr);
      ctx.font = `${500} ${14 * dpr}px system-ui, sans-serif`;
      ctx.fillStyle = "rgba(232,240,255,0.7)";
      ctx.fillText(`${hud.detail} · ${(left / 1000).toFixed(1)} s`, cx, 66 * dpr);
    } else if (phase === "lock") {
      ctx.fillText("Clique para travar o mouse e começar", cx, cy - 40 * dpr);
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
      scenario.update(t, cam);
      if (t >= scenario.durationMs) {
        finish(true);
        return;
      }
    }
    draw(now);
    raf = requestAnimationFrame(loop);
  }

  function finish(completed: boolean) {
    if (phase === "done") return;
    const wasLive = phase === "live";
    phase = "done";
    cleanup();
    if (document.pointerLockElement === canvas) document.exitPointerLock();
    if (!completed || !wasLive) {
      cb.onAbort("A sessão foi interrompida (o mouse saiu da trava). Comece de novo.");
      return;
    }
    const duration = scenario.durationMs;
    scenario.finish(duration);
    cb.onDone({
      schema: 1,
      trainer_version: TRAINER_VERSION,
      scenario: scenarioId,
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
    });
  }

  async function onCanvasClick() {
    if (phase !== "lock") return;
    try {
      unadjusted = await lockPointer(canvas);
    } catch {
      phase = "done";
      cleanup();
      cb.onAbort("Este navegador não deixou travar o mouse. Abra o Lakaim no Chrome ou no Edge, fora de iframe.");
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
    document.removeEventListener(moveEvent, onMove as EventListener);
    document.removeEventListener("mousedown", onDown);
    document.removeEventListener("mouseup", onUp);
    document.removeEventListener("pointerlockchange", onLockChange);
    canvas.removeEventListener("click", onCanvasClick);
    window.removeEventListener("resize", resize);
  }

  resize();
  window.addEventListener("resize", resize);
  document.addEventListener(moveEvent, onMove as EventListener);
  document.addEventListener("mousedown", onDown);
  document.addEventListener("mouseup", onUp);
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
