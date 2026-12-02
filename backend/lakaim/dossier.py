"""The player's dossier: every recorded match and deathmatch read together (ADR 0022).

One match is a small sample of the hand: in the owner's 5-minute deathmatch of
2026-12-01 the arm made 8 moves, and "8 of 8 needed a fix" is a hint, not a
diagnosis. The research (docs/research/technique-biomechanics.md, E3) measured
that reading a player against their own history doubles how often the right
weakness is found (23% → 44% top-1). So the routine is built from the dossier,
never from one match:

- **technique gaps** per recording (techniques.diagnose) are pooled with a weight
  per confidence, and each weakness says in how many matches it showed up
  ("in 4 of 5 matches") and whether it is getting better;
- **the hand** (body.match_read) is pooled move by move: the counts of every
  part of the arm add up across matches, so the weakest part comes from enough
  moves;
- **readiness**: a routine needs at least MIN_RECORDINGS matches and MIN_DUELS
  duels; before that the dossier says what is missing.
"""

from __future__ import annotations

import json
import statistics
from typing import Any

from . import techniques
from .coach.store import Store

MIN_RECORDINGS = 3
MIN_DUELS = 150
WINDOW = 10  # the latest processed matches that make the dossier
MIN_MATCH_DUELS = 4  # a recording with fewer duels says nothing about the hand
CONF_W = {"high": 1.0, "medium": 0.6, "low": 0.25}
SEEN_GAP = 0.5  # a technique "showed up" in a match when its gap is at least this, with some confidence
MODES = ("deathmatch", "team_deathmatch", "competitive", "unrated", "swiftplay", "other")
PARTS = ("fingers", "wrist", "arm")
MIN_PART_MOVES = 12  # pooled moves a part needs before it can be called the weakest
MAX_SELECTED = 30  # the player may pick the recordings by hand (the Routine tab), up to this many


def recording_mode(store: Store, rid: str) -> str | None:
    """What was played: the site's choice saved with the recording (meta.json), or the
    recorder's notes ("mode=deathmatch")."""
    d = store.recording_dir(rid)
    if d is None:
        return None
    for name in ("meta.json", "manifest.json"):
        p = d / name
        if not p.exists():
            continue
        try:
            m = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        mode = m.get("mode")
        if not mode and isinstance(m.get("notes"), str):
            for part in m["notes"].replace(";", " ").split():
                if part.startswith("mode="):
                    mode = part[5:]
        if mode in MODES:
            return mode
    return None


def recording_title(store: Store, rid: str) -> str | None:
    """The player's own name for a recording, if they gave one (meta.json "title")."""
    d = store.recording_dir(rid)
    try:
        return json.loads((d / "meta.json").read_text(encoding="utf-8")).get("title") or None if d else None
    except (OSError, ValueError):
        return None


def _local_session(store: Store, rid: str) -> str | None:
    d = store.recording_dir(rid)
    try:
        return json.loads((d / "meta.json").read_text(encoding="utf-8")).get("local_session") if d else None
    except (OSError, ValueError):
        return None


def _matches(store: Store, mode: str | None = None, window: int = WINDOW,
             ids: list[str] | None = None) -> list[dict]:
    out = []
    seen: set[str] = set()
    pool = store.recording_ids()
    if ids is not None:
        wanted = set(ids)
        pool = [rid for rid in pool if rid in wanted]  # keep newest first
        window = MAX_SELECTED
    for rid in pool:
        duels = store.duels(rid)
        if not duels:
            continue
        local = _local_session(store, rid)
        if local:
            if local in seen:
                continue  # the same match uploaded twice (built a scenario twice): count it once
            seen.add(local)
        n = (duels.get("summary") or {}).get("duels") or 0
        if n < MIN_MATCH_DUELS:
            continue
        m = recording_mode(store, rid)
        if mode and m != mode:
            continue
        tech = duels.get("technique") or techniques.diagnose(duels["duels"], duels.get("hold"))
        out.append({"id": rid, "mode": m, "duels": n, "title": recording_title(store, rid),
                    "technique": tech.get("techniques", []),
                    "body": duels.get("body") or {}, "summary": duels.get("summary") or {}})
        if len(out) >= window:
            break
    return out  # newest first


