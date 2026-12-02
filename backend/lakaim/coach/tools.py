"""The coach's tools. Each one returns compact JSON with REAL numbers, taken
from the stored analyses; it is the only source of numbers the model has."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from typing import Any, Callable

from .. import names
from ..trials import distance_bin as _distance_bin
from .store import Store

log = logging.getLogger(__name__)

# the distance bins exactly as trials.distance_bin labels them (near, medium, far)
DISTANCE_BINS = [_distance_bin(5.0), _distance_bin(15.0), _distance_bin(30.0)]

# main measures per scenario (median), in the order the coach reads them
FLICK_KEYS = [
    "reaction_ms",
    "time_to_kill_ms",
    "direction_error_deg",
    "overshoot_deg",
    "primary_end_error_deg",
    "corrections",
    "efficiency",
]
TRACKING_KEYS = ["error_deg", "lead_deg", "reversal_lag_ms"]


from .. import body  # noqa: E402  (the body read: plain words for the player)


def _round(v: Any, nd: int = 3) -> Any:
    if isinstance(v, float):
        return round(v, nd)
    if isinstance(v, dict):
        return {k: _round(x, nd) for k, x in v.items()}
    if isinstance(v, list):
        return [_round(x, nd) for x in v]
    return v


def _keys(a: dict) -> list[str]:
    if a["scenario"] == "flick":
        return FLICK_KEYS
    if a["scenario"] == "tracking":
        return TRACKING_KEYS
    return list(a.get("summary", {}).keys())  # catalog scenario: whatever the analysis measured


def _headline(sid: str, a: dict) -> dict:
    med = {k: a["summary"].get(k, {}).get("median") for k in _keys(a)}
    out = {
        "session_id": sid,
        "scenario": a["scenario"],
        "scenario_name": _scenario_name(a),
        "category": a.get("category") or "diagnostico",
        "trainer_version": a.get("trainer_version") or 1,
        "score": a["score"],
        "medians": med,
    }
    if a.get("rates"):
        out["rates"] = a["rates"]
    if a.get("adaptive"):
        out["adaptive"] = _adaptive_brief(a["adaptive"])
    return _round(out)


def _scenario_name(a: dict) -> str:
    """The KovaaK's name, also for sessions saved before ADR 0010 (which stored
    the old Portuguese names, like 'Faísca Intermediário')."""
    return names.scenario_name(a.get("scenario")) or names.modernize(a.get("scenario_name") or a.get("scenario") or "")


def _adaptive_brief(ad: dict) -> dict:
    """The adaptive block without the full trace (the model does not need every test)."""
    return {k: v for k, v in ad.items() if k not in ("trace", "replay_ok")}


def list_sessions(store: Store, limit: int = 10, scenario: str | None = None) -> dict:
    rows = []
    for sid in store.session_ids():
        a = store.analysis(sid)
        if a is None or (scenario and a["scenario"] != scenario):
            continue
        rows.append(_headline(sid, a))
        if len(rows) >= limit:
            break
    return {"sessions": rows, "note": "newest to oldest; the id starts with the date YYYYMMDD-HHMMSS"}


def _drop_mean(summary: Any) -> Any:
    """The summary without the mean: the coach talks in medians (and p25/p75 when needed)."""
    if not isinstance(summary, dict):
        return summary
    return {k: ({s: x for s, x in v.items() if s != "mean"} if isinstance(v, dict) else v) for k, v in summary.items()}


def _medians_by_bin(by_distance: Any) -> Any:
    """Per distance bin, only n and the medians (it used to be the biggest chunk of
    get_session: p25, p75 and mean of every measure in every bin, which the coach does not use)."""
    if not isinstance(by_distance, dict):
        return by_distance
    out = {}
    for b, measures in by_distance.items():
        if not isinstance(measures, dict):
            out[b] = measures
            continue
        ns = [v.get("n") for v in measures.values() if isinstance(v, dict) and v.get("n") is not None]
        out[b] = {"n": max(ns) if ns else None,
                  "medians": {k: (v.get("median") if isinstance(v, dict) else v) for k, v in measures.items()}}
    return out


def get_session(store: Store, session_id: str) -> dict:
    a = store.analysis(session_id)
    if a is None:
        return {"error": f"session {session_id} does not exist"}
    keep = {
        k: a.get(k)
        for k in (
            "scenario",
            "scenario_name",
            "category",
            "spec",
            "trainer_version",
            "score",
            "summary",
            "rates",
            "by_distance",
            "quality",
            "tremor",
        )
    }
    keep["trainer_version"] = keep["trainer_version"] or 1
    # the body read in the player's words (body.py): talk with these, not with the degrees below
    keep["body_facts"] = body.facts(a.get("body"))
    keep["summary"] = _drop_mean(keep.get("summary"))
    keep["by_distance"] = _medians_by_bin(keep.get("by_distance"))
    keep["scenario_name"] = _scenario_name(a)
    if isinstance(keep.get("spec"), dict):
        keep["spec"] = {**keep["spec"], "name": keep["scenario_name"]}
    if a.get("adaptive"):
        keep["adaptive"] = _adaptive_brief(a["adaptive"])
    if a.get("phases"):
        keep["phases"] = [_phase_brief(ph) for ph in a["phases"]]
        keep["note"] = ("a composed drill: read each phase on its own (its technique, why it is there, its score and "
                        "medians); the session-level summary is empty on purpose")
    if isinstance(keep.get("spec"), dict):
        keep["spec"] = _lean_spec(keep["spec"])
    keep["settings"] = {k: a["settings"].get(k) for k in ("dpi", "game", "sens", "cm_per_360", "fov_h")}
    keep["session_id"] = session_id
    return _round(keep)


def _lean_spec(spec: dict) -> dict:
    """The spec without the spawn angle lists (hundreds of numbers the coach never needs)."""
    def lean(x: dict) -> dict:
        sp = x.get("spawn")
        return {**x, "spawn": {"kind": sp.get("kind"), "points": len(sp.get("offsets") or [])}} if isinstance(sp, dict) else x

    out = lean(spec)
    if spec.get("phases"):
        out["phases"] = [lean(p) for p in spec["phases"]]
    return out


def _phase_brief(ph: dict) -> dict:
    out = {k: ph.get(k) for k in ("phase", "name", "technique", "why", "interaction", "targets", "score", "rates", "expired")
           if ph.get(k) is not None}
    out["duration_s"] = round((ph.get("duration_ms") or 0) / 1000)
    out["summary"] = _drop_mean(ph.get("summary"))
    if ph.get("adaptive"):
        out["adaptive"] = _adaptive_brief(ph["adaptive"])
    return out


def get_trials(store: Store, session_id: str, distance_bin: str | None = None, limit: int = 40) -> dict:
    a = store.analysis(session_id)
    if a is None:
        return {"error": f"session {session_id} does not exist"}
    if a["scenario"] != "flick":
        return {"error": "only the diagnostic Flick has individual targets; for the others, use get_session"}
    trials = [t for t in a.get("trials", []) if t.get("killed")]
    if distance_bin:
        trials = [t for t in trials if _distance_bin(t["distance_deg"]) == distance_bin]
    fields = [
        "id",
        "distance_deg",
        "reaction_ms",
        "anticipated",
        "direction_error_deg",
        "overshoot_deg",
        "overshot_edge",
        "undershot",
        "corrections",
        "time_to_kill_ms",
        "misses",
    ]
    rows = [{f: t.get(f) for f in fields} for t in trials[:limit]]
    return _round({"session_id": session_id, "total": len(trials), "trials": rows}, 2)


def compare_sessions(store: Store, older_id: str, newer_id: str) -> dict:
    a, b = store.analysis(older_id), store.analysis(newer_id)
    if a is None or b is None:
        return {"error": "one of the sessions does not exist"}
    if a["scenario"] != b["scenario"]:
        return {"error": "sessions from different scenarios cannot be compared"}
    keys = _keys(b)
    delta = {}
    for k in keys:
        x = a["summary"].get(k, {}).get("median")
        y = b["summary"].get(k, {}).get("median")
        delta[k] = {"antes": x, "depois": y, "diferenca": (y - x) if x is not None and y is not None else None}
    score = {k: {"antes": a["score"].get(k), "depois": b["score"].get(k)} for k in b["score"]}
    out = {"scenario": a["scenario"], "scenario_name": _scenario_name(b), "medians": delta, "score": score}
    if a.get("adaptive") and b.get("adaptive"):
        x, y = a["adaptive"].get("equilibrium"), b["adaptive"].get("equilibrium")
        out["equilibrium"] = {
            "param": b["adaptive"]["param"],
            "antes": x,
            "depois": y,
            "variacao_pct": ((y / x - 1) * 100) if x and y else None,
        }
    return _round(out)


def list_recordings(store: Store, limit: int = 10) -> dict:
    from .. import routine as R

    out = []
    picked = R.scope_ids()
    pool = [r for r in store.recording_ids() if r in set(picked)] if picked is not None else store.recording_ids()
    for rid in pool[:limit]:
        duels = store.duels(rid)
        from .. import dossier as _dz
        from ..timeline import rec_ts as _rts

        out.append({"recording_id": rid, "title": _dz.recording_title(store, rid), "mode": _dz.recording_mode(store, rid),
                    "recorded": time.strftime("%Y-%m-%d %H:%M", time.localtime(_rts(rid))) if _rts(rid) else None,
                    "processed": duels is not None, "summary": duels["summary"] if duels else None})
    return _round({"recordings": out, "note": "Valorant matches recorded by the Lakaim recorder, newest first"})


def get_duels(store: Store, recording_id: str, limit: int = 30) -> dict:
    duels = store.duels(recording_id)
    if duels is None:
        return {"error": f"recording {recording_id} does not exist or has not been processed"}
    keep = ["t_appear_ms", "offset_yaw", "head_offset_pitch", "flick_deg", "enemy_speed_deg_s", "reaction_ms",
            "anticipated", "reach_ms", "first_shot_ms", "first_shot_on_body", "overshoot_deg", "likely_kill"]
    # in columns: the field names go once, not in every duel (half the tokens)
    rows = [[d.get(k) for k in keep] for d in duels["duels"][:limit]]
    return _round({
        "recording_id": recording_id,
        "summary": duels["summary"],
        "dropped_hud": duels.get("dropped_hud"),
        "total": len(duels["duels"]),
        "columns": keep,
        "duels": rows,
        "note": "each duel is a row, with the values in the order of 'columns'",
    }, 2)


def _technique(store: Store, recording_id: str) -> dict | None:
    """The recording's technique diagnosis (techniques.diagnose); recordings processed
    before it existed are diagnosed now from what their duels carry."""
    from .. import techniques

    duels = store.duels(recording_id)
    if duels is None:
        return None
    return duels.get("technique") or techniques.diagnose(duels["duels"], duels.get("hold"))


def _scene_ctx(store: Store, recording_id: str):
    """The scene context for this player and match: the duel numbers, the deathmatch level and
    where the difficulty starts after their last drills."""
    from .. import composer, skill

    duels = store.duels(recording_id)
    if duels is None:
        return None, None
    diag = _technique(store, recording_id) or {}
    prof = skill.profile(duels["duels"], diag.get("techniques"))
    ds = [d for d in duels["duels"] if d.get("flick_deg") is not None]
    base = composer.context(ds or duels["duels"], prof["level"]) if ds else composer.context([], prof["level"])
    res = skill.recent_results(store)
    shift = skill.start_shift(res, base.scene_ctx().start_scale)
    ctx = composer.context(ds, prof["level"], shift) if ds else base
    return ctx, {"profile": prof, "results": res, "shift": shift}


def _hand_for_generator(store: Store, duels: dict, gap_rows: list[dict], ctx) -> dict | None:
    """The body read of the match, for the generator (ADR 0020/0021): what the hand did
    wrong, the techniques that fix it, which part of the arm fails, and how far apart
    targets must be for a move to land on each part at THIS player's sensitivity."""
    import math

    from .. import handmaps

    read = duels.get("body") or {}
    cm = read.get("cm_per_360") or _player_cm360(store)
    fs = handmaps.findings(read, gap_rows)
    if not fs and not cm:
        return None
    w = handmaps._defect_weights(fs) if fs else {}
    tech: dict[str, float] = {}
    for d, x in w.items():
        for t, y in handmaps.DEFECT_TECH.get(d, {}).items():
            tech[t] = tech.get(t, 0.0) + x * y
    parts = read.get("parts") or {}
    out: dict = {
        "weakest_part": parts.get("weakest"), "main_part": parts.get("main"),
        "findings": [f["say"] for f in fs][:6],
        "techniques_for_the_hand": [t for t, _ in sorted(tech.items(), key=lambda kv: -kv[1])][:4],
        "facts": body.facts(read)[:6] if read else [],
    }
    if cm:
        dpcm = 360.0 / float(cm)
        dist_cm = ctx.scene_ctx().distance if ctx else 1500.0
        bands = {}
        for part in ("fingers", "wrist", "arm"):
            b = body.part_band(part, dpcm)
            lo, hi = b["deg"]
            side = lambda deg: round(dist_cm * math.tan(math.radians(min(deg, 80.0))) / 100, 1)  # noqa: E731
            bands[part] = {"mouse_cm": b["cm"], "deg": [lo, hi],
                           "m_sideways_at_duel_distance": [side(lo), side(hi) if hi else None]}
        out |= {"cm_per_360": round(float(cm), 1), "duel_distance_m": round(dist_cm / 100, 1), "move_bands": bands}
    out["note"] = ("which part of the arm a move lands on depends on its size in cm of mouse at this sensitivity: "
                   "to train the weakest part, spread the targets (or the gap between crosshair and target) inside "
                   "its move_band; preview_scene reports the moves of a scene in cm and the part they land on")
    return out


