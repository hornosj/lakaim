"""Analysis of the catalog scenarios (web/src/trainer/catalog.ts).

The session carries the whole spec (`spec`), so the analysis knows the
interaction, the target radius and the kind of motion without knowing the
catalog:

- click: a click kills. Per kill: time to kill, reaction and direction of the
  first movement; on a static target, also overshoot and corrections (the whole
  flick).
- track: hold with the crosshair on the target. Time on target, error,
  ahead/behind and the lag to realign when the target changes direction.
- hold-kill: holding drains health until the kill (switching). Kills, time to
  kill, switch time and firing efficiency.

A kill's trial starts at the PREVIOUS kill (or at the target's spawn, whichever
comes later): with several targets on screen, that is when the player starts
going after it.
"""

from __future__ import annotations

import math

import numpy as np

from . import staircase, trials
from .kinematics import Kinematics
from .measures import summary
from .segments import Bout


def adaptive_summary(spec: dict, trace: list) -> dict:
    """The result of an adaptive scenario is the staircase's EQUILIBRIUM POINT,
    not the score (which stays near 70.7% on purpose).

    The reversals are replayed from the recorded outcomes with the same
    staircase as the browser; if the replayed values do not match the recorded
    ones, the trace is treated as suspect and the reversals come from the
    recorded values."""
    ad = spec["adaptive"]
    cfg = staircase.Config.from_spec(ad)
    rows = [(float(t), float(v), bool(ok)) for t, v, ok in (trace or [])]
    s = staircase.start(cfg)
    replay_ok = True
    first_eq_trial = None
    for i, (_, v, ok) in enumerate(rows):
        if abs(s.value - v) > 1e-3 * max(1.0, abs(v)):
            replay_ok = False
        s = staircase.step(cfg, s, ok)
        if first_eq_trial is None and len(s.reversals) > 2:
            first_eq_trial = i + 1
    reversals = s.reversals
    if not replay_ok:
        reversals = _reversals_from_values([v for _, v, _ in rows])
    eq = staircase.equilibrium(reversals)
    after = rows[first_eq_trial:] if first_eq_trial is not None else []
    return {
        "param": ad["param"],
        "start": float(ad["start"]),
        "trials": len(rows),
        "reversals": len(reversals),
        "equilibrium": eq,
        "converged": eq is not None,
        "success_rate": float(np.mean([ok for _, _, ok in rows])) if rows else None,
        "success_rate_after_convergence": float(np.mean([ok for _, _, ok in after])) if after else None,
        "final": rows[-1][1] if rows else None,
        "replay_ok": replay_ok,
        "trace": [[t, v, int(ok)] for t, v, ok in rows],
    }


def _reversals_from_values(values: list[float]) -> list[float]:
    out, last_dir = [], 0
    for a, b in zip(values, values[1:]):
        if b == a:
            continue
        d = 1 if b > a else -1
        if last_dir and d != last_dir:
            out.append(a)
        last_dir = d
    return out


def _holding(kin: Kinematics, clicks: list) -> np.ndarray:
    """Left button held, sample by sample on the grid."""
    held = np.zeros(len(kin.t), dtype=bool)
    events = sorted((float(c[0]), c[1]) for c in clicks if c[1] in ("down", "up"))
    state, last_i = False, 0
    for t, kind in events:
        i = kin.index(t)
        held[last_i:i] = state
        state, last_i = kind == "down", i
    held[last_i:] = state
    return held


def _target_track(kin: Kinematics, target: dict, rows: np.ndarray, end_ms: float):
    """Target yaw/pitch on the grid, within its lifetime; None outside it."""
    s = float(target["spawn_ms"])
    i0, i1 = kin.index(s), kin.index(end_ms)
    t = kin.t[i0 : i1 + 1]
    if len(rows) >= 2:
        z = float(target["z"])
        yaw = np.degrees(np.arctan2(rows[:, 2], z))
        pitch = np.degrees(np.arctan2(rows[:, 3], np.hypot(rows[:, 2], z)))
        return i0, np.interp(t, rows[:, 0], yaw), np.interp(t, rows[:, 0], pitch)
    ty, tp = trials.target_angles(target["x"], target["y"], target["z"])
    return i0, np.full(len(t), ty), np.full(len(t), tp)