def _pool_techniques(matches: list[dict]) -> list[dict]:
    rows: dict[str, list[tuple[int, float, str]]] = {}
    for i, m in enumerate(matches):
        for r in m["technique"]:
            rows.setdefault(r["technique"], []).append((i, float(r.get("gap") or 0.0), r.get("confidence") or "low"))
    out = []
    for tid, xs in rows.items():
        w = [CONF_W.get(c, 0.25) for _, _, c in xs]
        gap = sum(g * wi for (_, g, _), wi in zip(xs, w)) / (sum(w) or 1.0)
        seen = sum(1 for _, g, c in xs if g >= SEEN_GAP and c != "low")
        # trend: newer half against older half (matches are newest first); negative = the gap is closing
        trend = None
        if len(xs) >= 4:
            half = len(xs) // 2
            newer = [g for i, g, _ in xs if i < half] or [0.0]
            older = [g for i, g, _ in xs if i >= len(xs) - half] or [0.0]
            trend = round(statistics.mean(newer) - statistics.mean(older), 2)
        card = techniques.BY_ID.get(tid)
        out.append({"technique": tid, "name": card.name if card else tid, "gap": round(gap, 2),
                    "seen_in": seen, "of": len(xs), "consistent": len(xs) >= 2 and seen / len(xs) >= 0.6,
                    "trend": trend,
                    "confidence": "high" if len(xs) >= 3 and sum(w) >= 2 else "medium" if sum(w) >= 1 else "low"})
    # a weakness that shows up in most matches comes before a bigger one that showed up once
    out.sort(key=lambda r: -(r["gap"] * (0.5 + 0.5 * r["seen_in"] / max(1, r["of"]))))
    return out


def _pool_body(matches: list[dict]) -> dict:
    """The hand across matches, in the same shape as one body read (body.match_read),
    so everything that reads one (handmaps, the coach) reads the pooled one."""
    by_part: dict[str, dict[str, float]] = {}
    flicks = {"moves": 0, "past": 0.0, "short": 0.0, "two_plus_fixes": 0.0}
    reactions: list[tuple[float, int]] = []
    clicks = {"clicks": 0, "before_reaching": 0.0}
    strafe: list[float] = []
    signs: dict[str, int] = {}
    cm = None
    for m in matches:
        b = m["body"]
        cm = cm or b.get("cm_per_360")
        for part, v in ((b.get("parts") or {}).get("by_part") or {}).items():
            n = v.get("moves") or 0
            acc = by_part.setdefault(part, {"moves": 0, "past": 0.0, "short": 0.0, "fixed": 0.0, "clean": 0.0})
            acc["moves"] += n
            for k in ("past", "short", "fixed", "clean"):
                acc[k] += (v.get(k) or 0.0) * n
        f = b.get("flicks") or {}
        if f.get("moves"):
            flicks["moves"] += f["moves"]
            for k in ("past", "short", "two_plus_fixes"):
                flicks[k] += (f.get(k) or 0.0) * f["moves"]
        r = b.get("reaction") or {}
        if r.get("median_ms") and r.get("n"):
            reactions.append((r["median_ms"], r["n"]))
        c = b.get("clicks") or {}
        if c.get("clicks"):
            clicks["clicks"] += c["clicks"]
            clicks["before_reaching"] += (c.get("before_reaching") or 0.0) * c["clicks"]
        tr = b.get("tracking") or {}
        if tr.get("strafe_gap_in_heads") is not None:
            strafe.append(tr["strafe_gap_in_heads"])
        for s in (b.get("tension") or {}).get("signs") or []:
            signs[s["sign"]] = signs.get(s["sign"], 0) + 1

    total = sum(v["moves"] for v in by_part.values()) or 1
    parts: dict[str, Any] = {"by_part": {}, "main": None, "weakest": None}
    for part in PARTS:
        v = by_part.get(part)
        if not v or not v["moves"]:
            continue
        n = v["moves"]
        parts["by_part"][part] = {"moves": n, "share": round(n / total, 3),
                                  **{k: round(v[k] / n, 3) for k in ("past", "short", "fixed", "clean")}}
    bp = parts["by_part"]
    if bp:
        main = max(bp, key=lambda p: bp[p]["share"])
        parts["main"] = main if bp[main]["share"] >= 0.45 else None
        enough = [p for p in bp if bp[p]["moves"] >= MIN_PART_MOVES]
        if len(enough) >= 2:
            worst = min(enough, key=lambda p: bp[p]["clean"])
            best = max(enough, key=lambda p: bp[p]["clean"])
            parts["weakest"] = worst if bp[best]["clean"] - bp[worst]["clean"] >= 0.15 else None
    out: dict[str, Any] = {"cm_per_360": cm, "parts": parts}
    if flicks["moves"]:
        n = flicks["moves"]
        fl = {"moves": n, **{k: round(flicks[k] / n, 3) for k in ("past", "short", "two_plus_fixes")}}
        fl["habit"] = "past" if fl["past"] >= 0.3 and fl["past"] > fl["short"] else (
            "short" if fl["short"] >= 0.3 and fl["short"] > fl["past"] else None)
        out["flicks"] = fl
    if reactions:
        n = sum(k for _, k in reactions)
        med = sum(v * k for v, k in reactions) / n
        out["reaction"] = {"median_ms": round(med), "n": n,
                           "band": "fast" if med < 180 else "slow" if med > 260 else "normal"}
    if clicks["clicks"]:
        out["clicks"] = {"clicks": clicks["clicks"],
                         "before_reaching": round(clicks["before_reaching"] / clicks["clicks"], 3)}
    if strafe:
        out["tracking"] = {"strafe_gap_in_heads": round(statistics.median(strafe), 2), "n": len(strafe)}
    # a tension hint counts when it came back in more than one match
    out["tension"] = {"level": "some" if any(v >= 2 for v in signs.values()) else "none",
                      "signs": [{"sign": s, "matches": v} for s, v in sorted(signs.items(), key=lambda kv: -kv[1])
                                if v >= 2],
                      "note": "hints, not a measurement: a mouse cannot measure grip force"}
    return out