def get_technique_gaps(store: Store, recording_id: str) -> dict:
    """HOW the hand moved in the match's duels: a gap 0-1 per technique (worst first),
    with the numbers behind it and how to execute each one (ADR 0016)."""
    from .. import techniques

    diag = _technique(store, recording_id)
    if diag is None:
        return {"error": f"recording {recording_id} does not exist or has not been processed"}
    rows = []
    for r in diag["techniques"]:
        card = techniques.card(r["technique"])
        rows.append({"technique": r["technique"], "name": r["name"], "gap": r["gap"], "confidence": r["confidence"],
                     "evidence": [f"{e['label']}: {e['value']}{e['unit']} (good {e['good']}, poor {e['poor']}, n={e['n']})"
                                  for e in r["evidence"]],
                     "cue": card["cue"], "mistake": card["mistake"]})
    from .. import composer, skill

    from . import knowledge

    duels = store.duels(recording_id) or {}
    recent = [x for x in store.generated() if x.get("phases")]
    targets = composer.targets(diag["techniques"])
    prof = skill.profile(duels.get("duels") or [], diag["techniques"])
    # the research comes with the gaps: the agent does not have to remember to ask for it
    # (live run of 2026-11-30: drill_ideas was never called); drill_ideas gives more
    ideas = [{"id": i["id"], "what": i["what"], "trains": i["trains"], "build": i["build"], "cue": i.get("cue", "")}
             for i in knowledge.drill_ideas(targets, prof["bottleneck"], k=4)]
    ctx, extra = _scene_ctx(store, recording_id)
    difficulty = {"deathmatch_level": prof.get("deathmatch_level"), "technique_level": prof.get("technique_level"),
                  "level": prof["level"], "scene_start_scale": ctx.scene_ctx().start_scale if ctx else None,
                  "shift_from_last_drills": extra["shift"] if extra else 0.0,
                  "note": "scenes adapt bot by bot toward ~70% success (scale 0.8 = smaller/faster than the game, "
                          "1 = the real agent, 2.4 = twice as wide and slower); they START at scene_start_scale"}
    try:
        hand = _hand_for_generator(store, duels, diag["techniques"], ctx)
    except Exception:  # noqa: BLE001 - the body read is optional for the generator
        log.exception("hand read for the generator")
        hand = None
    return _round({"recording_id": recording_id, "gaps": rows, "notes": diag.get("notes", []),
                   "drill_targets": targets,
                   "hand": hand,
                   "skill": prof,
                   "difficulty": difficulty,
                   "last_results": (extra or {}).get("results", {}).get("phases", [])[:8],
                   "ideas": ideas,
                   "recent_drills": composer.recent_blocks(recent),
                   "bounds": diag.get("bounds"),
                   "note": "gap 0 = fine, 1 = the weakest; attack the top gaps with high or medium confidence. "
                           "skill = the level and the bottleneck (speed vs precision) that set the drill's style; "
                           "recent_drills = the blocks of the player's last drills (newest first): vary away from them"}, 2)


def find_maps(store: Store, recording_id: str, k: int = 8) -> dict:
    """KovaaK's maps whose technique profile covers this recording's gaps, with
    different mechanics: references for the composer's phases."""
    from .. import techniques
    from . import knowledge

    diag = _technique(store, recording_id)
    if diag is None:
        return {"error": f"recording {recording_id} does not exist or has not been processed"}
    gaps = {r["technique"]: r["gap"] for r in diag["techniques"] if r["gap"] >= 0.3 and r["confidence"] != "low"}
    if not gaps:
        return {"maps": [], "note": "no technique gap at or above 0.3 with enough confidence"}
    pool = [m for m in knowledge.raw_maps().get("maps", []) if m.get("valorant") != "low"]  # Valorant aim only
    maps = techniques.maps_for(gaps, pool, k=max(3, min(int(k), 12)))
    cm = _player_cm360(store)
    if cm:
        maps = [{**m, "at_player_sens": body.map_demand(m.get("id", ""), cm)} for m in maps]
    return _round({"gaps_used": gaps, "maps": maps}, 2)


def _map_name(ref: str | None) -> str:
    """The exact KovaaK's map name for an `inspired_by`: the model may misspell it
    ("Counterstafing"); the closest real name is kept, and an unknown one is dropped."""
    import difflib

    from . import knowledge

    if not (ref or "").strip():
        return ""
    m = knowledge.find_map(ref)
    if m:
        return m["name"].strip()
    names = [x["name"].strip() for x in knowledge.raw_maps().get("maps", [])]
    close = difflib.get_close_matches(ref.strip(), names, n=1, cutoff=0.85)
    return close[0] if close else ""


