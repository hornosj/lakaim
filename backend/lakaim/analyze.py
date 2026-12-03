"""Trainer session (schema 1) → the analysis the site shows and the coach reads."""

from __future__ import annotations

import math
from collections import defaultdict

import numpy as np

from . import body, trials
from .kinematics import from_mouse
from .measures import summary, tremor
from .segments import movement_bouts, quiet_windows
from .spec_analysis import adaptive_summary, analyze_phases, analyze_spec

SUPPORTED_SCHEMA = 1
SPEC_INTERACTIONS = ("click", "track", "hold-kill")


class InvalidSession(ValueError):
    pass


def _quality(session: dict, mouse: np.ndarray) -> dict:
    client = session.get("client", {})
    dt = np.diff(mouse[:, 0]) if len(mouse) > 1 else np.array([])
    dt = dt[(dt > 0) & (dt < 50)]  # only intervals of continuous movement
    rate = float(1000.0 / np.median(dt)) if len(dt) else 0.0
    warnings = []
    if not client.get("unadjusted_movement"):
        warnings.append(
            "The browser did not provide raw mouse input: Windows acceleration may distort the measures. Use Chrome or Edge."
        )
    if client.get("input_event") != "pointerrawupdate":
        warnings.append("This browser has no pointerrawupdate: the sample rate is tied to the monitor.")
    if rate < 400:
        warnings.append(
            f"Low sample rate ({rate:.0f} Hz): smoothness and tremor are less reliable."
        )
    return {
        "input_event": client.get("input_event", "?"),
        "unadjusted_movement": bool(client.get("unadjusted_movement")),
        "sample_rate_hz": rate,
        "events": int(len(mouse)),
        "warnings": warnings,
    }


def _clean(v):
    if isinstance(v, float) and not math.isfinite(v):
        return None
    return v


def analyze(session: dict) -> dict:
    if session.get("schema") != SUPPORTED_SCHEMA:
        raise InvalidSession(f"unknown schema: {session.get('schema')!r}")
    scenario = session.get("scenario")
    spec = session.get("spec")
    if spec is not None:
        if not isinstance(spec, dict) or spec.get("interaction") not in SPEC_INTERACTIONS:
            raise InvalidSession("invalid scenario spec")
        if not (0.05 <= float(spec.get("radiusDeg", 0)) <= 10):
            raise InvalidSession("target radius out of range")
    elif scenario not in ("flick", "tracking"):
        raise InvalidSession(f"unknown scenario: {scenario!r}")
    settings = session["settings"]
    dpc = float(settings["deg_per_count"])
    if not (0 < dpc < 5):
        raise InvalidSession("deg_per_count out of range")
    duration = float(session["duration_ms"])
    mouse = np.asarray(session.get("mouse") or [], dtype=float).reshape(-1, 3)
    if len(mouse) < 10:
        raise InvalidSession("the session has almost no mouse movement")

    kin = from_mouse(mouse, dpc, duration)
    bouts = movement_bouts(kin)
    quiet = quiet_windows(kin, bouts)
    tr = tremor(kin, quiet)
    clicks = session.get("clicks") or []

    out: dict = {
        "scenario": scenario,
        # 1 = flick in a fixed rectangle (predictable); 2 = spawn drawn relative to the crosshair
        "trainer_version": int(session.get("trainer_version") or 1),
        "settings": settings,
        "quality": _quality(session, mouse),
        "tremor": None
        if tr is None
        else {
            "band_power_ratio": _clean(tr.band_power_ratio),
            "peak_freq_hz": _clean(tr.peak_freq_hz),
            "total_quiet_s": tr.total_quiet_s,
        },
    }

    def with_body(res: dict) -> dict:
        try:
            res["body"] = body.session_read(kin, bouts, session, res, tr.band_power_ratio if tr is not None else None)
        except Exception as e:  # the body read is an extra: it never breaks the analysis
            res["body"] = {"error": str(e)}
        return res

    if spec is not None and spec.get("phases"):
        # a composed scenario: each phase on its own (ADR 0016)
        phases = analyze_phases(session, kin)
        kills = sum((p.get("score") or {}).get("abates") or 0 for p in phases)
        out.update(spec=spec, scenario_name=spec.get("name"), category=spec.get("category"), phases=phases, summary={},
                   score={"abates": kills, "abates_por_minuto": kills / (duration / 60000.0), "fases": len(phases)})
        return with_body(out)
    if spec is not None:
        out.update(analyze_spec(session, kin, bouts, duration))
        out["category"] = spec.get("category")
        with_body(out)
        if spec.get("adaptive"):
            ad = adaptive_summary(spec, session.get("adaptive_trace") or [])
            out["adaptive"] = ad
            # in adaptive mode the score is the equilibrium (the hit rate stays near 70% on purpose)
            out["score"] = {
                "equilibrio": ad["equilibrium"],
                "sucesso": ad["success_rate"],
                "testes": ad["trials"],
                **{k: v for k, v in out["score"].items() if k in ("abates", "abates_por_minuto")},
            }
        return out

    if scenario == "flick":
        targets = [t for t in session["targets"] if t.get("spawn_ms") is not None]
        results = [trials.flick_trial(kin, bouts, t, clicks) for t in targets]
        killed = [r for r in results if r.killed]
        shots = sum(1 for c in clicks if c[1] == "down")
        hits = sum(1 for c in clicks if c[1] == "down" and c[2] != -1)
        fields = [
            "reaction_ms",
            "time_to_kill_ms",
            "direction_error_deg",
            "overshoot_deg",
            "primary_end_error_deg",
            "corrections",
            "efficiency",
        ]

        def summarize(rs: list[trials.FlickTrial]) -> dict:
            res = {}
            for f in fields:
                vals = [getattr(r, f) for r in rs]
                if f == "reaction_ms":
                    vals = [getattr(r, f) for r in rs if not r.anticipated]
                res[f] = summary(vals)
            return res

        bins: dict[str, list] = defaultdict(list)
        for r in killed:
            bins[trials.distance_bin(r.distance_deg)].append(r)
        order = ["perto (< 10°)", "médio (10–25°)", "longe (> 25°)"]
        out.update(
            score={
                "abates": len(killed),
                "acerto": hits / shots if shots else None,
                "abates_por_minuto": len(killed) / (duration / 60000.0),
            },
            summary=summarize(killed),
            by_distance={b: summarize(bins[b]) for b in order if bins.get(b)},
            rates={
                "overshoot_past_edge": float(np.mean([r.overshot_edge for r in killed])) if killed else None,
                "undershoot": float(np.mean([r.undershot for r in killed])) if killed else None,
                "anticipated": float(np.mean([r.anticipated for r in killed])) if killed else None,
                "wrong_direction": float(
                    np.mean([(r.direction_error_deg or 0) > 45 for r in killed if r.direction_error_deg is not None])
                )
                if killed
                else None,
            },
            trials=[trials.trial_dict(r) for r in results],
        )
    else:
        target = session["targets"][0]
        path = np.asarray(session.get("target_path") or [], dtype=float).reshape(-1, 4)
        if len(path) < 10:
            raise InvalidSession("the tracking session has no target path")
        trk = trials.tracking(kin, target, path, duration)
        out.update(
            score={
                "tempo_na_mira": trk.on_target_ratio,
                "realinhamentos_perdidos": trk.lost_reversals,
                "mudancas_de_direcao": trk.reversals,
            },
            summary={
                "error_deg": summary(list(trk.error_deg)),
                "lead_deg": summary(list(trk.lead_deg)),
                "reversal_lag_ms": summary(trk.reversal_lags_ms),
            },
        )
    return with_body(out)