def build(store: Store, mode: str | None = None, ids: list[str] | None = None) -> dict:
    """The dossier of the latest WINDOW matches (all modes, or one), or of the
    recordings the player picked (ids). A picked set is the player's call: one
    processed match is enough to build from, and `thin` says the sample is small."""
    matches = _matches(store, mode, ids=ids)
    duels = sum(m["duels"] for m in matches)
    modes: dict[str, int] = {}
    for m in matches:
        modes[m["mode"] or "unknown"] = modes.get(m["mode"] or "unknown", 0) + 1
    need_rec = max(0, MIN_RECORDINGS - len(matches))
    need_duels = max(0, MIN_DUELS - duels)
    thin = bool(need_rec or need_duels)
    if ids is not None:
        need_rec, need_duels = (0, 0) if matches else (1, 0)
    gaps = _pool_techniques(matches)
    hand = _pool_body(matches) if matches else None
    focus = [g for g in gaps if g["gap"] >= 0.4 and g["confidence"] != "low"][:3]
    return {
        "matches": len(matches), "duels": duels, "modes": modes,
        "recordings": [{"id": m["id"], "mode": m["mode"], "duels": m["duels"], "title": m["title"]} for m in matches],
        "ready": need_rec == 0 and need_duels == 0,
        "missing": {"matches": need_rec, "duels": need_duels},
        "selected": ids is not None, "thin": thin,
        "gaps": gaps, "focus": focus, "hand": hand,
        "summary": _summary(matches),
        "note": "pooled over the latest matches: `seen_in` of `of` says how often a weakness showed up; "
                "trend < 0 means the gap is closing (newer matches better than older)",
    }


def _summary(matches: list[dict]) -> dict:
    def med(key: str) -> float | None:
        xs = [m["summary"].get(key) for m in matches if m["summary"].get(key) is not None]
        return round(float(statistics.median(xs)), 3) if xs else None

    return {"reaction_ms": med("reaction_ms"), "first_shot_on_body_rate": med("first_shot_on_body_rate"),
            "likely_kill_rate": med("likely_kill_rate"), "reach_ms": med("reach_ms")}


def gaps_for_handmaps(d: dict) -> list[dict]:
    """The pooled gaps in the shape handmaps.findings reads (a match's technique gaps)."""
    return [{"technique": g["technique"], "name": g["name"], "gap": g["gap"], "confidence": g["confidence"]}
            for g in d.get("gaps") or [] if g["consistent"] or g["of"] == 1]
