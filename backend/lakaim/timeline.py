"""The player over time (ADR 0023): which errors each match showed, on which date,
and how that changed. "On 21/11 the hand clicked early and passed the target; now
it stops short": the coach follows the player's evolution, not one snapshot.

Three clocks, one time axis (`ts`, seconds since the epoch):
- a recording's id carries the server's clock (`rec-20261201-153738-...`);
- a routine keeps when it was built, started and finished (server clock);
- a KovaaK's run carries the player's clock, turned absolute on import (kvk_stats).
"""

from __future__ import annotations

import re
import time

from . import dossier, kvk_stats, techniques
from .coach.store import Store

REC_TS = re.compile(r"^rec-(\d{8}-\d{6})")
THEN_NOW = 3  # matches on each side of "then" and "now"
ERROR_GAP = 0.5  # a technique counts as an error of a period when its pooled gap is at least this


def rec_ts(rid: str) -> float | None:
    m = REC_TS.match(rid or "")
    return time.mktime(time.strptime(m[1], "%Y%m%d-%H%M%S")) if m else None


def server_ts(stamp: str | None) -> float | None:
    """"2026-12-02 05:33" (a routine's created_at, the server's clock) → seconds."""
    if not stamp:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return time.mktime(time.strptime(stamp, fmt))
        except ValueError:
            continue
    return None


def _point(m: dict) -> dict:
    """One match on the timeline: its errors and its hand, in a few numbers."""
    gaps = {r["technique"]: round(float(r.get("gap") or 0.0), 2) for r in m["technique"]
            if (r.get("confidence") or "low") != "low"}
    b = m["body"] or {}
    by_part = (b.get("parts") or {}).get("by_part") or {}
    fl = b.get("flicks") or {}
    s = m["summary"] or {}
    return {
        "id": m["id"], "ts": rec_ts(m["id"]), "mode": m["mode"], "duels": m["duels"], "title": m.get("title"),
        "gaps": gaps,
        "errors": sorted((t for t, g in gaps.items() if g >= dossier.SEEN_GAP), key=lambda t: -gaps[t]),
        "hand": {
            "weakest": (b.get("parts") or {}).get("weakest"),
            "clean": {p: v.get("clean") for p, v in by_part.items() if v.get("moves")},
            "flick_past": fl.get("past"), "flick_short": fl.get("short"),
            "reaction_ms": (b.get("reaction") or {}).get("median_ms"),
        },
        "first_shot_on_body_rate": s.get("first_shot_on_body_rate"),
        "likely_kill_rate": s.get("likely_kill_rate"),
    }


def _period(ms: list[dict]) -> dict:
    """A few matches pooled (newest first, as dossier reads them)."""
    pooled = dossier._pool_techniques(ms)
    errs = [g for g in pooled if g["gap"] >= ERROR_GAP and g["confidence"] != "low"]
    ts = [rec_ts(m["id"]) for m in ms]
    return {"from_ts": min(ts), "to_ts": max(ts), "matches": len(ms),
            "errors": [{"technique": g["technique"], "gap": g["gap"], "seen_in": g["seen_in"], "of": g["of"]}
                       for g in errs],
            "gaps": {g["technique"]: g["gap"] for g in pooled}}


def then_now(matches_newest_first: list[dict]) -> dict | None:
    """The first THEN_NOW matches against the latest THEN_NOW: which errors went away,
    which stayed and which are new. Needs at least two matches."""
    ms = matches_newest_first
    if len(ms) < 2:
        return None
    k = min(THEN_NOW, len(ms) // 2)
    now, then = _period(ms[:k]), _period(ms[-k:])
    e_then = {e["technique"] for e in then["errors"]}
    e_now = {e["technique"] for e in now["errors"]}
    moved = []
    for t in sorted(set(then["gaps"]) | set(now["gaps"])):
        a, b = then["gaps"].get(t), now["gaps"].get(t)
        if a is not None and b is not None and abs(b - a) >= 0.1:
            moved.append({"technique": t, "then": a, "now": b, "delta": round(b - a, 2)})
    moved.sort(key=lambda r: r["delta"])
    return {"then": then, "now": now,
            "gone": sorted(e_then - e_now), "stayed": sorted(e_then & e_now), "new": sorted(e_now - e_then),
            "moved": moved}


def routine_marks(store: Store) -> list[dict]:
    from . import routine as R

    out = []
    for r in store._read(R.FILE):
        ev = r.get("evaluation") or {}
        out.append({"id": r["id"], "variant": r.get("variant", "mixed"), "title": r.get("title"),
                    "built_ts": server_ts(r.get("created_at")), "started_ts": r.get("started_ts"),
                    "finished_ts": r.get("finished_ts"), "verdict": ev.get("verdict"),
                    "focus": [f["technique"] for f in r.get("focus") or []]})
    return out


def build(store: Store, kvk_scenarios: int = 8) -> dict:
    ms = dossier._matches(store, window=10_000)  # every processed match, newest first
    points = [_point(m) for m in reversed(ms)]  # oldest first: a time axis
    seen: dict[str, float] = {}
    for p in points:
        for t, g in p["gaps"].items():
            seen[t] = max(seen.get(t, 0.0), g)
    order = [t for t in sorted(seen, key=lambda t: -seen[t]) if seen[t] >= 0.3]
    runs = kvk_stats.runs(store)
    return {
        "matches": points,
        "techniques": [{"technique": t, "name": techniques.BY_ID[t].name if t in techniques.BY_ID else t}
                       for t in order],
        "then_now": then_now(ms),
        "kovaaks": {"runs": len(runs), "last_ts": runs[-1]["ts"] if runs else None,
                    "scenarios": kvk_stats.by_scenario(runs)[:kvk_scenarios]},
        "routines": routine_marks(store),
        "note": "gaps 0-1 per technique per match (1 = the hand misses it every time); errors = gap >= 0.5. "
                "then_now pools the first and the latest matches; moved = techniques whose gap changed by 0.1+ "
                "(negative = better).",
    }
