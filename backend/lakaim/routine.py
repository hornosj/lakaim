"""The training routine (ADR 0022): a few days of short sessions, built from the dossier.

The routine agent (coach/agent.build_routine) chooses; this module only checks and
keeps what it chose. A routine mixes:

- real KovaaK's maps that train the technique behind the player's errors, on the
  part of the arm that fails (handmaps, ADR 0021), playable on the site;
- drills the generator made for this player from their matches (ADR 0016–0019);
- one CHECK map, the same every time, to see the routine work;
- a GAME task: what to do in the next deathmatch, to record it and close the loop.
"""

from __future__ import annotations

import hashlib
import json
import time

from . import techniques
from .coach.store import Store

KINDS = ("warmup", "technique", "drill", "check", "game")
DAYS = (1, 4)
BLOCKS = (2, 6)
DAY_MIN = (8, 45)
BLOCK_MIN = (1, 15)
FILE = "routines.jsonl"


class RoutineError(ValueError):
    pass


def _map(ref: str) -> dict:
    from .coach import knowledge

    m = knowledge.find_map(ref or "")
    if m is None:
        raise RoutineError(f"map {ref!r} is not in the catalog: use the exact name from maps_for_my_hand or find_maps")
    try:
        from . import handmaps

        row = handmaps.punish_table().get(m["id"])
    except Exception:  # noqa: BLE001 - the table is optional
        row = None
    if row is not None and not row.get("playable", True):
        raise RoutineError(f"map {m['name']!r} does not run well enough on the site: pick another")
    if (knowledge.sce_index().get(m["id"]) or {}).get("player_moves"):
        raise RoutineError(f"map {m['name']!r} makes the player walk, which the site does not do: pick another")
    return m


def check(store: Store, plan: dict) -> dict:
    """Validates and normalizes the agent's plan; raises RoutineError with what to fix."""
    if not isinstance(plan, dict):
        raise RoutineError("the routine must be an object")
    days = plan.get("days")
    if not isinstance(days, list) or not DAYS[0] <= len(days) <= DAYS[1]:
        raise RoutineError(f"days: {DAYS[0]} to {DAYS[1]} training days")
    drills = {g.get("id"): g for g in store.generated()}
    out_days = []
    for i, day in enumerate(days, 1):
        blocks = (day or {}).get("blocks")
        if not isinstance(blocks, list) or not BLOCKS[0] <= len(blocks) <= BLOCKS[1]:
            raise RoutineError(f"day {i}: {BLOCKS[0]} to {BLOCKS[1]} blocks")
        out_blocks, total = [], 0.0
        for j, b in enumerate(blocks, 1):
            where = f"day {i}, block {j}"
            kind = b.get("kind")
            if kind not in KINDS:
                raise RoutineError(f"{where}: kind must be one of {', '.join(KINDS)}")
            minutes = float(b.get("minutes") or 0)
            if not BLOCK_MIN[0] <= minutes <= BLOCK_MIN[1]:
                raise RoutineError(f"{where}: {BLOCK_MIN[0]} to {BLOCK_MIN[1]} minutes")
            total += minutes
            tech = b.get("technique")
            if tech is not None and tech not in techniques.BY_ID:
                raise RoutineError(f"{where}: unknown technique {tech!r}")
            item = {"kind": kind, "minutes": round(minutes, 1), "technique": tech,
                    "cue": str(b.get("cue") or "").strip()[:200], "why": str(b.get("why") or "").strip()[:240]}
            if kind == "drill":
                d = drills.get(b.get("drill_id"))
                if d is None:
                    raise RoutineError(f"{where}: drill_id {b.get('drill_id')!r} was not generated for this player: "
                                       "call generate_scenario first and use the id it returns")
                item |= {"drill_id": d["id"], "name": d.get("name")}
            elif kind == "game":
                item["task"] = str(b.get("task") or "").strip()[:240]
                if not item["task"]:
                    raise RoutineError(f"{where}: a game block needs the task (what to do in the deathmatch)")
            else:
                m = _map(str(b.get("map") or ""))
                item |= {"map": m["name"].strip(), "map_id": m["id"]}
            out_blocks.append(item)
        if not DAY_MIN[0] <= total <= DAY_MIN[1]:
            raise RoutineError(f"day {i}: {total:.0f} minutes in all; keep a day between {DAY_MIN[0]} and {DAY_MIN[1]}")
        out_days.append({"name": str(day.get("name") or f"Day {i}").strip()[:40], "minutes": round(total),
                         "blocks": out_blocks})
    chk = plan.get("check") or {}
    check_map = _map(str(chk.get("map") or ""))
    focus = []
    for f in plan.get("focus") or []:
        if f.get("technique") in techniques.BY_ID:
            focus.append({"technique": f["technique"], "why": str(f.get("why") or "").strip()[:240]})
    if not focus:
        raise RoutineError("focus: one to three techniques (ids) the routine attacks, each with why")
    return {
        "title": str(plan.get("title") or "").strip()[:60] or "Your routine",
        "summary": str(plan.get("summary") or "").strip()[:1500],
        "focus": focus[:3],
        "days": out_days,
        "check": {"map": check_map["name"].strip(), "map_id": check_map["id"],
                  "how": str(chk.get("how") or "").strip()[:240]},
        "review_when": str(plan.get("review_when") or "").strip()[:200],
        "per_week": max(1, min(7, int(plan.get("per_week") or len(out_days)))),
    }


def save(store: Store, routine: dict, based_on: dict) -> dict:
    item = dict(routine)
    item["created_at"] = time.strftime("%Y-%m-%d %H:%M")
    item["based_on"] = based_on
    item["id"] = "rotina-" + hashlib.sha1(json.dumps(item, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:8]
    store.root.mkdir(parents=True, exist_ok=True)
    store._append(FILE, item)
    return item


def latest(store: Store) -> dict | None:
    items = store._read(FILE)
    return items[-1] if items else None


def set_explanation(store: Store, rid: str, text: str) -> dict | None:
    """Keeps the planner's explanation with the routine it saved."""
    from .coach import store as store_mod

    items = store._read(FILE)
    hit = None
    for it in items:
        if it.get("id") == rid:
            it["explanation"] = (text or "").strip()[:3000]
            hit = it
    if hit is not None:
        with store_mod._lock:
            lines = [json.dumps(i, ensure_ascii=False) for i in items]
            (store.root / FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return hit