def compose_scenario(store: Store, recording_id: str, phases: list, name: str = "", blurb: str = "") -> dict:
    """The GENERATOR AGENT's tool: builds the 3-phase drill from the chosen blocks; the
    numbers come from the duels (composer.py). On a bad plan it says what to change."""
    from .. import composer

    duels = store.duels(recording_id)
    if duels is None:
        return {"error": f"recording {recording_id} does not exist or has not been processed"}
    recent = [s for s in reversed(store.generated()) if s.get("phases")]
    phases = [dict(ph, inspired_by=_map_name(ph.get("inspired_by"))) for ph in phases]
    try:
        from .. import skill

        diag = _technique(store, recording_id) or {}
        level = skill.profile(duels["duels"], diag.get("techniques"))["level"]
        _, extra = _scene_ctx(store, recording_id)
        spec = composer.compose(duels["duels"], {"name": name, "blurb": blurb, "phases": phases}, recent=recent,
                                recording_ids=[recording_id], gaps=diag.get("techniques"), level=level,
                                start_shift=(extra or {}).get("shift", 0.0), require_drawing=True)
    except composer.PlanError as e:
        return {"error": f"plan rejected: {e}"}
    problems = composer.validate(spec)
    if problems:
        return {"error": "the scenario failed validation: " + "; ".join(problems)}
    # the agents wear the enemy highlight the player plays with in Valorant
    outline = {"red": "#ff3b3b", "yellow": "#f2e94e", "purple": "#b44dff"}.get(
        str((duels.get("quality") or {}).get("enemy_color") or "red").lower(), "#ff3b3b")
    for ph in spec["phases"]:
        if ph.get("scene"):
            ph["scene"]["outline"] = outline
    store.save_generated(spec)
    return _round({
        "created": {"id": spec["id"], "name": spec["name"], "focus": spec["source"]["focus"]},
        "scenario_id": spec["id"],
        "phases": [{"name": p["name"], "block": p["block"], "technique": p["technique"], "seconds": p["durationMs"] // 1000,
                    "radius_deg": p["radiusDeg"], "motion": p["motion"]["kind"],
                    **({"bots": p["targets"], "scene": True, "start_scale": (p.get("adaptive") or {}).get("start"),
                        "expected_success": (p.get("estimate") or {}).get("at_start")} if p.get("scene") else {}),
                    **({"lifetime_ms": p["lifetimeMs"]} if p.get("lifetimeMs") else {})} for p in spec["phases"]],
        "rules": spec["source"]["rules"],
        "note": "the scenario already shows up for the player under Scenarios -> Made for you",
    })


def drill_ideas(store: Store, techniques: list | None = None, bottleneck: str | None = None, k: int = 6) -> dict:
    """The GENERATOR AGENT's tool: drill archetypes from the research (docs/research/), each
    with what it trains and HOW to build it here (a block id or a scene description)."""
    from . import knowledge

    return {"ideas": knowledge.drill_ideas(techniques or [], bottleneck, k=max(2, min(int(k), 10))),
            "principles": knowledge.DRILL_PRINCIPLES}


def propose_layouts(store: Store, recording_id: str, style: str, n: int = 3) -> dict:
    """The GENERATOR AGENT's tool: n different procedurally drawn plans in a style, at this
    player's duel distance, each with its top view: drafts to edit, not to copy."""
    from .. import scenes

    ctx, _ = _scene_ctx(store, recording_id)
    if ctx is None:
        return {"error": f"recording {recording_id} does not exist or has not been processed"}
    if style not in scenes.STYLES:
        return {"error": f"style must be one of {', '.join(scenes.STYLES)}"}
    return {"drafts": scenes.propose(style, ctx.scene_ctx(), n=max(1, min(int(n), 4))),
            "note": "edit them: move, resize, add or remove structures and openings, change the groups and where "
                    "they come from; then preview_scene"}


def preview_scene(store: Store, recording_id: str, scene: dict) -> dict:
    """The GENERATOR AGENT's tool: validates a scene and shows it (top view, what each group
    exposes, the expected success of simulated players) before composing."""
    from .. import scenes

    ctx, _ = _scene_ctx(store, recording_id)
    if ctx is None:
        return {"error": f"recording {recording_id} does not exist or has not been processed"}
    try:
        out = scenes.preview(scene, ctx.scene_ctx())
    except scenes.SceneError as e:
        return {"ok": False, "problems": [str(e)]}
    if out.get("ok"):
        b = scenes.compile_scene(scene, ctx.scene_ctx())
        bad = scenes.playable(b)
        if bad:
            out["ok"] = False
            out["problems"] = bad
        cm = _player_cm360(store)
        if cm:
            out["moves_at_player_sens"] = _scene_moves(out.get("groups") or [], 360.0 / cm)
    return _round(out, 2)


def _scene_moves(groups: list[dict], dpcm: float) -> dict:
    """How big the moves of a previewed scene are in cm of mouse at this sensitivity, and the
    part of the arm they land on: from the crosshair to each group, and between groups."""
    centres = [(sum(g["yaw_deg"]) / 2, sum(g["pitch_deg"]) / 2) for g in groups if g.get("yaw_deg")]
    to_group = [{"group": g["group"], "cm": round(max(abs(g["yaw_deg"][0]), abs(g["yaw_deg"][1])) / dpcm, 1)}
                for g in groups if g.get("yaw_deg")]
    for x in to_group:
        x["part"] = body.part_of(x["cm"])
    between = [round(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5 / dpcm, 1)
               for i, a in enumerate(centres) for b in centres[i + 1:]]
    return {"crosshair_to_group": to_group,
            "between_groups_cm": between, "between_groups_part": [body.part_of(c) for c in between]}


def create_scenario(store: Store, recording_id: str, focus: str = "todos", name: str | None = None) -> dict:
    """The GENERATOR AGENT's tool: creates the scenario with the chosen focus."""
    from .. import generator

    duels = store.duels(recording_id)
    if duels is None:
        return {"error": f"recording {recording_id} does not exist or has not been processed"}
    try:
        spec = generator.generate(
            duels["duels"],
            focus=focus,
            scores={
                "faisca_equilibrium": store.faisca_equilibrium(),
                "first_shot_on_body_rate": duels["summary"].get("first_shot_on_body_rate"),
            },
            name=name,
            recording_ids=[recording_id],
        )
    except ValueError as e:
        return {"error": str(e)}
    problems = generator.validate(spec)
    if problems:
        return {"error": "the scenario failed validation: " + "; ".join(problems)}
    store.save_generated(spec)
    return _round({
        "created": {"id": spec["id"], "name": spec["name"], "focus": focus},
        "scenario_id": spec["id"],
        "name": spec["name"],
        "rules": spec["source"]["rules"],
        "head_radius_deg": spec["radiusDeg"],
        "start_radius_deg": spec["adaptive"]["start"],
        "motion": spec["motion"],
        "note": "the scenario already shows up for the player under Scenarios → Made for you",
    })



def generate_scenario(store: Store, recording_id: str, request: str = "", client=None) -> dict:
    """The ANALYSIS COACH's tool: delegates the generation to the generator agent
    (another model, llm.GEN_MODEL), which reads the duels, picks the focus, creates and explains."""
    from . import agent

    from .. import routine as R

    if store.duels(recording_id) is None:
        return {"error": f"recording {recording_id} does not exist or has not been processed"}
    picked = R.scope_ids()
    if picked is not None and recording_id not in picked:
        return {"error": f"the player picked other recordings for this routine: use one of {', '.join(picked)}"}
    res = agent.generate_map(store, recording_id, request, client=client)
    if res.spec is None:
        return {"error": "the generator did not create the scenario", "gerador": res.text}
    return {"cenario": res.spec, "explicacao_do_gerador": res.text, "modelo": res.model,
            "note": "relay the explanation to the player in your own words; the scenario is already under Scenarios → Made for you"}

def _player_cm360(store: Store) -> float | None:
    """The player's sensitivity (cm per 360) from their latest session or recording with a known DPI."""
    for sid in store.session_ids()[:15]:
        a = store.analysis(sid) or {}
        cm = (a.get("body") or {}).get("cm_per_360")
        if cm:
            return float(cm)
    for rid in store.recording_ids()[:5]:
        d = store.duels(rid) or {}
        cm = (d.get("body") or {}).get("cm_per_360")
        if cm:
            return float(cm)
    return None


def get_body_read(store: Store, session_id: str | None = None, recording_id: str | None = None) -> dict:
    """What the HAND did, in the player's words: which part of the arm made the moves
    and where the aim broke (by the move's size on the pad at their sensitivity),
    reaction, tension hints, how they click, how they follow a target."""
    if recording_id:
        d = store.duels(recording_id)
        if d is None:
            return {"error": f"recording {recording_id} does not exist or has not been processed"}
        read = d.get("body")
        if not read:
            return {"recording_id": recording_id, "facts": [],
                    "note": "this recording was processed before the body read existed: reprocess it to get one"}
        src = {"recording_id": recording_id}
    else:
        sid = session_id or (store.session_ids() or [None])[0]
        a = store.analysis(sid) if sid else None
        if a is None:
            return {"error": f"session {session_id} does not exist"}
        read = a.get("body")
        if not read:
            return {"session_id": sid, "facts": [], "note": "this session was analyzed before the body read existed"}
        src = {"session_id": sid}
    compact = {
        "cm_per_360": read.get("cm_per_360"),
        "main_part": (read.get("parts") or {}).get("main"),
        "weakest_part": (read.get("parts") or {}).get("weakest"),
        "flick_habit": (read.get("flicks") or {}).get("habit"),
        "reaction_band": (read.get("reaction") or {}).get("band"),
        "tension_level": (read.get("tension") or {}).get("level"),
        "tension_signs": [x["sign"] for x in (read.get("tension") or {}).get("signs", [])],
        "loose_click": bool((read.get("tension") or {}).get("loose_click")),
        "tracking": (read.get("tracking") or {}).get("pattern"),
    }
    return _round({**src, "facts": body.facts(read), "read": compact,
                   "note": "Talk with these facts (centimetres, counts, seconds), never with degrees. Body parts come "
                           "from the size of each move on the pad at this sensitivity; tension signs are hints to "
                           "confirm with the player, not a measurement. Tips: search_knowledge with "
                           "kind='metodo' and the topic (tension, body part, reaction, prediction, clicking)."}, 2)