def analyze_spec(session: dict, kin: Kinematics, bouts: list[Bout], duration: float) -> dict:
    spec = session["spec"]
    inter = spec["interaction"]
    r_deg = float(spec["radiusDeg"])
    clicks = session.get("clicks") or []
    targets = [t for t in session["targets"] if t.get("spawn_ms") is not None]
    path = np.asarray(session.get("target_path") or [], dtype=float).reshape(-1, 4)
    held = _holding(kin, clicks)
    n = len(kin.t)

    # crosshair on some target, and which one, sample by sample
    best_sep = np.full(n, np.inf)
    best_id = np.full(n, -1)
    tracks = {}
    for tg in targets:
        end = float(tg["end_ms"]) if tg.get("end_ms") is not None else duration
        rows = path[path[:, 1] == tg["id"]] if len(path) else path
        i0, yaw_t, pitch_t = _target_track(kin, tg, rows, end)
        tracks[tg["id"]] = (i0, yaw_t, pitch_t)
        sl = slice(i0, i0 + len(yaw_t))
        sep = trials.great_circle(kin.yaw[sl], kin.pitch[sl], yaw_t, pitch_t)
        better = sep < best_sep[sl]
        best_sep[sl] = np.where(better, sep, best_sep[sl])
        best_id[sl] = np.where(better, tg["id"], best_id[sl])
    on = best_sep <= r_deg
    minutes = duration / 60000.0
    killed = sorted((t for t in targets if t.get("killed")), key=lambda t: t["end_ms"])

    out: dict = {"spec": spec, "scenario_name": spec.get("name")}

    def windows():
        """(target, trial start, end) for each kill, in order."""
        prev = 0.0
        for tg in killed:
            start = max(float(tg["spawn_ms"]), prev)
            yield tg, start, float(tg["end_ms"])
            prev = float(tg["end_ms"])

    if inter == "click":
        shots = sum(1 for c in clicks if c[1] == "down")
        static = spec["motion"]["kind"] == "static"
        rows_out, react, direction, ttk = [], [], [], []
        anticipated = wrong = 0
        static_trials = []
        for tg, start, end in windows():
            ttk.append(end - start)
            i_s, i_e = kin.index(start), kin.index(end)
            i0, yaw_t, pitch_t = tracks[tg["id"]]
            k = min(max(i_s - i0, 0), len(yaw_t) - 1)
            cosk = math.cos(math.radians(pitch_t[k]))
            d = np.array([(yaw_t[k] - kin.yaw[i_s]) * cosk, pitch_t[k] - kin.pitch[i_s]])
            if np.hypot(*d) < 1e-6 or i_e <= i_s:
                continue
            u = d / np.hypot(*d)
            onset = trials._onset(kin, i_s, i_e, u, cosk)
            if onset is not None:
                rt = (onset - i_s) * 1000.0 / kin.fs
                if rt < trials.ANTICIPATION_MS:
                    anticipated += 1
                else:
                    react.append(rt)
                j2 = min(onset + int(trials.DIRECTION_WINDOW_MS * kin.fs / 1000.0), i_e)
                mv = np.array([(kin.yaw[j2] - kin.yaw[onset]) * cosk, kin.pitch[j2] - kin.pitch[onset]])
                if np.hypot(*mv) > 1e-6:
                    err = math.degrees(math.acos(max(-1.0, min(1.0, float(mv @ u) / np.hypot(*mv)))))
                    direction.append(err)
                    wrong += err > 45
            if static:
                static_trials.append(trials.flick_trial(kin, bouts, {**tg, "spawn_ms": start}, clicks))
        n_k = len(killed)
        out["score"] = {
            "abates": n_k,
            "acerto": n_k / shots if shots else None,
            "abates_por_minuto": n_k / minutes,
        }
        out["summary"] = {
            "time_to_kill_ms": summary(ttk),
            "reaction_ms": summary(react),
            "direction_error_deg": summary(direction),
        }
        out["rates"] = {
            "anticipated": anticipated / n_k if n_k else None,
            "wrong_direction": wrong / len(direction) if direction else None,
            "overshoot_past_edge": None,
            "undershoot": None,
        }
        if static_trials:
            for f in ("overshoot_deg", "primary_end_error_deg", "corrections", "efficiency"):
                out["summary"][f] = summary([getattr(t, f) for t in static_trials])
            out["rates"]["overshoot_past_edge"] = float(np.mean([t.overshot_edge for t in static_trials]))
            out["rates"]["undershoot"] = float(np.mean([t.undershot for t in static_trials]))
        return out

    if inter == "track":
        tg = targets[0]
        rows = path[path[:, 1] == tg["id"]]
        trk = trials.tracking(kin, {**tg, "r": float(tg["r"])}, rows, duration) if len(rows) >= 10 else None
        live = slice(0, kin.index(duration) + 1)
        out["score"] = {
            "tempo_na_mira": float(np.mean(on[live] & held[live])),
            "mira_no_alvo": float(np.mean(on[live])),
            "disparo": float(np.mean(held[live])),
        }
        out["summary"] = {"error_deg": summary(list(best_sep[live][np.isfinite(best_sep[live])]))}
        if trk is not None:
            out["summary"]["lead_deg"] = summary(list(trk.lead_deg))
            out["summary"]["reversal_lag_ms"] = summary(trk.reversal_lags_ms)
            out["score"]["realinhamentos_perdidos"] = trk.lost_reversals
        return out

    # hold-kill (switching)
    ttk, switch = [], []
    for tg, start, end in windows():
        ttk.append(end - start)
        i_s, i_e = kin.index(start), kin.index(end)
        dmg = np.nonzero(on[i_s : i_e + 1] & held[i_s : i_e + 1] & (best_id[i_s : i_e + 1] == tg["id"]))[0]
        if len(dmg):
            switch.append(float(dmg[0]) * 1000.0 / kin.fs)
    held_n = int(np.sum(held))
    out["score"] = {
        "abates": len(killed),
        "abates_por_minuto": len(killed) / minutes,
        "aproveitamento": float(np.sum(on & held) / held_n) if held_n else None,
    }
    out["summary"] = {"time_to_kill_ms": summary(ttk), "switch_ms": summary(switch)}
    return out
