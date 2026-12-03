"""Did the routine work? (ADR 0023)

The routine keeps the matches it was built from (`based_on.recordings`). When the
player says the days are done and records new deathmatches, those are read
together the same way (dossier.build with ids) and set against the "before":

- each FOCUS technique: its pooled gap before and after (lower = better) and in
  how many matches it showed up;
- errors that went away and errors that came up;
- the hand: the weakest part of the arm and how clean its moves were, the flick
  habit (past or short);
- the match numbers: first shot on the body, likely kills, reaction;
- KovaaK's (kvk_stats): the check map and every routine map inside the routine's
  window, first score against best and latest.

The verdict is computed here, with its confidence (few matches after = low); the
coach only puts it in words.
"""

from __future__ import annotations

import time

from . import dossier, kvk_stats, techniques
from .coach.store import Store

BETTER = -0.1  # a gap that drops by this much is better
WORSE = 0.1
MIN_AFTER_DUELS = 40


def _gap(d: dict, tid: str) -> dict | None:
    for g in d["gaps"]:
        if g["technique"] == tid:
            return g
    return None


def _hand(d: dict) -> dict:
    h = d.get("hand") or {}
    parts = h.get("parts") or {}
    bp = parts.get("by_part") or {}
    fl = h.get("flicks") or {}
    return {"weakest": parts.get("weakest"), "clean": {p: v.get("clean") for p, v in bp.items()},
            "moves": {p: v.get("moves") for p, v in bp.items()},
            "flick_past": fl.get("past"), "flick_short": fl.get("short"),
            "reaction_ms": (h.get("reaction") or {}).get("median_ms")}


def evaluate(store: Store, r: dict, after_ids: list[str]) -> dict:
    before_ids = (r.get("based_on") or {}).get("recordings") or []
    before = dossier.build(store, ids=before_ids)
    after = dossier.build(store, ids=after_ids)

    focus = []
    for f in r.get("focus") or []:
        tid = f["technique"]
        a, b = _gap(before, tid), _gap(after, tid)
        delta = round(b["gap"] - a["gap"], 2) if a and b else None
        trend = None if delta is None else "better" if delta <= BETTER else "worse" if delta >= WORSE else "same"
        focus.append({"technique": tid, "name": techniques.BY_ID[tid].name if tid in techniques.BY_ID else tid,
                      "before": a and {"gap": a["gap"], "seen_in": a["seen_in"], "of": a["of"]},
                      "after": b and {"gap": b["gap"], "seen_in": b["seen_in"], "of": b["of"]},
                      "delta": delta, "trend": trend})

    def errs(d: dict) -> set[str]:
        return {g["technique"] for g in d["gaps"] if g["gap"] >= 0.5 and g["confidence"] != "low"}

    e_before, e_after = errs(before), errs(after)

    # KovaaK's inside the routine's window
    runs = kvk_stats.runs(store)
    from .timeline import server_ts

    start = r.get("started_ts") or server_ts(r.get("created_at"))
    end = r.get("finished_ts") or time.time()
    names = []
    for d in r.get("days") or []:
        for b in d.get("blocks") or []:
            if b.get("map") and b["map"] not in names:
                names.append(b["map"])
    check_map = (r.get("check") or {}).get("map")
    maps = [p for p in (kvk_stats.map_progress(runs, n, start, end) for n in names) if p]
    kvk = {"check": kvk_stats.map_progress(runs, check_map, start, end) if check_map else None,
           "maps": maps,
           "routine_map_runs": sum(m["runs"] for m in maps),
           "runs_in_window": len(kvk_stats.in_window(runs, start, end)),
           "note": "routine_map_runs = runs on the routine's own maps; runs_in_window = every KovaaK's run "
                   "between the routine's start and end, on any map"}

    # the verdict
    judged = [f for f in focus if f["trend"]]
    better = sum(1 for f in judged if f["trend"] == "better")
    worse = sum(1 for f in judged if f["trend"] == "worse")
    enough = after["matches"] >= 1 and after["duels"] >= MIN_AFTER_DUELS
    if not enough or not judged:
        verdict = "not_enough_data"
    elif better and not worse and better >= len(judged) / 2:
        verdict = "worked"
    elif better:
        verdict = "partly"
    else:
        verdict = "did_not_work"
    confidence = "high" if after["matches"] >= 3 and after["duels"] >= 150 else (
        "medium" if after["matches"] >= 2 and after["duels"] >= 80 else "low")

    def numbers(d: dict) -> dict:
        return {"matches": d["matches"], "duels": d["duels"], **(d.get("summary") or {})}

    return {
        "at": time.time(), "verdict": verdict, "confidence": confidence,
        "before": numbers(before), "after": numbers(after), "after_ids": after_ids,
        "focus": focus,
        "errors_gone": sorted(e_before - e_after), "errors_new": sorted(e_after - e_before),
        "errors_stayed": sorted(e_before & e_after),
        "hand": {"before": _hand(before), "after": _hand(after)},
        "kovaaks": kvk,
        "note": "gap 0-1 (lower = better); delta = after - before; trend better/worse at 0.1. "
                "confidence low = fewer than 2 matches or 80 duels after the routine.",
    }