def maps_for_my_hand(store: Store, session_id: str | None = None, recording_id: str | None = None, k: int = 5,
                     all_matches: bool = False) -> dict:
    """The maps that train what THIS hand did wrong: each finding of the body read
    (and of a match's technique gaps) points to the technique that fixes it; maps
    are ranked by how much they train that technique (their technique profile, with
    a small share of the simulated "what it costs here" profile) and by whether their
    typical move, at the player's sensitivity, falls on the part of the arm that fails."""
    from .. import handmaps

    gaps = None
    if all_matches:
        from .. import dossier

        from .. import routine as R

        dz = dossier.build(store, ids=R.scope_ids())
        if not dz["matches"]:
            return {"error": "no processed match yet"}
        read, gaps = dz["hand"], dossier.gaps_for_handmaps(dz)
        src = {"all_matches": dz["matches"]}
    elif recording_id:
        d = store.duels(recording_id)
        if d is None:
            return {"error": f"recording {recording_id} does not exist or has not been processed"}
        read = d.get("body")
        diag = d.get("technique") or {}
        gaps = diag.get("techniques")
        src = {"recording_id": recording_id}
    else:
        sid = session_id or (store.session_ids() or [None])[0]
        a = store.analysis(sid) if sid else None
        if a is None:
            return {"error": f"session {session_id} does not exist"}
        read = a.get("body")
        src = {"session_id": sid}
    fs = handmaps.findings(read, gaps)
    if not fs:
        return {**src, "findings": [], "maps": [],
                "note": "nothing in this read points to a defect: praise what works, or train the path's weakest skill"}
    maps = handmaps.rank(fs, (read or {}).get("cm_per_360"), ((read or {}).get("parts") or {}).get("weakest"),
                         k=max(1, min(int(k), 8)))
    return _round({**src, "findings": [{"finding": f["finding"], "say": f["say"]} for f in fs], "maps": maps,
                   "note": "These maps train the technique behind the player's specific errors, with moves on the part "
                           "of the arm that fails at their sens. Quote the map by its exact name, say in plain words what "
                           "it trains, what error it fixes and why it fits their hand; pick one or two, not the list."}, 1)


def get_progress(store: Store) -> dict:
    """The gamification scoreboard (game.py): energy of the 9 skills, Lakaim
    Score, streak, daily goal, fatigue, progress over the week and the path."""
    from .. import game

    recs = game.records_from_store(store)
    prof = game.load_profile(store.root)
    p = game.progress(recs, prof, generated=store.generated())
    t = game.trail(recs, game.energies(recs, prof))
    return {
        "score": p["score"], "rank": (p["rank"] or {}).get("name"), "provisional_ruler": p["provisional"],
        "skills": {s["family"]: {"kovaaks": names.FAMILY.get(s["family"]), "name": s["name"], "energy": s["energy"],
                                 "rank": (s["rank"] or {}).get("name")}
                   for s in p["skills"]},
        "placement": p["placement"], "first_score": p["first_score"], "week": p["week"],
        "streak_days": p["streak"]["days"], "daily_goal": p["daily_goal"], "fatigue": p["fatigue"],
        "suggested_order": t["suggested"],
        "suggested_order_names": [names.FAMILY.get(f, f) for f in t["suggested"]],
        "units": [{k: u[k] for k in ("family", "tier", "lessons_done", "prova_ready", "crowns", "plays")}
                  for u in t["units"]],
        "generated_maps": [{k: c[k] for k in ("id", "stars", "plays", "head_deg", "best_equilibrium")}
                           for c in p["collection"]],
        "achievements_unlocked": [a["name"] for a in p["achievements"] if a["unlocked"]],
    }


def read_memory(store: Store) -> dict:
    # old notes may carry the Portuguese names from before ADR 0010 (Faísca, Grade…)
    return {"notes": [{**n, "text": names.modernize(n.get("text", ""))} if isinstance(n, dict) else n
                      for n in store.notes()]}


def remember(store: Store, note: str) -> dict:
    note = (note or "").strip()
    if not note:
        return {"error": "empty note"}
    if len(note) > 600:
        return {"error": "note too long (max. 600 characters): keep only the essentials"}
    return {"saved": store.add_note(note)}



VARIANT_LIMITS = {"radius_scale": (0.5, 1.6), "speed_scale": (0.5, 1.6), "targets": (1, 6), "duration_s": (30, 120)}


def create_map_variant(store: Store, map: str, name: str | None = None, radius_scale: float = 1.0,
                       speed_scale: float = 1.0, targets: int | None = None, duration_s: int = 60,
                       why: str = "") -> dict:
    """A tuned version of a KovaaK's map from the playlists (target, speed, count,
    duration). It stores the RECIPE; the site builds the scenario from the map
    (web/src/trainer/kvkMaps.ts), the same way it builds the original map."""
    from . import knowledge

    m = knowledge.find_map(map)
    if m is None:
        return {"error": f"map not found: {map!r}. Use the exact name (kovaaks_name) that came from search_knowledge."}
    vals = {"radius_scale": float(radius_scale), "speed_scale": float(speed_scale),
            "targets": None if targets in (None, 0) else int(targets), "duration_s": int(duration_s)}
    problems = [f"{k} out of range {lo}–{hi}: {vals[k]}" for k, (lo, hi) in VARIANT_LIMITS.items()
                if vals[k] is not None and not (lo <= vals[k] <= hi)]
    if m["category"] == "Tracking" and vals["targets"] not in (None, 1):
        problems.append("tracking runs with one target only on the Lakaim engine")
    if problems:
        return {"error": "variant rejected: " + "; ".join(problems)}
    if vals == {"radius_scale": 1.0, "speed_scale": 1.0, "targets": None, "duration_s": 60}:
        return {"error": "the variant changes nothing: the original map already runs in the Maps tab"}
    digest = hashlib.sha1(json.dumps([m["id"], vals], sort_keys=True).encode()).hexdigest()[:8]
    vid = f"v{digest}"
    known = next((v for v in store.variants() if v["id"] == vid), None)
    item = known or {
        "id": vid,
        "map_id": m["id"],
        "name": (name or "").strip()[:60] or f"{m['name']} · tuned",
        **vals,
        "why": (why or "").strip()[:200],
        "created_at": time.strftime("%Y-%m-%d %H:%M"),
    }
    if not known:
        store.add_variant(item)
    return {
        "created": item,
        "base": {"name": m["name"], "subcategory": m["subcategory"], "difficulty": m["difficulty"],
                 "target": m.get("target")},
        "note": "the variant already shows up for the player under Maps → Made by your coach, with the Play here button"
        + (" (it already existed, nothing changed)" if known else ""),
    }


def search_knowledge(store: Store, query: str = "", kind: str | None = None, family: str | None = None,
                     measure: str | None = None, weakness: str | None = None, limit: int = 4) -> dict:
    """The curated cards (which scenario fixes which weakness, how to run the drill)
    and the KovaaK's maps from the player's playlists. It does not depend on the
    player (`store` is only there for the common signature)."""
    from . import knowledge

    res = knowledge.search(query, kind=kind, family=family, measure=measure, weakness=weakness, limit=limit)
    cm = _player_cm360(store)
    if cm:
        cards = []
        for c in res.get("cards", []):
            if c.get("kind") == "mapa":
                dem = body.map_demand(c["id"], cm)
                if dem:
                    c = {**c, "at_player_sens": dem}
            cards.append(c)
        res = {**res, "cards": cards}
    return res

# --------------------------------------------------------------- schemas


