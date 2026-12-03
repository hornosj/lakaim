"""Maps for MY hand: from what the hand did wrong to the maps that train exactly that.

The chain (docs/research/technique-biomechanics.md, ADR 0021):

1. The body read (body.py) and, for matches, the technique gaps (techniques.py)
   become **findings**, each tied to one or more motor **defects** (going past,
   trailing a moving target, hesitating, shaky stops...), and each defect to
   the **technique** that fixes it (techniques.py vocabulary).
2. A map is picked for the technique it TRAINS: its technique profile (ADR
   0016), which agrees with the owner's blind labels on 53% of a top 3. A
   simulated profile of what each defect COSTS on each map (`coach/map_punish.json`,
   the human motor model with and without each defect) was measured too; it
   agreed less (37%: in a simulated hand, predicting the target dominates every
   moving map), so it only counts a little.
3. The part of the arm comes from geometry: the map's typical move in cm at THIS
   player's sensitivity (map_sizes.json). Maps that make the failing part work
   come first.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from . import body

PUNISH = Path(__file__).parent / "coach" / "map_punish.json"
MIN_HIT_PCT = 5.0  # a map must cost these defects at least this much (% of performance) to train them

# defect → how a player would call it (for the "why")
DEFECT_SAY = {
    "overflick": "going past the target",
    "heavy_underflick": "stopping well short of the target",
    "no_predict": "trailing behind a moving target (not matching its speed)",
    "over_predict": "betting on where the target will turn",
    "over_confirm": "waiting too long before clicking",
    "shoot_through": "clicking while the crosshair still slides",
    "slow_correction": "slow, late fixes",
    "tension_stop": "braking the flick by tensing (shaky stops)",
    "death_grip": "a tense grip",
    "loose_grip": "a grip too loose for the click",
    "micro_noise": "shaky small fixes",
    "finger_noise": "imprecise finger moves",
    "arm_noise": "imprecise arm moves",
    "flick_noise": "imprecise flicks",
    "vertical": "height errors",
    "slow_reaction": "slow reaction",
    "jerky_pursuit": "jerky following",
}

# technique gap (techniques.py, matches) → defects
GAP_DEFECTS = {
    "braking": {"overflick": 1.0},
    "commit": {"heavy_underflick": 0.7, "micro_noise": 0.3},
    "micro": {"micro_noise": 1.0},
    "shot_timing": {"shoot_through": 1.0},
    "vertical": {"vertical": 1.0},
    "strafe_follow": {"no_predict": 0.8, "slow_correction": 0.4},
    "reaction": {"slow_reaction": 1.0},
    "flick_start": {"flick_noise": 1.0},
    "grip": {"death_grip": 1.0},
}


@lru_cache(maxsize=1)
def punish_table() -> dict:
    return json.loads(PUNISH.read_text(encoding="utf-8")) if PUNISH.exists() else {}


def findings(read: dict | None, gaps: list[dict] | None = None) -> list[dict]:
    """What the hand did wrong, each with the defects it points to (weights) and
    a sentence. Only findings the research showed are readable, or flagged as
    hints, make it here."""
    out: list[dict] = []
    read = read or {}

    def add(fid: str, say: str, defects: dict, weight: float = 1.0):
        out.append({"finding": fid, "say": say, "defects": defects, "weight": round(weight, 2)})

    fl = read.get("flicks") or {}
    parts = read.get("parts") or {}
    weak = parts.get("weakest") if parts.get("kind") != "pursuit" else None
    wv = (parts.get("by_part") or {}).get(weak) if weak else None
    if weak and wv and (wv.get("past") or 0) >= 0.35:
        add(f"{weak}_past", f"{body.PART_SIZE[weak].split(' (')[0].capitalize()} go past the target",
            {"overflick": 1.0, f"{'arm' if weak == 'arm' else 'finger' if weak == 'fingers' else 'flick'}_noise": 0.4}, 1.0)
    elif fl.get("habit") == "past":
        add("flicks_past", "flicks go past the target", {"overflick": 1.0, "tension_stop": 0.2}, 1.0)
    if fl.get("habit") == "short":
        add("flicks_short", "flicks stop well short", {"heavy_underflick": 1.0}, 0.9)
    if (fl.get("two_plus_fixes") or 0) >= 0.3:
        add("many_fixes", "two or more fixes per target", {"micro_noise": 0.7, "flick_noise": 0.5}, 0.8)
    if weak and not any(f["finding"].endswith("_past") for f in out):
        d = {"fingers": {"finger_noise": 0.7, "micro_noise": 0.5}, "wrist": {"flick_noise": 0.7, "micro_noise": 0.3},
             "arm": {"arm_noise": 0.8, "overflick": 0.3}}[weak]
        add(f"{weak}_weak", f"the aim breaks most on {body.PART_SIZE[weak].split(' (')[0]}", d, 0.8)
    rx = read.get("reaction") or {}
    if rx.get("band") == "slow":
        add("slow_reaction", "slower reaction than normal", {"slow_reaction": 1.0}, 0.7)
    ck = read.get("clicks") or {}
    if (ck.get("sliding") or 0) >= 0.3 or (ck.get("before_reaching") or 0) >= 0.3:
        add("click_early", "shots leave before the crosshair is on the target", {"shoot_through": 1.0}, 0.9)
    if (ck.get("hesitating") or 0) >= 0.3:
        add("click_late", "waiting too long on the target before clicking", {"over_confirm": 1.0}, 0.9)
    tk = read.get("tracking") or {}
    if tk.get("pattern") == "behind":
        add("tracking_behind", "the crosshair trails behind moving targets", {"no_predict": 1.0}, 1.0)
    elif tk.get("pattern") == "ahead":
        add("tracking_ahead", "the crosshair bets on the target's turn", {"over_predict": 1.0}, 1.0)
    if (tk.get("turn_ms") or 0) > 350:
        add("late_turns", "slow to come back when the target turns", {"slow_correction": 1.0, "over_predict": 0.3}, 0.8)
    if (tk.get("strafe_gap_in_heads") or 0) > 1.0:
        add("strafe_gap", "the crosshair loses the head on strafing enemies", {"no_predict": 0.8, "slow_correction": 0.5},
            0.9)
    tn = read.get("tension") or {}
    signs = {s.get("sign") for s in tn.get("signs") or []}
    if "shaky_landing" in signs:
        add("shaky_stops", "the hand shakes right after the flick stops (tension hint)", {"tension_stop": 1.0}, 0.6)
    if signs & {"stepped_moves", "tremor_holding"}:
        add("tense_grip", "signs of a tense grip (hint)", {"death_grip": 1.0}, 0.5)
    if tn.get("loose_click"):
        add("loose_click", "the mouse moves on the click (grip hint)", {"loose_grip": 1.0}, 0.5)
    for g in gaps or []:
        d = GAP_DEFECTS.get(g.get("technique"))
        if d and (g.get("gap") or 0) >= 0.5 and g.get("confidence") != "low":
            add(f"gap_{g['technique']}", f"match technique: {g.get('name', g['technique']).lower()}", d,
                0.6 + 0.4 * min(1.0, float(g["gap"])))
    return out


def _defect_weights(fs: list[dict]) -> dict[str, float]:
    w: dict[str, float] = {}
    for f in fs:
        for d, x in f["defects"].items():
            w[d] = w.get(d, 0.0) + x * f["weight"]
    return w


# defect → the technique (techniques.py vocabulary) a map must train to fix it
DEFECT_TECH = {
    "overflick": {"braking": 1.0},
    "tension_stop": {"braking": 0.7, "grip": 0.5},
    "heavy_underflick": {"commit": 1.0},
    "micro_noise": {"micro": 1.0},
    "finger_noise": {"micro": 1.0},
    "shoot_through": {"shot_timing": 1.0},
    "over_confirm": {"shot_timing": 1.0},
    "vertical": {"vertical": 1.0},
    "no_predict": {"strafe_follow": 1.0, "smooth_tracking": 0.6},
    "over_predict": {"strafe_follow": 1.0},
    "slow_correction": {"smooth_tracking": 0.8, "micro": 0.4},
    "death_grip": {"grip": 1.0},
    "loose_grip": {"grip": 1.0},
    "jerky_pursuit": {"smooth_tracking": 1.0},
    "arm_noise": {"arm_control": 1.0},
    "flick_noise": {"flick_start": 1.0},
    "slow_reaction": {"reaction": 1.0},
}
MEASURED_SHARE = 0.2  # how much the simulated profile counts next to the technique profile


@lru_cache(maxsize=1)
def _defect_scale() -> dict[str, float]:
    """What each defect costs on a typical map (median), to read a map's cost relative to it."""
    import statistics

    out: dict[str, float] = {}
    table = punish_table()
    for d in DEFECT_SAY:
        vals = [max(0.0, -v["costs"].get(d, 0.0)) for v in table.values() if v.get("playable", True)]
        out[d] = max(1.0, statistics.median(vals)) if vals else 1.0
    return out


