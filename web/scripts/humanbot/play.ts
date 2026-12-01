// The controller: a human playing a KovaaK's map on the real engine with the
// motor model (motor.ts). Vision is delayed; the brain adds an efference copy of
// what it already commanded (a Smith predictor), plans a ballistic primary
// submovement after the reaction time, then corrects intermittently, matches the
// target's velocity when it moves, and clicks when its estimate says "on it and
// not sliding".

import type { ScenarioSpec } from "../../src/trainer/catalog";
import { makeScenario } from "../../src/trainer/scenarios";
import { angularSep, type Camera } from "../../src/trainer/world";
import { Hand, gauss, mulberry32, type Body, type Skill, type V2, SEGS } from "./motor";

const FRAME_MS = 7; // engine frame (~144 Hz)

function angles(p: { x: number; y: number; z: number }): V2 {
  return [(Math.atan2(p.x, p.z) * 180) / Math.PI, (Math.atan2(p.y, Math.hypot(p.x, p.z)) * 180) / Math.PI];
}

interface Frame {
  t: number;
  tg: Map<number, { a: V2; r: number }>;
}

interface Planned {
  t0: number;
  T: number;
  amp: V2;
}

const mj = (u: number) => (u <= 0 ? 0 : u >= 1 ? 1 : u * u * u * (10 - 15 * u + 6 * u * u));

export interface ShotTruth {
  t: number;
  errDeg: number; // actual crosshair-to-center error at the shot
  rDeg: number;
  relSpeed: number; // actual crosshair speed relative to the target (deg/s)
  hit: boolean;
  primaryDone: boolean;
}