def _schema(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


TOOLS: list[dict] = [
    {
        "name": "list_sessions",
        "description": "Lists the player's sessions, newest to oldest, with score, medians and rates. "
        "Use it to see the history and find the previous session of the same scenario.",
        "input_schema": _schema(
            {
                "limit": {"type": "integer", "description": "how many sessions (1 to 30)"},
                "scenario": {
                    "type": "string",
                    "description": "scenario id: 'flick', 'tracking' or '<family>-<tier>' (e.g. 'grade-novato')",
                },
            },
            [],
        ),
    },
    {
        "name": "get_session",
        "description": "All the aggregated measures of ONE session: score, summary (median, p25, p75, n), rates, "
        "medians by target distance, capture quality and the sensitivity used.",
        "input_schema": _schema({"session_id": {"type": "string"}}, ["session_id"]),
    },
    {
        "name": "get_trials",
        "description": "The individual targets of a flick session (the killed ones), to see patterns the median "
        "hides. Can filter by distance bin (near, medium, far).",
        "input_schema": _schema(
            {
                "session_id": {"type": "string"},
                "distance_bin": {"type": "string", "enum": DISTANCE_BINS},
                "limit": {"type": "integer"},
            },
            ["session_id"],
        ),
    },
    {
        "name": "compare_sessions",
        "description": "Compares the medians and the score of two sessions of the same scenario (antes = before, depois = after, diferenca = difference).",
        "input_schema": _schema(
            {"older_id": {"type": "string"}, "newer_id": {"type": "string"}}, ["older_id", "newer_id"]
        ),
    },
    {
        "name": "list_recordings",
        "description": "Lists the Valorant matches recorded by the Lakaim recorder, with the duel summary "
        "(reaction, flick, head height relative to the crosshair, first shot on the body, overshoot, enemy speed).",
        "input_schema": _schema({"limit": {"type": "integer"}}, []),
    },
    {
        "name": "get_duels",
        "description": "The duels of a recorded match, one per row: where the enemy appeared relative to the crosshair, "
        "how long the crosshair took to reach the head, the first shot, overshoot and whether it likely killed.",
        "input_schema": _schema(
            {"recording_id": {"type": "string"}, "limit": {"type": "integer"}}, ["recording_id"]
        ),
    },
    {
        "name": "generate_scenario",
        "description": "Generates a training scenario from a recorded match and publishes it for the player. The map "
        "generator agent does the generating: it reads the duels, picks the focus from the numbers and returns the "
        "scenario and the explanation. Pass the recording and, if the player asked for something specific, their request.",
        "input_schema": _schema(
            {
                "recording_id": {"type": "string"},
                "request": {"type": "string", "description": "what the player asked for, in their own words (optional)"},
            },
            ["recording_id"],
        ),
    },
]

# The GENERATOR AGENT's tool (not in the analysis coach's list)
CREATE_SCHEMA: dict = {
        "name": "create_scenario",
        "description": "Generates a training scenario from the duels of a match and publishes it for the player. "
        "Targets spawn at the duel angles, with the measured enemy movement, and the size adapts down "
        "to the real head. Pick the FOCUS from the duel numbers: 'lentos' (slow: the crosshair takes too long to get there), "
        "'primeiro_tiro' (first shot off the body), 'overshoot' (goes past the head) or 'todos' (all).",
        "input_schema": _schema(
            {
                "recording_id": {"type": "string"},
                "focus": {"type": "string", "enum": ["todos", "lentos", "primeiro_tiro", "overshoot"]},
                "name": {"type": "string", "description": "short scenario name (optional)"},
            },
            ["recording_id", "focus"],
        ),
}

TOOLS += [
    {
        "name": "get_progress",
        "description": "The player's gamification progress: energy (100–1200, Voltaic scale) of each "
        "of the 9 skills, Lakaim Score, whether the assessment is complete, streak, daily goal, the day's "
        "fatigue, Score progress over the week, the suggested path order and the stars of the generated maps.",
        "input_schema": _schema({}, []),
    },
    {
        "name": "search_knowledge",
        "description": "Searches the curated knowledge cards (with source and date): what each Lakaim scenario "
        "trains and its KovaaK's equivalents, which scenario fixes each weakness (with the hand cue and the "
        "measure to check) and how to run the training (moving up a tier, plateau, rest, sensitivity). "
        "Check it BEFORE prescribing a scenario. Search for the weakness the numbers show (e.g. "
        "'overshoot on far targets', 'realign delay') or filter by measure/family. It says HOW to train; "
        "it is never a source of player numbers.",
        "input_schema": _schema(
            {
                "query": {"type": "string", "description": "the weakness, the question or the term (can be the community term)"},
                "kind": {"type": "string", "enum": ["cenario", "fraqueza", "metodo", "mapa"],
                         "description": "'cenario' = scenario, 'fraqueza' = weakness, 'metodo' = method, 'mapa' = the KovaaK's maps from the player's playlists (left out of the default search)"},
                "weakness": {"type": "string", "description": "weakness id (e.g. 'overshoot', 'realinhar', 'troca-lenta'): returns its card and the KovaaK's maps that address it"},
                "family": {"type": "string", "description": "catalog family (e.g. 'grade', 'vespa'), 'flick', 'tracking' or 'gerado' (generated)"},
                "measure": {"type": "string", "description": "exact measure name (e.g. 'overshoot_deg', 'reversal_lag_ms', 'switch_ms')"},
                "limit": {"type": "integer", "description": "how many cards (1 to 6, default 4)"},
            },
            [],
        ),
    },
    {
        "name": "create_map_variant",
        "description": "Creates a tuned version of a KovaaK's map from the player's playlists, which they play on the "
        "site (Maps tab → Made by your coach). Use it when the right map for the weakness exists but its level does not "
        "fit: bigger or smaller target, slower or faster, fewer or more targets, shorter session. The map "
        "comes from search_knowledge (kovaaks_name). Tune it from the player's numbers, not by guessing: say why in "
        "'why'. Scales: 1 = as the map is; 0.8 = 20% smaller/slower.",
        "input_schema": _schema(
            {
                "map": {"type": "string", "description": "the exact map name (kovaaks_name) or the id 'mapa:<slug>'"},
                "name": {"type": "string", "description": "short variant name (up to 60 characters)"},
                "radius_scale": {"type": "number", "description": "target size, 0.5 to 1.6 (default 1)"},
                "speed_scale": {"type": "number", "description": "target speed, 0.5 to 1.6 (default 1)"},
                "targets": {"type": "integer", "description": "targets at the same time, 1 to 6 (tracking: only 1)"},
                "duration_s": {"type": "integer", "description": "duration in seconds, 30 to 120 (default 60)"},
                "why": {"type": "string", "description": "the reason, in one sentence, with the number that led to the tuning"},
            },
            ["map", "why"],
        ),
    },
    {
        "name": "read_memory",
        "description": "Reads the durable notes you saved about this player in previous conversations.",
        "input_schema": _schema({}, []),
    },
    {
        "name": "remember",
        "description": "Saves a durable note about the player (stable pattern, goal, preference, what "
        "was prescribed). Only what matters for future sessions; no numbers that are already in the analyses.",
        "input_schema": _schema({"note": {"type": "string"}}, ["note"]),
    },
]

HANDMAPS_SCHEMA: dict = {
    "name": "maps_for_my_hand",
    "description": "The KovaaK's maps (playable on the site) that train what THIS player's hand did wrong, for a "
    "session (session_id, default the latest) or a match (recording_id). Each finding of the body read points to a "
    "defect (going past the target, trailing a moving target, hesitating to click, shaky stops...) and to the "
    "technique that fixes it; maps come ranked by how much they train that technique and whether their moves, at the "
    "player's sensitivity, fall on the part of the arm that fails. Use it to pick the map to prescribe, instead of a "
    "map that only looks like the game.",
    "input_schema": _schema({"session_id": {"type": "string"}, "recording_id": {"type": "string"},
                             "all_matches": {"type": "boolean", "description": "read every recorded match together "
                                             "(the dossier) instead of one session or match"},
                             "k": {"type": "integer", "description": "how many maps (1 to 8, default 5)"}}, []),
}
TOOLS.append(HANDMAPS_SCHEMA)

BODY_SCHEMA: dict = {
    "name": "get_body_read",
    "description": "What the player's HAND did, in plain words: which part of the arm made the moves (fingers, wrist "
    "or arm, from each move's size on the mousepad at their sensitivity) and where the aim broke, reaction time, "
    "tension hints (shaky stops, moves in steps, tremor, a click that pushes the mouse), how they click (sliding, "
    "hesitating, before reaching the head) and how they follow a target. For a trainer session (session_id, default "
    "the latest) or a recorded match (recording_id). Use these facts to talk to the player.",
    "input_schema": _schema({"session_id": {"type": "string"}, "recording_id": {"type": "string"}}, []),
}
TOOLS.append(BODY_SCHEMA)

GAPS_SCHEMA: dict = {
    "name": "get_technique_gaps",
    "description": "HOW the player's hand moved in a recorded match: a gap 0-1 per aim technique (reaction, flick start, "
    "braking, committing, micro-adjustment, shot timing, vertical control, crosshair placement, following a strafe, "
    "grip), worst first, with the numbers behind each one, the confidence and how to execute it (the cue).",
    "input_schema": _schema({"recording_id": {"type": "string"}}, ["recording_id"]),
}
TOOLS.append(GAPS_SCHEMA)

FIND_MAPS_SCHEMA: dict = {
    "name": "find_maps",
    "description": "KovaaK's maps from the player's playlists whose technique profile covers this recording's gaps, "
    "picked to have DIFFERENT mechanics. Use them as references: each phase may borrow one map's mechanic (inspired_by).",
    "input_schema": _schema({"recording_id": {"type": "string"},
                             "k": {"type": "integer", "description": "how many (3-12, default 8)"}}, ["recording_id"]),
}

STRUCTURE_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "id": {"type": "string"},
        "type": {"type": "string", "enum": ["wall", "crate", "pillar", "platform"]},
        "axis": {"type": "string", "enum": ["x", "z"], "description": "wall: x faces you (default), z is a side wall"},
        "x": {"type": "number", "description": "centre, metres (+ right)"},
        "z": {"type": "number", "description": "front face, metres in front of you (side wall: where it starts)"},
        "w": {"type": "number"}, "h": {"type": "number"}, "d": {"type": "number"},
        "openings": {"type": "array", "items": {
            "type": "object", "properties": {"x": {"type": "number", "description": "centre relative to the wall's centre"},
                                             "y": {"type": "number", "description": "bottom height"},
                                             "w": {"type": "number"}, "h": {"type": "number"}},
            "required": ["x", "y", "w", "h"], "additionalProperties": False}},
    },
    "required": ["id", "type", "x", "z"],
    "additionalProperties": False,
}
GROUP_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "model": {"type": "string", "enum": ["agent", "head", "ball"]},
        "behavior": {"type": "string", "enum": ["still", "adad", "wide_swing", "run_through", "jiggle", "crouch_spam",
                                                "strafe_jump", "bounce", "approach"]},
        "count": {"type": "integer", "description": "at once (all groups together: 1-6)"},
        "from": {"type": "object", "description": "one of: {edge: id, side: left|right}, {behind: id}, "
                 "{opening: wall id, index?: i}, {on: platform id}, {area: [x0, x1, z0, z1]}",
                 "properties": {"edge": {"type": "string"}, "side": {"type": "string", "enum": ["left", "right"]},
                                "behind": {"type": "string"}, "opening": {"type": "string"},
                                "index": {"type": "integer"}, "on": {"type": "string"},
                                "area": {"type": "array", "items": {"type": "number"}}},
                 "additionalProperties": False},
    },
    "required": ["behavior", "from"],
    "additionalProperties": False,
}
SCENE_PROPS: dict = {
    "structures": {"type": "array", "items": STRUCTURE_SCHEMA, "description": "your drawing (metres)"},
    "groups": {"type": "array", "items": GROUP_SCHEMA, "description": "who is there and where they come from (1-4)"},
    "layout": {"type": "string", "enum": ["open", "doorway", "cover_edge", "windows", "boxes", "pillars", "heights",
                                          "arena", "corridor"],
               "description": "shortcut instead of drawing: a generated plan in this style (then behavior/model/bots)"},
    "model": {"type": "string", "enum": ["agent", "head", "ball"], "description": "default agent (a Valorant-like humanoid)"},
    "behavior": {"type": "string", "enum": ["still", "adad", "wide_swing", "run_through", "jiggle", "crouch_spam",
                                            "strafe_jump", "bounce", "approach"]},
    "bots": {"type": "integer", "description": "at once, 1-6 (tracking: 1-2)"},
    "interaction": {"type": "string", "enum": ["click", "track"]},
    "scoring": {"type": "string", "enum": ["kills", "accuracy"]},
    "headshot_only": {"type": "boolean"},
    "lifetime_ms": {"type": "integer", "description": "400-4000: each bot vanishes (time pressure)"},
    "distance_m": {"type": "number", "description": "4-45; omit to use the player's duel distance"},
    "speed_scale": {"type": "number", "description": "0.5-1.5; usually omit (the difficulty adapts)"},
    "size_scale": {"type": "number", "description": "0.6-2.5, multiplies the bots' width; usually omit (the difficulty adapts)"},
}