# How close a map is to Valorant's aim (the catalog's `valorant` field): "low" maps are
# never prescribed (the owner, 2026-12-02: a Fortnite third-person shotgun map and an
# Apex glider map in a Valorant routine make no sense); "medium" ones weigh less.
GAME_FIT = {"high": 1.0, "medium": 0.8}
# the techniques whose training depends on the size of the move (which part of the arm
# makes it); the others (shot timing, reaction, reading the target, tracking) do not
PART_TECHS = {"braking", "arm_control", "flick_start", "commit", "micro"}


def rank(fs: list[dict], cm360: float | None, weakest_part: str | None, k: int = 5,
         maps: list[dict] | None = None, playlists_boost: bool = True) -> list[dict]:
    """The catalog maps that TRAIN the techniques behind these defects, fitting
    the failing part of the arm at this sensitivity; at most two per subcategory.

    What a map trains comes from its technique profile (techniques.py vocabulary,
    0–3, ADR 0016), the profile that agrees best with the owner's blind labels
    (53% of a top 3 against 37% for the simulated "what costs points" profile:
    in a simulated hand, predicting the target dominates every moving map, which
    is not how a player thinks of a map). The simulated profile still counts a
    little (MEASURED_SHARE). The body part comes from geometry: the map's typical
    move, in cm at this player's sensitivity (map_sizes.json)."""
    if not fs:
        return []
    w = _defect_weights(fs)
    tech_w: dict[str, float] = {}
    for d, x in w.items():
        for t, y in DEFECT_TECH.get(d, {}).items():
            tech_w[t] = tech_w.get(t, 0.0) + x * y
    if not tech_w:
        return []
    t_total = sum(tech_w.values())
    d_total = sum(w.values()) or 1.0
    table = punish_table()
    scale = _defect_scale() if table else {}
    if maps is None:
        from .coach import knowledge

        maps = knowledge.raw_maps().get("maps", [])
    try:
        from .coach import knowledge

        sce = knowledge.sce_index()
    except Exception:  # noqa: BLE001 - the index is optional
        sce = {}
    scored = []
    for m in maps:
        prof = m.get("techniques") or {}
        if not prof:
            continue
        row = table.get(m["id"])
        if row is not None and not row.get("playable", True):
            continue  # the engine cannot run it well enough for a player to train on it
        if (sce.get(m["id"]) or {}).get("player_moves"):
            continue  # Lakaim does not move the player: those maps play differently here
        if m.get("valorant") == "low":
            continue  # made for another game (Fortnite, Apex, third person, Lightning Gun): not the player's aim
        top3 = set(m.get("technique_top3") or [])
        trains = sum(x * (prof.get(t, 0) / 3.0) * (1.25 if t in top3 else 1.0) for t, x in tech_w.items()) / t_total
        best_t = max(tech_w, key=lambda t: tech_w[t] * prof.get(t, 0) * (1.25 if t in top3 else 1.0))
        if prof.get(best_t, 0) < 2:
            continue  # the map does not really train any of the player's techniques
        measured = 0.0
        if row:
            measured = sum(x * min(3.0, max(0.0, -row["costs"].get(d, 0.0)) / scale.get(d, 1.0)) / 3.0
                           for d, x in w.items()) / d_total
        fit, fit_class = 1.0, 1
        dem = body.map_demand(m["id"], cm360) if cm360 else None
        if weakest_part and dem and best_t in PART_TECHS:
            # the map must make the failing part work: a fingers map does not train arm moves
            fit_class = 2 if dem["trains"] == weakest_part else 1 if dem["big_moves_need"] == weakest_part else 0
            fit = (0.25, 0.7, 1.0)[fit_class]
        elif weakest_part:
            fit_class = 2  # shot timing, reaction, reading the target: any move size trains them
        pop = 1.0 + (0.1 * min(3, len(m.get("playlists") or [])) if playlists_boost else 0.0)
        game = GAME_FIT.get(m.get("valorant"), 1.0)
        score = ((1 - MEASURED_SHARE) * trains + MEASURED_SHARE * measured) * fit * pop * game
        defect = max((d for d in w if best_t in DEFECT_TECH.get(d, {})), key=lambda d: w[d], default=None)
        scored.append((fit_class, score, m, best_t, defect, dem, row))
    # maps that make the failing part work come first, then by how well they train the techniques
    scored.sort(key=lambda x: (-x[0], -x[1]))
    # every technique the player needs gets its maps: take turns, the heaviest technique first
    # (before, the arm gate let tracking and switching maps fill the list and a shot-timing
    # player got no clicking map at all; the owner noticed, 2026-12-02)
    queues: dict[str, list] = {}
    for x in scored:
        queues.setdefault(x[3], []).append(x)
    turns = sorted(queues, key=lambda t: -tech_w.get(t, 0.0))
    ordered = []
    while any(queues[t] for t in turns):
        for t in turns:
            if queues[t]:
                ordered.append(queues[t].pop(0))
    out, per_sub = [], {}
    from . import techniques

    for _, score, m, best_t, defect, dem, row in ordered:
        sub = m.get("subcategory", "")
        if per_sub.get(sub, 0) >= 2:
            continue
        per_sub[sub] = per_sub.get(sub, 0) + 1
        tname = techniques.BY_ID[best_t].name if best_t in techniques.BY_ID else best_t
        cost = -row["costs"].get(defect, 0.0) if row and defect else None
        out.append({
            "name": m["name"], "id": m["id"], "subcategory": sub, "difficulty": m.get("difficulty"),
            "trains": best_t, "trains_name": tname, "trains_weight": m["techniques"].get(best_t),
            "punishes": DEFECT_SAY.get(defect, defect) if defect else None, "defect": defect,
            "measured_cost_pct": round(cost, 1) if cost is not None else None,
            "why": f"it trains {tname.split(' (')[0].lower()}, the fix for "
                   f"{DEFECT_SAY.get(defect, 'this') if defect else 'this'}",
            "at_player_sens": dem, "score": round(score, 3),
        })
        if len(out) >= k:
            break
    return out


def for_read(read: dict | None, gaps: list[dict] | None = None, k: int = 4) -> dict | None:
    """The findings and the maps for a body read (and a match's technique gaps)."""
    fs = findings(read, gaps)
    if not fs:
        return None
    cm = (read or {}).get("cm_per_360")
    weak = ((read or {}).get("parts") or {}).get("weakest")
    return {"findings": [{"finding": f["finding"], "say": f["say"]} for f in fs],
            "maps": rank(fs, cm, weak, k=k)}
