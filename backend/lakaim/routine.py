"""The training routine (ADR 0022): a few days of short sessions, built from the dossier.

The routine agent (coach/agent.build_routine) chooses; this module only checks and
keeps what it chose. A routine mixes:

- real KovaaK's maps that train the technique behind the player's errors, on the
  part of the arm that fails (handmaps, ADR 0021), playable on the site;
- drills the generator made for this player from their matches (ADR 0016–0019);
- one CHECK map, the same every time, to see the routine work;
- a GAME task: what to do in the next deathmatch, to record it and close the loop.

Two routines are built side by side from the same matches (the owner's call,
2026-12-02): KOVAAKS uses only real KovaaK's maps (anyone can play it in the
game, no site needed); MIXED also puts in drills the generator made from the
player's matches. The player can pick which recordings they come from (SCOPE).
"""

from __future__ import annotations

import contextvars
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
# Valorant is a clicking game: every routine keeps at least one of these (the owner, 2026-12-02)
CLICKING = {"Static Clicking", "Dynamic Clicking"}
VARIANTS = ("kovaaks", "mixed")
MAX_DRILLS = 2  # generated drills in a MIXED routine (each a different technique or arm part)

# What the routine being built reads: {"variant": ..., "ids": [recording ids] or None}.
# Set by agent.build_routine in its own thread, so two routines built at once never mix.
SCOPE: contextvars.ContextVar[dict | None] = contextvars.ContextVar("lakaim_routine_scope", default=None)


def scope_ids() -> list[str] | None:
    sc = SCOPE.get()
    return sc.get("ids") if sc else None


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
    if m.get("valorant") == "low":
        tags = ", ".join(m.get("kovaaks_tags") or [])
        raise RoutineError(f"map {m['name']!r} is made for another game ({tags or 'its Valorant fit is low'}): the "
                           "player trains for Valorant (first person, small heads, click timing, counter-strafe). "
                           "Pick a map whose Valorant fit is high (or medium) that trains the same technique")
    return m