DRILL_IDEAS_SCHEMA: dict = {
    "name": "drill_ideas",
    "description": "Drill archetypes distilled from aim-training research and real scenarios (Pokeball Frenzy, wide "
    "swings, jiggle peeks, window pops, distance ladders, ...): what each trains, for which bottleneck, and how to build "
    "it here (a block, or a scene description for compose_scenario). Call it before composing to pick a varied surface "
    "for the player's gaps.",
    "input_schema": _schema({
        "techniques": {"type": "array", "items": {"type": "string"}, "description": "the drill targets, worst first"},
        "bottleneck": {"type": "string", "enum": ["speed", "precision", "both", "balanced"]},
        "k": {"type": "integer", "description": "how many (2-10, default 6)"},
    }, []),
}

PROPOSE_SCHEMA: dict = {
    "name": "propose_layouts",
    "description": "Draws 1-4 DIFFERENT plans in a style (facade with windows, a yard of crates, a street with gaps, "
    "pillars, platforms, a corridor, ...) at this player's duel distance, each with an ASCII top view. Drafts for you "
    "to edit into your own drawing.",
    "input_schema": _schema({"recording_id": {"type": "string"},
                             "style": {"type": "string", "enum": ["open", "doorway", "cover_edge", "windows", "boxes",
                                                                  "pillars", "heights", "arena", "corridor"]},
                             "n": {"type": "integer"}}, ["recording_id", "style"]),
}

PREVIEW_SCHEMA: dict = {
    "name": "preview_scene",
    "description": "Checks a scene you drew and shows it: problems to fix, or the top view, each group's distance, "
    "angles, head size, speed, how much of the time its head is visible, and the expected success of simulated "
    "beginner/average/good players at the start, the easiest and the hardest end of the adaptive difficulty.",
    "input_schema": _schema({"recording_id": {"type": "string"},
                             "scene": _schema(SCENE_PROPS, [])}, ["recording_id", "scene"]),
}

COMPOSE_SCHEMA: dict = {
    "name": "compose_scenario",
    "description": "Builds and publishes a drill of 1 to 3 phases (at most 60 s) for the player's technique gaps. You "
    "choose how many phases the data calls for and, per phase, a BLOCK (see the system prompt), the technique it attacks, "
    "why (the player's number) and the KovaaK's map that inspired it; the numbers (size, speed, timing, angles) come from "
    "the match. With more than one phase, the last must be a transfer block. If the plan is rejected, the error says "
    "what to change: fix it and call again.",
    "input_schema": _schema(
        {
            "recording_id": {"type": "string"},
            "name": {"type": "string", "description": "short drill name (up to 60 characters)"},
            "blurb": {"type": "string", "description": "one sentence: what the drill does for this player"},
            "phases": {
                "type": "array",
                "minItems": 1,
                "maxItems": 3,
                "items": _schema(
                    {
                        "block": {"type": "string", "description": "a block id; omit it when you describe a scene"},
                        "scene": _schema(SCENE_PROPS, []) | {
                            "description": "instead of a block: your own scene — a drawn plan {structures, groups, ...} "
                            "(preferred) or a style shortcut {layout, behavior, model, bots}"},
                        "name": {"type": "string", "description": "a short name for a scene phase (optional)"},
                        "technique": {"type": "string"},
                        "why": {"type": "string", "description": "the player's number that led to this phase, one sentence"},
                        "inspired_by": {"type": "string", "description": "exact name of the KovaaK's map from find_maps (optional)"},
                        "seconds": {"type": "integer", "description": "1 phase: 30-60; 2 phases: 15-45 each; 3 phases: 10-30 each; at most 60 in total"},
                    },
                    ["technique", "why", "seconds"],
                ),
            },
        },
        ["recording_id", "name", "phases"],
    ),
}

# the map generator agent: reads matches and creates the scenario (composed, or the single-phase one)
GEN_TOOLS: list[dict] = [t for t in TOOLS if t["name"] in ("list_recordings", "get_duels", "get_technique_gaps", "get_body_read", "maps_for_my_hand")] + [
    FIND_MAPS_SCHEMA, DRILL_IDEAS_SCHEMA, PROPOSE_SCHEMA, PREVIEW_SCHEMA, COMPOSE_SCHEMA, CREATE_SCHEMA]

def get_player_dossier(store: Store, mode: str | None = None) -> dict:
    """Every recorded match read together (dossier.py, ADR 0022)."""
    from .. import dossier

    from .. import routine as R

    d = dossier.build(store, mode if mode in dossier.MODES else None, ids=R.scope_ids())
    if d["hand"]:
        d["hand_facts"] = body.facts(d["hand"])
    return _round(d, 2)


def save_routine(store: Store, routine: dict) -> dict:
    """The ROUTINE AGENT's tool: checks the routine and keeps it for the player."""
    from .. import dossier
    from .. import routine as R

    sc = R.SCOPE.get() or {}
    try:
        clean = R.check(store, routine, sc.get("variant") or "mixed")
    except R.RoutineError as e:
        return {"error": f"routine rejected: {e}"}
    d = dossier.build(store, ids=sc.get("ids"))
    item = R.save(store, clean, {"matches": d["matches"], "duels": d["duels"], "modes": d["modes"],
                                 "recordings": [r["id"] for r in d["recordings"]]})
    return {"saved": {"id": item["id"], "days": len(item["days"])},
            "note": "the routine is on the player's Routine tab; now write the explanation"}


DOSSIER_SCHEMA: dict = {
    "name": "get_player_dossier",
    "description": "Every recorded match and deathmatch of the player read TOGETHER: technique gaps pooled across "
    "matches (each says in how many matches it showed up and whether it is getting better), the hand pooled move by "
    "move (which part of the arm fails, with enough moves), reaction, clicks, tracking and tension hints that came "
    "back in more than one match; and whether there is enough data for a routine (ready, missing).",
    "input_schema": _schema({"mode": {"type": "string", "description": "only one mode: deathmatch, team_deathmatch, "
                                      "competitive, unrated, swiftplay, other (default: all)"}}, []),
}
SAVE_ROUTINE_SCHEMA: dict = {
    "name": "save_routine",
    "description": "Saves the player's routine. Rejected with the reason if something does not fit (a map not in the "
    "catalog or not playable on the site, a drill_id never generated, minutes out of range): fix it and call again.",
    "input_schema": _schema({"routine": {"type": "object", "description": (
        "{title, summary (plain words, the player reads it), per_week (sessions per week), "
        "focus: [{technique (id), why}], "
        "days: [{name, blocks: [{kind: warmup|technique|drill|check|game, minutes, technique (id), map (exact KovaaK's "
        "name, for warmup/technique/check), drill_id (for drill), task (for game: what to do in the next deathmatch), "
        "cue (one hand cue), why (the player's fact that put it there)}]}], "
        "check: {map, how}, review_when}")}}, ["routine"]),
}
TOOLS.append(DOSSIER_SCHEMA)
ROUTINE_TOOLS: list[dict] = [t for t in TOOLS if t["name"] in (
    "get_player_dossier", "maps_for_my_hand", "search_knowledge", "list_recordings", "generate_scenario")] + [
    FIND_MAPS_SCHEMA, SAVE_ROUTINE_SCHEMA]
# the KovaaK's-only routine never generates a drill
ROUTINE_TOOLS_KVK: list[dict] = [t for t in ROUTINE_TOOLS if t["name"] != "generate_scenario"]