export function play(spec: ScenarioSpec, body: Body, skill: Skill, seed: number, durationMs: number) {
  const rnd = mulberry32(seed);
  const realRandom = Math.random;
  Math.random = mulberry32(seed ^ 0x9e3779b9); // the engine's draws: same map sequence for every player with this seed
  try {
    const sc = makeScenario(spec.id, { ...spec, durationMs });
    const hand = new Hand(body, skill, rnd);
    const cam: Camera = { yaw: 0, pitch: 0 };
    const N = durationMs + 2;
    const camY = new Float64Array(N);
    const camP = new Float64Array(N);
    const planY = new Float64Array(N);
    const planP = new Float64Array(N);
    let planned: Planned[] = [];
    let pYaw = 0;
    let pPitch = 0;
    const pursuitPlan: V2 = [0, 0]; // deg/ms, noise-free mirror of the hand's pursuit
    const pursuitPlanT: V2 = [0, 0];
    const frames: Frame[] = [];
    const tpath: [number, number, number, number, number][] = [];
    const mouse: [number, number, number][] = [];
    const clicks: [number, "down" | "up", number][] = [];
    const shots: ShotTruth[] = [];
    const landings: [number, number, number, number][] = []; // [t, along(+past), perp, rDeg]
    let holdy = sc.interaction !== "click";

    // controller state
    let sel = -1;
    let state: "idle" | "wait" | "act" = "idle";
    let startAt = 0;
    let nextCorrAt = 0;
    let primaryEnd = 0;
    let primaryTarget = -1;
    let landingPending = false;
    let firePending = -1;
    let lastShot = -1e9;
    let visibleMs = 0;
    let onMs = 0;
    let wildMs = 0;
    const appeared = new Map<number, number>();
    const thrFrac = holdy ? 0.15 : 0.2;

    type Aim = { id: number; pos: { x: number; y: number; z: number }; r: number; hidden: boolean };
    const hook = (sc as unknown as { aimPoints?: () => Aim[] }).aimPoints;
    const aimList = (): Aim[] =>
      hook ? hook.call(sc) : sc.targets().map((x) => ({ id: x.rec.id, pos: x.pos, r: x.rec.r, hidden: false }));

    sc.start(0, cam);
    if (holdy) clicks.push([0, "down", -1]);

    const frameAt = (t: number): Frame | null => {
      let lo = 0;
      let hi = frames.length - 1;
      if (hi < 0 || frames[0].t > t) return null;
      while (lo < hi) {
        const mid = (lo + hi + 1) >> 1;
        if (frames[mid].t <= t) lo = mid;
        else hi = mid - 1;
      }
      return frames[lo];
    };
    // what the eye has of a target: its position τ ago and its velocity then
    const seen = (id: number, t: number) => {
      const f = frameAt(t - skill.visualDelayMs);
      const g = frameAt(t - skill.visualDelayMs - 40);
      const a = f?.tg.get(id);
      if (!a) return null;
      const b = g?.tg.get(id);
      const wrap = (d: number) => ((((d + 180) % 360) + 360) % 360) - 180;
      const v: V2 = b && f && g && f.t > g.t ? [wrap(a.a[0] - b.a[0]) / (f.t - g.t), (a.a[1] - b.a[1]) / (f.t - g.t)] : [0, 0];
      // a hand cannot pursue faster than this (≈ 400°/s); faster means a flick is needed
      const vmax = 0.4;
      const sp = Math.hypot(v[0], v[1]);
      if (sp > vmax) {
        v[0] *= vmax / sp;
        v[1] *= vmax / sp;
      }
      // perception is noisy and the error drifts (≈60 ms correlation): position as a
      // fraction of the target's radius, velocity relative plus 0.5°/s
      const vn: V2 = [v[0] * (1 + skill.perceptVel * pn[2]) + pn[4] * 0.0005, v[1] * (1 + skill.perceptVel * pn[3]) + pn[5] * 0.0005];
      return { a: [a.a[0] + pn[0] * skill.perceptPos * a.r, a.a[1] + pn[1] * skill.perceptPos * a.r] as V2, v: vn, r: a.r };
    };
    const tEst = (id: number, t: number, horizon: number): { a: V2; v: V2; r: number } | null => {
      const s = seen(id, t);
      if (!s) return null;
      const k = skill.predict * (skill.visualDelayMs + horizon);
      return { a: [s.a[0] + s.v[0] * k, s.a[1] + s.v[1] * k], v: s.v, r: s.r };
    };
    // where the crosshair is (seen τ ago + what was commanded since) and where the plan leads
    const camEst = (t: number): V2 => {
      const d = Math.max(0, Math.round(t - skill.visualDelayMs)); // array index: must be an integer
      return [camY[d] + (pYaw - planY[d]), camP[d] + (pPitch - planP[d])];
    };
    const remaining = (t: number): V2 => {
      let y = 0;
      let p = 0;
      for (const c of planned) {
        const left = 1 - mj((t - c.t0) / c.T);
        y += c.amp[0] * left;
        p += c.amp[1] * left;
      }
      return [y, p];
    };
    const planMove = (t: number, dy: number, dp: number, T: number, kind: "primary" | "correction") => {
      const r = hand.plan(t, dy, dp, T, kind);
      planned.push({ t0: r.t0, T: r.T, amp: r.deg });
      return r;
    };
    // perception noise state: OU processes (unit variance) for position x/y, velocity x/y and its floor
    const pn = [0, 0, 0, 0, 0, 0];
    const fitts = (D: number, rDeg: number, base: number, slope: number) =>
      skill.speedScale * hand.tensionSlow * (base + slope * Math.log2(1 + D / Math.max(0.05, 2 * rDeg)));

    for (let t = 0; t <= durationMs; t++) {
      for (let i = 0; i < pn.length; i++) pn[i] += -pn[i] / 60 + gauss(rnd) * Math.sqrt(2 / 60);
      // ---- engine frame
      if (t % FRAME_MS === 0) {
        const ev = sc.update(t, cam, holdy);
        void ev;
        const nowHoldy = sc.interaction !== "click";
        if (nowHoldy !== holdy) {
          clicks.push([t, nowHoldy ? "down" : "up", -1]);
          holdy = nowHoldy;
        }
        const tg = new Map<number, { a: V2; r: number }>();
        const aimable = aimList();
        for (const x of aimable) {
          if (x.hidden) continue; // behind a wall: the eye has nothing
          const a = angles(x.pos);
          // yaw wraps at ±180°: keep it as the equivalent nearest the camera
          a[0] = cam.yaw + ((((a[0] - cam.yaw + 180) % 360) + 360) % 360) - 180;
          const rDeg = (Math.atan(x.r / Math.hypot(x.pos.x, x.pos.y, x.pos.z)) * 180) / Math.PI;
          tg.set(x.id, { a, r: rDeg });
          if (!appeared.has(x.id)) appeared.set(x.id, t);
          tpath.push([t, x.id, +a[0].toFixed(3), +a[1].toFixed(3), +rDeg.toFixed(3)]);
        }
        frames.push({ t, tg });
      }
      const live = frames.length ? frames[frames.length - 1].tg : new Map();

      // ---- choose a target (nearest one the eye already has)
      if (sel < 0 || !live.has(sel)) {
        if (sel >= 0) {
          // it died or left: stop pursuing, forget the rest of the plan's intent
          pursuitPlanT[0] = pursuitPlanT[1] = 0;
          hand.pursue(0, 0);
        }
        sel = -1;
        state = "idle";
        let best = Infinity;
        for (const x of aimList()) {
          if (x.hidden || !seen(x.id, t)) continue;
          const s = angularSep(cam, x.pos);
          if (s < best) {
            best = s;
            sel = x.id;
          }
        }
        if (sel >= 0) {
          const ta = appeared.get(sel) ?? t;
          const rt = skill.rtMs + gauss(rnd) * skill.rtSdMs;
          startAt = Math.max(t + skill.switchPlanMs * (0.85 + 0.3 * rnd()), ta + rt);
          state = "wait";
        }
      }

      // ---- while the mouse is in the air (clutch) nothing can be aimed
      if (hand.lifted(t)) {
        startAt = Math.max(startAt, hand.liftUntil + 20);
        nextCorrAt = Math.max(nextCorrAt, hand.liftUntil + 20);
      }

      // ---- primary
      if (state === "wait" && t >= startAt && sel >= 0) {
        const c0 = camEst(t);
        const rem = remaining(t);
        const guess = tEst(sel, t, 200);
        if (guess) {
          const D = Math.hypot(guess.a[0] - c0[0] - rem[0], guess.a[1] - c0[1] - rem[1]);
          const T = Math.max(60, fitts(D, guess.r, 70, 45));
          const e = tEst(sel, t, T)!;
          const ey = e.a[0] - c0[0] - rem[0];
          const ep = e.a[1] - c0[1] - rem[1];
          const pm = planMove(t, ey * skill.primaryGain, ep * skill.primaryGain, T, "primary");
          primaryEnd = pm.t0 + pm.T;
          primaryTarget = sel;
          landingPending = true;
          nextCorrAt = Math.max(primaryEnd + skill.corrLatencyMs * (0.8 + 0.4 * rnd()), hand.lockoutUntil);
          state = "act";
        }
      }

      // ---- landing of the primary (truth): where it stopped relative to the target
      if (landingPending && t >= primaryEnd) {
        landingPending = false;
        const x = live.get(primaryTarget);
        if (x) {
          const e: V2 = [x.a[0] - cam.yaw, x.a[1] - cam.pitch];
          const m = planned.length ? planned[planned.length - 1].amp : e;
          const n = Math.hypot(m[0], m[1]) || 1;
          const u: V2 = [m[0] / n, m[1] / n];
          const along = -(e[0] * u[0] + e[1] * u[1]); // + = past the target
          const perp = e[0] * -u[1] + e[1] * u[0];
          landings.push([t, along, perp, x.r]);
        }
      }

      // ---- intermittent corrections and pursuit
      if (state === "act" && sel >= 0 && t >= nextCorrAt) {
        const Tc0 = 120;
        const e0 = tEst(sel, t, Tc0);
        if (e0) {
          const speed = Math.hypot(e0.v[0], e0.v[1]) * 1000;
          if (speed > 4) {
            pursuitPlanT[0] = e0.v[0] * skill.pursuitGain;
            pursuitPlanT[1] = e0.v[1] * skill.pursuitGain;
            hand.pursue(pursuitPlanT[0] * 1000, pursuitPlanT[1] * 1000);
          } else {
            pursuitPlanT[0] = pursuitPlanT[1] = 0;
            hand.pursue(0, 0);
          }
          const c0 = camEst(t);
          const rem = remaining(t);
          const ey0 = e0.a[0] - c0[0] - rem[0] - pursuitPlan[0] * Tc0;
          const ep0 = e0.a[1] - c0[1] - rem[1] - pursuitPlan[1] * Tc0;
          const D = Math.hypot(ey0, ep0);
          if (D > Math.max(0.05, thrFrac * e0.r)) {
            const Tc = Math.max(80, fitts(D, e0.r, 60, 35));
            const e = tEst(sel, t, Tc)!;
            const cm = planMove(t, e.a[0] - c0[0] - rem[0] - pursuitPlan[0] * Tc, e.a[1] - c0[1] - rem[1] - pursuitPlan[1] * Tc, Tc, "correction");
            nextCorrAt = t + Math.max(skill.intermittentMs, cm.T * 0.7);
          } else nextCorrAt = t + skill.intermittentMs * 0.5;
          nextCorrAt = Math.max(nextCorrAt, hand.lockoutUntil);
        }
      }

      // ---- click decision (click maps)
      if (!holdy && state === "act" && sel >= 0 && firePending < 0 && t - lastShot >= skill.clickRefractoryMs) {
        const e = tEst(sel, t, 0);
        if (e) {
          const c = camEst(t);
          const err = Math.hypot(e.a[0] - c[0], e.a[1] - c[1]);
          // the hand's own speed comes from the efference copy, over the last 10 ms
          const d10 = Math.max(0, t - 10);
          const vy = (pYaw - planY[d10]) / (t - d10 || 1) - e.v[0];
          const vp = (pPitch - planP[d10]) / (t - d10 || 1) - e.v[1];
          const rel = Math.hypot(vy, vp) * 1000;
          if (err <= skill.aimTol * e.r && rel <= skill.confirmDegS) firePending = t + Math.max(8, 25 + gauss(rnd) * 8);
        }
      }
      if (firePending >= 0 && t >= firePending) {
        firePending = -1;
        lastShot = t;
        const x = live.get(sel);
        const hit = sc.fire(t, cam);
        clicks.push([t, "down", hit], [t + 20 + Math.round(rnd() * 30), "up", -1]);
        hand.click(t);
        if (x) {
          // actual relative speed over the last 10 ms
          const d10 = Math.max(0, t - 10);
          const f = frameAt(t - 10);
          const prev = f?.tg.get(sel);
          const tv: V2 = prev ? [(x.a[0] - prev.a[0]) / (t - f!.t || 1), (x.a[1] - prev.a[1]) / (t - f!.t || 1)] : [0, 0];
          const cv: V2 = [(cam.yaw - camY[d10]) / (t - d10 || 1), (cam.pitch - camP[d10]) / (t - d10 || 1)];
          shots.push({
            t,
            errDeg: Math.hypot(x.a[0] - cam.yaw, x.a[1] - cam.pitch),
            rDeg: x.r,
            relSpeed: Math.hypot(cv[0] - tv[0], cv[1] - tv[1]) * 1000,
            hit: hit >= 0,
            primaryDone: t >= primaryEnd,
          });
        }
      }

      // ---- efference copy (noise-free plan) advances
      let dy = 0;
      let dp = 0;
      const keep: Planned[] = [];
      for (const c of planned) {
        const a = mj((t - 1 - c.t0) / c.T);
        const b = mj((t - c.t0) / c.T);
        dy += c.amp[0] * (b - a);
        dp += c.amp[1] * (b - a);
        if (t < c.t0 + c.T) keep.push(c);
      }
      planned = keep;
      const lp = Math.min(1, ((2 * Math.PI * 3.5) / 1000) * 1.2);
      pursuitPlan[0] += (pursuitPlanT[0] - pursuitPlan[0]) * lp;
      pursuitPlan[1] += (pursuitPlanT[1] - pursuitPlan[1]) * lp;
      pYaw += dy + pursuitPlan[0];
      pPitch += dp + pursuitPlan[1];
      planY[t] = pYaw;
      planP[t] = pPitch;

      // ---- the hand moves; the sensor reports counts
      const pursuing = Math.hypot(pursuitPlanT[0], pursuitPlanT[1]) > 0;
      const [cx, cy] = hand.step(t, pursuing);
      if (cx || cy) {
        mouse.push([t, cx, cy]);
        const dpc = 360 / body.cm360 / (body.dpi / 2.54);
        cam.yaw += cx * dpc;
        cam.pitch = Math.max(-89, Math.min(89, cam.pitch - cy * dpc));
      }
      camY[t] = cam.yaw;
      camP[t] = cam.pitch;
      // task metrics independent of the map's score rules
      if (live.size) {
        visibleMs++;
        const x = sel >= 0 ? live.get(sel) : undefined;
        if (x && Math.hypot(x.a[0] - cam.yaw, x.a[1] - cam.pitch) <= x.r) onMs++;
        for (const [, v] of live) if (Math.abs(v.a[1]) > 80) wildMs++;
      }
    }
    if (holdy) clicks.push([durationMs, "up", -1]);
    sc.finish(durationMs);
    const hud = sc.hud();
    const recs = sc.records();
    const total = SEGS.reduce((s, g) => s + hand.path[g], 0) || 1;
    const totalP = SEGS.reduce((s, g) => s + hand.pathPursuit[g], 0) || 1;
    return {
      score: parseFloat(hud.score),
      detail: hud.detail,
      kills: recs.filter((r) => r.killed).length,
      visibleFrac: visibleMs / (durationMs + 1),
      onTargetFrac: visibleMs ? onMs / visibleMs : 0,
      wildFrac: visibleMs ? wildMs / visibleMs : 0,
      session: {
        schema: 1,
        trainer_version: 3,
        scenario: spec.id,
        spec: sc.spec,
        duration_ms: durationMs,
        settings: { dpi: body.dpi, cm_per_360: body.cm360, deg_per_count: 360 / body.cm360 / (body.dpi / 2.54), fov_h: 103 },
        mouse,
        clicks,
        targets: recs,
        tpath,
      },
      truth: {
        share: Object.fromEntries(SEGS.map((g) => [g, hand.path[g] / total])),
        pathCm: hand.path,
        pursuitShare: Object.fromEntries(SEGS.map((g) => [g, hand.pathPursuit[g] / totalP])),
        pursuitCm: SEGS.reduce((s, g) => s + hand.pathPursuit[g], 0),
        slips: hand.slips,
        lifts: hand.lifts,
        liftLog: hand.liftLog,
        stuckMs: hand.stuckMs,
        subs: hand.subs.map((s) => [s.t0, s.T, s.kind === "primary" ? 0 : s.kind === "correction" ? 1 : 2, +s.cm.arm.toFixed(4), +s.cm.wrist.toFixed(4), +s.cm.finger.toFixed(4), +s.deg.toFixed(3)]),
        shots,
        landings,
      },
    };
  } finally {
    Math.random = realRandom;
  }
}