def check(store: Store, plan: dict, variant: str = "mixed") -> dict:
    """Validates and normalizes the agent's plan; raises RoutineError with what to fix."""
    if not isinstance(plan, dict):
        raise RoutineError("the routine must be an object")
    days = plan.get("days")
    if not isinstance(days, list) or not DAYS[0] <= len(days) <= DAYS[1]:
        raise RoutineError(f"days: {DAYS[0]} to {DAYS[1]} training days")
    drills = {g.get("id"): g for g in store.generated()}
    out_days = []
    subs: set[str] = set()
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
                if variant == "kovaaks":
                    raise RoutineError(f"{where}: this routine uses only KovaaK's maps: no drill blocks, put a "
                                       "KovaaK's map that trains the same technique")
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
                subs.add(m.get("subcategory") or "")
            out_blocks.append(item)
        if not DAY_MIN[0] <= total <= DAY_MIN[1]:
            raise RoutineError(f"day {i}: {total:.0f} minutes in all; keep a day between {DAY_MIN[0]} and {DAY_MIN[1]}")
        out_days.append({"name": str(day.get("name") or f"Day {i}").strip()[:40], "minutes": round(total),
                         "blocks": out_blocks})
    if not subs & CLICKING:
        raise RoutineError("a Valorant routine needs clicking: put at least one Static Clicking or Dynamic Clicking "
                           "map (find_maps / maps_for_my_hand list the subcategory) that trains the focus, e.g. shot "
                           "timing or braking on a clicking map")
    used = {b["drill_id"] for d in out_days for b in d["blocks"] if b["kind"] == "drill"}
    if variant == "mixed" and not used:
        raise RoutineError("this routine mixes KovaaK's maps with drills generated for the player: call "
                           "generate_scenario and put the drill (its id as drill_id) in at least one drill block")
    if len(used) > MAX_DRILLS:
        raise RoutineError(f"at most {MAX_DRILLS} different generated drills; reuse them across days")
    chk = plan.get("check") or {}
    check_map = _map(str(chk.get("map") or ""))
    focus = []
    for f in plan.get("focus") or []:
        if f.get("technique") in techniques.BY_ID:
            focus.append({"technique": f["technique"], "why": str(f.get("why") or "").strip()[:240]})
    if not focus:
        raise RoutineError("focus: one to three techniques (ids) the routine attacks, each with why")
    return {
        "variant": variant,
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
    sc = SCOPE.get()
    if sc and sc.get("pair"):
        item["pair"] = sc["pair"]
    item["id"] = "rotina-" + hashlib.sha1(json.dumps(item, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:8]
    store.root.mkdir(parents=True, exist_ok=True)
    store._append(FILE, item)
    return item


def latest(store: Store, variant: str | None = None) -> dict | None:
    """The newest routine (of one variant; routines from before variants are MIXED)."""
    items = store._read(FILE)
    if variant:
        items = [i for i in items if i.get("variant", "mixed") == variant]
    return items[-1] if items else None


def latest_pair(store: Store) -> dict:
    """The newest routine of each variant, preferring the two built together."""
    items = store._read(FILE)
    if not items:
        return {v: None for v in VARIANTS}
    pair = items[-1].get("pair")
    if pair:
        got = {i.get("variant"): i for i in items if i.get("pair") == pair}
        if all(v in got for v in VARIANTS):
            return {v: got[v] for v in VARIANTS}
    return {v: latest(store, v) for v in VARIANTS}


def get(store: Store, rid: str) -> dict | None:
    for it in store._read(FILE):
        if it.get("id") == rid:
            return it
    return None


def update(store: Store, rid: str, patch: dict) -> dict | None:
    """Rewrites one routine with `patch` merged in (None = remove the key)."""
    from .coach import store as store_mod

    with store_mod._lock:
        items = store._read(FILE)
        hit = None
        for it in items:
            if it.get("id") == rid:
                for k, v in patch.items():
                    if v is None:
                        it.pop(k, None)
                    else:
                        it[k] = v
                hit = it
        if hit is not None:
            lines = [json.dumps(i, ensure_ascii=False) for i in items]
            (store.root / FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return hit


def set_explanation(store: Store, rid: str, text: str) -> dict | None:
    """Keeps the planner's explanation with the routine it saved."""
    return update(store, rid, {"explanation": (text or "").strip()[:3000]})


# ------------------------------------------------------------ the routine's life (ADR 0023)
#
# built → started (the player says "I began") → finished (the days are done) →
# evaluated (the deathmatches recorded after it, read against the ones it was built from).


def status(r: dict) -> str:
    if r.get("evaluation"):
        return "evaluated"
    if r.get("finished_ts"):
        return "finished"
    if r.get("started_ts"):
        return "started"
    return "built"


def start(store: Store, rid: str, when: float | None = None) -> dict | None:
    return update(store, rid, {"started_ts": when or time.time(), "finished_ts": None, "evaluation": None})


def finish(store: Store, rid: str, when: float | None = None) -> dict | None:
    r = get(store, rid)
    if r is None:
        return None
    now = when or time.time()
    patch: dict = {"finished_ts": now}
    if not r.get("started_ts"):
        from .timeline import server_ts

        patch["started_ts"] = server_ts(r.get("created_at")) or now
    return update(store, rid, patch)


def after_candidates(store: Store, r: dict) -> list[dict]:
    """The processed matches recorded after the routine (after it finished, or else after
    it started): what the evaluation reads against the matches it was built from."""
    from . import dossier
    from .timeline import rec_ts, server_ts

    since = r.get("finished_ts") or r.get("started_ts") or server_ts(r.get("created_at")) or 0
    before = set((r.get("based_on") or {}).get("recordings") or [])
    out = []
    for m in dossier._matches(store, window=10_000):
        ts = rec_ts(m["id"]) or 0
        if m["id"] in before or ts < since - 60:
            continue
        out.append({"id": m["id"], "ts": ts, "mode": m["mode"], "duels": m["duels"], "title": m.get("title")})
    return out