HANDLERS: dict[str, Callable[..., dict]] = {
    "get_player_dossier": get_player_dossier,
    "save_routine": save_routine,
    "list_sessions": list_sessions,
    "get_session": get_session,
    "get_trials": get_trials,
    "compare_sessions": compare_sessions,
    "list_recordings": list_recordings,
    "get_duels": get_duels,
    "generate_scenario": generate_scenario,
    "create_scenario": create_scenario,
    "get_technique_gaps": get_technique_gaps,
    "get_body_read": get_body_read,
    "maps_for_my_hand": maps_for_my_hand,
    "find_maps": find_maps,
    "compose_scenario": compose_scenario,
    "drill_ideas": drill_ideas,
    "propose_layouts": propose_layouts,
    "preview_scene": preview_scene,
    "get_progress": get_progress,
    "search_knowledge": search_knowledge,
    "create_map_variant": create_map_variant,
    "read_memory": read_memory,
    "remember": remember,
}


def run_tool(store: Store, name: str, args: dict, client=None) -> tuple[str, bool]:
    """Runs the tool; returns (JSON content, is_error)."""
    fn = HANDLERS.get(name)
    if fn is None:
        return json.dumps({"error": f"unknown tool: {name}"}), True
    try:
        if name in ("list_sessions", "list_recordings", "get_duels") and "limit" in args:
            args = {**args, "limit": max(1, min(30, int(args["limit"])))}
        out = fn(store, **args, client=client) if name in ("generate_scenario", "make_routines") else fn(store, **args)
    except TypeError as e:
        return json.dumps({"error": f"invalid arguments: {e}"}), True
    return json.dumps(out, ensure_ascii=False), "error" in out


# ------------------------------------------------------------ the side coach's control (ADR 0023)
#
# The side coach (the chat on every page) can do what the player could do on the
# site: read the player over time, change or rebuild the routine, start, finish and
# evaluate it, process recordings and set what was played, and ask the browser for
# what only the browser can do (send the recorder's new recordings, open the
# KovaaK's stats folder, open a tab). Only the chat gets these tools (CHAT_TOOLS).

import contextvars as _cv  # noqa: E402

# what the browser should do after this reply (ask_browser); the chat endpoint returns it
CLIENT_ACTIONS: _cv.ContextVar[list | None] = _cv.ContextVar("lakaim_client_actions", default=None)
BROWSER_ACTIONS = ("upload_new_recordings", "import_kovaaks_stats", "open_tab", "refresh")
TABS = ("trilha", "cenarios", "mapas", "gravador", "rotina", "evolucao")


def _when(ts: float | None) -> str | None:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) if ts else None


def _routine_view(store: Store, r: dict | None, full: bool = True) -> dict | None:
    from .. import routine as R
    from ..timeline import rec_ts

    if r is None:
        return None
    base = (r.get("based_on") or {}).get("recordings") or []
    out = {"id": r["id"], "variant": r.get("variant", "mixed"), "title": r.get("title"), "status": R.status(r),
           "built": r.get("created_at"), "started": _when(r.get("started_ts")), "finished": _when(r.get("finished_ts")),
           "focus": r.get("focus"), "per_week": r.get("per_week"), "review_when": r.get("review_when"),
           "built_from": [{"recording_id": i, "recorded": _when(rec_ts(i))} for i in base],
           "edited": r.get("edited_at") and {"at": _when(r["edited_at"]), "why": r.get("edit_reason")}}
    if full:
        out |= {"days": r.get("days"), "check": r.get("check"), "summary": r.get("summary")}
    if r.get("evaluation"):
        ev = r["evaluation"]
        out["evaluation"] = {k: ev.get(k) for k in ("verdict", "confidence", "focus", "errors_gone", "errors_new",
                                                    "errors_stayed", "before", "after", "kovaaks", "hand")}
    if R.status(r) in ("started", "finished"):
        out["recorded_after"] = [{"recording_id": c["id"], "recorded": _when(c["ts"]), "duels": c["duels"],
                                  "mode": c["mode"]} for c in R.after_candidates(store, r)]
    return out


def get_routines(store: Store) -> dict:
    """The player's routines: the latest pair in full (status, what it was built from, the
    recordings made after it, the evaluation) and the older ones in short."""
    from .. import routine as R

    pair = R.latest_pair(store)
    ids = {r["id"] for r in pair.values() if r}
    older = [_routine_view(store, r, full=False) for r in reversed(store._read(R.FILE)) if r["id"] not in ids][:6]
    return _round({"latest": {v: _routine_view(store, r) for v, r in pair.items()}, "older": older,
                   "note": "variant kovaaks = KovaaK's maps only; mixed = maps + drills generated for the player. "
                           "status: built -> started -> finished -> evaluated"}, 2)


def get_timeline(store: Store, scenarios: int = 6) -> dict:
    """The player over time: each match's errors by date, then vs now, KovaaK's scores, routines."""
    from .. import timeline

    t = timeline.build(store, kvk_scenarios=max(1, min(int(scenarios), 12)))
    for p in t["matches"]:
        p["recorded"] = _when(p.pop("ts"))
    for s in t["kovaaks"]["scenarios"]:
        s["series"] = [{"played": _when(x["ts"]), "score": x["score"], "accuracy": x.get("accuracy")}
                       for x in s["series"][-12:]]
        s["first_played"], s["last_played"] = _when(s.pop("first_ts")), _when(s.pop("last_ts"))
    t["kovaaks"]["last_played"] = _when(t["kovaaks"].pop("last_ts"))
    for r in t["routines"]:
        for k in ("built_ts", "started_ts", "finished_ts"):
            r[k.replace("_ts", "")] = _when(r.pop(k))
    if t["then_now"]:
        for side in ("then", "now"):
            p = t["then_now"][side]
            p["from"], p["to"] = _when(p.pop("from_ts")), _when(p.pop("to_ts"))
    return _round(t, 2)


def get_kovaaks_runs(store: Store, scenario: str | None = None, limit: int = 20) -> dict:
    """The player's KovaaK's runs (imported Stats.csv): per scenario, or one scenario's runs."""
    from .. import kvk_stats

    rs = kvk_stats.runs(store)
    if not rs:
        return {"runs": 0, "note": "no KovaaK's run imported yet: ask_browser(import_kovaaks_stats) shows the "
                                   "player the button to pick KovaaK's stats folder"}
    if scenario:
        xs = [r for r in rs if r["scenario"].lower() == scenario.lower().strip()]
        xs = xs[-max(1, min(int(limit), 60)):]
        return _round({"scenario": scenario, "runs": [{**{k: v for k, v in r.items() if k != "ts"},
                                                         "played": _when(r["ts"])} for r in xs]}, 3)
    out = kvk_stats.by_scenario(rs)
    for s in out:
        s.pop("series", None)
        s["first_played"], s["last_played"] = _when(s.pop("first_ts")), _when(s.pop("last_ts"))
    return _round({"runs": len(rs), "scenarios": out[: max(1, min(int(limit), 40))]}, 3)


def routine_progress(store: Store, routine_id: str, action: str, recordings: list | None = None) -> dict:
    """start | finish | evaluate | reopen a routine."""
    from .. import routine as R
    from .. import routine_eval

    r = R.get(store, routine_id)
    if r is None:
        return {"error": f"routine {routine_id} does not exist: get_routines lists them"}
    if action == "start":
        r = R.start(store, routine_id)
    elif action == "finish":
        r = R.finish(store, routine_id)
    elif action == "reopen":
        r = R.update(store, routine_id, {"finished_ts": None, "evaluation": None})
    elif action == "evaluate":
        if not r.get("finished_ts"):
            r = R.finish(store, routine_id)
        ids = [str(x) for x in recordings or []] or [c["id"] for c in R.after_candidates(store, r)]
        if not ids:
            return {"error": "no match recorded after the routine yet: the player records a deathmatch (or two) "
                             "and sends it; ask_browser(upload_new_recordings) sends what is on the PC"}
        ev = routine_eval.evaluate(store, r, ids)
        r = R.update(store, routine_id, {"evaluation": ev})
    else:
        return {"error": "action: start, finish, evaluate or reopen"}
    return {"routine": _routine_view(store, r, full=False),
            "note": "explain the evaluation in plain words: what improved, what did not, how sure (confidence)"
            if action == "evaluate" else "done"}


def edit_routine(store: Store, routine_id: str, routine: dict, reason: str = "") -> dict:
    """Changes a routine the way the player asked (swap a map, shorter days, another focus):
    the whole new plan, checked like save_routine; the old version is kept in its history."""
    from .. import routine as R

    old = R.get(store, routine_id)
    if old is None:
        return {"error": f"routine {routine_id} does not exist"}
    try:
        clean = R.check(store, routine, old.get("variant", "mixed"))
    except R.RoutineError as e:
        return {"error": f"edit rejected: {e}"}
    keep = {k: old.get(k) for k in ("title", "summary", "focus", "days", "check", "review_when", "per_week")}
    history = (old.get("history") or [])[-4:] + [{"at": time.time(), **keep}]
    patch = {**{k: v for k, v in clean.items() if k != "variant"}, "history": history, "edited_at": time.time(),
             "edit_reason": (reason or "").strip()[:240]}
    r = R.update(store, routine_id, patch)
    return {"routine": _routine_view(store, r), "note": "saved: ask_browser(refresh) so the page shows it"}


def make_routines(store: Store, request: str = "", recordings: list | None = None, client=None) -> dict:
    """Builds a new pair of routines (KovaaK's only and with generated drills), like the
    Routine tab's button. Slow (1-3 minutes) and costs two planner runs."""
    import concurrent.futures
    import contextvars
    import secrets

    from .. import dossier
    from .. import routine as R
    from . import agent

    ids = [str(x) for x in recordings] if recordings else None
    d = dossier.build(store, ids=ids)
    if not d["ready"]:
        return {"error": f"not enough data: {d['missing']}"}
    pair = "par-" + secrets.token_hex(4)
    with concurrent.futures.ThreadPoolExecutor(2) as ex:
        futs = {v: ex.submit(contextvars.copy_context().run, agent.build_routine, store, request, client,
                             variant=v, ids=ids, pair=pair) for v in R.VARIANTS}
        out = {}
        for v, f in futs.items():
            try:
                res = f.result()
            except Exception as e:  # noqa: BLE001
                out[v] = {"error": str(e)[:200]}
                continue
            if res.spec is None:
                out[v] = {"error": (res.text or "not saved")[:200]}
            else:
                R.set_explanation(store, res.spec["id"], res.text)
                out[v] = {"id": res.spec["id"], "explanation": res.text}
    return {"routines": out, "note": "both are on the Routine tab: ask_browser(refresh)"}


def process_recording(store: Store, recording_id: str) -> dict:
    """Finds the duels of an uploaded recording that was never processed (or again)."""
    import subprocess
    import sys

    d = store.recording_dir(recording_id)
    if d is None:
        return {"error": f"recording {recording_id} does not exist"}
    if not (d / "mouse.parquet").exists():
        return {"error": "the recording's files are not on the server yet: ask_browser(upload_new_recordings)"}
    p = subprocess.run([sys.executable, "-m", "lakaim.process_job", str(d)], capture_output=True, text=True,
                       encoding="utf-8", timeout=900)
    duels = store.duels(recording_id)
    if p.returncode != 0 or duels is None:
        return {"error": "processing failed"}
    return _round({"recording_id": recording_id, "summary": duels.get("summary"),
                   "note": "now get_technique_gaps / get_body_read read it"}, 2)


def set_recording_mode(store: Store, recording_id: str, mode: str | None) -> dict:
    from .. import dossier

    d = store.recording_dir(recording_id)
    if d is None:
        return {"error": f"recording {recording_id} does not exist"}
    if mode is not None and mode not in dossier.MODES:
        return {"error": f"mode: one of {', '.join(dossier.MODES)}"}
    p = d / "meta.json"
    meta = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    meta["mode"] = mode
    p.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return {"recording_id": recording_id, "mode": mode}


def rename_recording(store: Store, recording_id: str, title: str | None) -> dict:
    """The player's name for a recording (what was played, how it went), shown instead of the date."""
    d = store.recording_dir(recording_id)
    if d is None:
        return {"error": f"recording {recording_id} does not exist"}
    p = d / "meta.json"
    meta = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    title = (title or "").strip()[:80] or None
    if title:
        meta["title"] = title
    else:
        meta.pop("title", None)
    p.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return {"recording_id": recording_id, "title": title}


def ask_browser(store: Store, action: str, tab: str | None = None, label: str = "") -> dict:
    """Asks the player's browser to do what only it can: send the recorder's new recordings
    (then you are told what came in), show the button that imports KovaaK's stats folder,
    open a tab, refresh the page's data."""
    if action not in BROWSER_ACTIONS:
        return {"error": f"action: one of {', '.join(BROWSER_ACTIONS)}"}
    if action == "open_tab" and tab not in TABS:
        return {"error": f"tab: one of {', '.join(TABS)}"}
    acts = CLIENT_ACTIONS.get()
    if acts is None:
        return {"error": "the browser is not listening here"}
    acts.append({"action": action, **({"tab": tab} if tab else {}), "label": (label or "").strip()[:80]})
    return {"queued": action, "note": "the browser does it right after your reply: say so in one line"}


def player_brief(store: Store) -> str:
    """A few lines the side coach gets with every message: where the player stands."""
    from .. import dossier, kvk_stats
    from .. import routine as R
    from ..timeline import rec_ts

    lines = []
    ms = dossier._matches(store, window=10_000)
    if ms:
        lines.append(f"Matches processed: {len(ms)} (latest recorded {_when(rec_ts(ms[0]['id']))}).")
    else:
        lines.append("No processed match yet.")
    rs = kvk_stats.runs(store)
    lines.append(f"KovaaK's runs imported: {len(rs)}" + (f" (latest {rs[-1]['played_at']}, player's clock)." if rs else "."))
    for v, r in R.latest_pair(store).items():
        if not r:
            continue
        ev = (r.get("evaluation") or {}).get("verdict")
        lines.append(f"Routine {r['id']} ({v}, {R.status(r)}{', verdict ' + ev if ev else ''}): {r.get('title')}; "
                     f"built {r.get('created_at')} from {len((r.get('based_on') or {}).get('recordings') or [])} matches.")
    return "\n".join(lines)


CONTROL_SCHEMAS: list[dict] = [
    {"name": "get_routines", "description": "The player's routines: the latest pair in full (variant, status, days and "
     "blocks, the matches it was built from, the matches recorded after it, the evaluation) and older ones in short.",
     "input_schema": _schema({}, [])},
    {"name": "get_timeline", "description": "The player OVER TIME: every processed match by date with its errors "
     "(technique gaps) and hand numbers; then_now (the first matches against the latest: errors gone, stayed, new); "
     "KovaaK's scores per scenario over time; the routines' dates and verdicts. Use it for 'am I improving', 'what "
     "changed', 'before and after'.",
     "input_schema": _schema({"scenarios": {"type": "integer", "description": "KovaaK's scenarios to include (default 6)"}}, [])},
    {"name": "get_kovaaks_runs", "description": "The player's KovaaK's runs (from KovaaK's own stats files): per "
     "scenario first/best/latest score and the change, or every run of one scenario (score, accuracy, TTK, "
     "overshots per kill, sens).",
     "input_schema": _schema({"scenario": {"type": "string"}, "limit": {"type": "integer"}}, [])},
    {"name": "routine_progress", "description": "Moves a routine along when the player says so: start ('I began "
     "today'), finish ('I did the 3 days'), evaluate (reads the matches recorded after it against the ones it was "
     "built from: verdict, focus techniques before/after, KovaaK's scores in the window), reopen.",
     "input_schema": _schema({"routine_id": {"type": "string"},
                              "action": {"type": "string", "enum": ["start", "finish", "evaluate", "reopen"]},
                              "recordings": {"type": "array", "items": {"type": "string"},
                                             "description": "for evaluate: the 'after' recordings (default: all "
                                                            "recorded after the routine)"}},
                             ["routine_id", "action"])},
    {"name": "edit_routine", "description": "Changes a routine the way the player asked (swap a map they dislike, "
     "shorter days, another focus, a day more): pass the WHOLE new plan in save_routine's shape (read it first "
     "with get_routines and change what was asked). Checked like save_routine (Valorant-fit maps only); the old "
     "version is kept.",
     "input_schema": _schema({"routine_id": {"type": "string"},
                              "routine": SAVE_ROUTINE_SCHEMA["input_schema"]["properties"]["routine"],
                              "reason": {"type": "string", "description": "what the player asked, in a line"}},
                             ["routine_id", "routine"])},
    {"name": "make_routines", "description": "Builds a NEW pair of routines (KovaaK's only + with generated drills) "
     "from the player's matches (or the recordings given). Slow (1-3 min) and costly: only when the player asks "
     "for a new routine or the old one was evaluated.",
     "input_schema": _schema({"request": {"type": "string"},
                              "recordings": {"type": "array", "items": {"type": "string"}}}, [])},
    {"name": "process_recording", "description": "Finds the duels of an uploaded recording that has no result yet "
     "(list_recordings shows processed=false).",
     "input_schema": _schema({"recording_id": {"type": "string"}}, ["recording_id"])},
    {"name": "set_recording_mode", "description": "Says what was played in a recording (deathmatch, "
     "team_deathmatch, competitive, unrated, swiftplay, other): the dossier groups by it.",
     "input_schema": _schema({"recording_id": {"type": "string"}, "mode": {"type": "string"}}, ["recording_id", "mode"])},
    {"name": "rename_recording", "description": "Names a recording the way the player calls it (\"ranked Ascent, "
     "tilted\", \"DM after the routine\"), instead of only its date; an empty title removes the name.",
     "input_schema": _schema({"recording_id": {"type": "string"}, "title": {"type": "string"}}, ["recording_id", "title"])},
    {"name": "ask_browser", "description": "Asks the player's browser to act right after your reply: "
     "upload_new_recordings (sends the recorder's recordings that are not in the account yet and processes them; "
     "you get a message with what came in, then read and comment them), import_kovaaks_stats (shows the button "
     "that picks KovaaK's stats folder: a browser needs the player's click), open_tab (tab: trilha, cenarios, "
     "mapas, gravador, rotina, evolucao), refresh (reload the page's data after you changed something).",
     "input_schema": _schema({"action": {"type": "string", "enum": list(BROWSER_ACTIONS)},
                              "tab": {"type": "string"}, "label": {"type": "string"}}, ["action"])},
]
HANDLERS.update({"get_routines": get_routines, "get_timeline": get_timeline, "get_kovaaks_runs": get_kovaaks_runs,
                 "routine_progress": routine_progress, "edit_routine": edit_routine, "make_routines": make_routines,
                 "process_recording": process_recording, "set_recording_mode": set_recording_mode,
                 "ask_browser": ask_browser, "rename_recording": rename_recording})
CONTROL_NAMES = {s["name"] for s in CONTROL_SCHEMAS}
CHAT_TOOLS: list[dict] = TOOLS + CONTROL_SCHEMAS
