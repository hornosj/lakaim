"""Scenes (humanoid agents, walls, scenery), the player's level and bottleneck, and the
variety rules of the composer."""

import itertools
import math
import json

import pytest

from lakaim import composer, scenes, skill
from lakaim.coach import knowledge

CTX = scenes.SceneCtx(head_r=0.35, strafe_speed=12, switch_ms=700, reaction_ms=240,
                      offsets=[[8, 0], [-8, 0], [15, 1]], level=0.5)


def valid_scenes():
    for lay, beh, mod in itertools.product(scenes.LAYOUTS, scenes.BEHAVIORS, scenes.MODELS):
        sc = {"layout": lay, "behavior": beh, "model": mod, "bots": 2}
        if not scenes.check(sc):
            yield sc


def test_every_valid_combination_compiles_into_a_playable_map():
    n = 0
    for sc in valid_scenes():
        b = scenes.compile_scene(sc, CTX, 20)
        m = b.sce
        n += 1
        assert m["map"]["botSpawns"], sc
        assert m["slots"] and all(set(s["profiles"]) <= set(m["profiles"]) for s in m["slots"]), sc
        assert 0.1 <= b.meta["radiusDeg"] <= 3.5, (sc, b.meta)
        assert b.meta["box"]["yaw"] <= 85 and b.meta["box"]["pitch"] <= 60
        for br in m["map"]["brushes"]:
            assert len(br["v"]) == 8 and all(len(f) == 5 for f in br["f"])
        # spawns behind cover carry the profile that knows which way is out
        for p in m["map"]["botSpawns"]:
            only = p[4]["only"] if len(p) > 4 else None
            assert not only or set(only) <= set(m["profiles"])
        json.dumps(m)  # the spec goes to the browser
    assert n > 60


@pytest.mark.parametrize("bad, why", [
    ({"layout": "open", "behavior": "wide_swing"}, "needs cover"),
    ({"layout": "arena", "behavior": "bounce", "model": "agent"}, "ball"),
    ({"layout": "boxes", "behavior": "still", "model": "head"}, "floating heads"),
    ({"layout": "open", "behavior": "still", "interaction": "track"}, "trains nothing"),
    ({"layout": "open", "behavior": "adad", "bots": 9}, "1 to 6"),
    ({"layout": "moon", "behavior": "adad"}, "layout must be"),
    ({"layout": "open", "behavior": "adad", "distance_m": 90}, "distance_m"),
])
def test_an_impossible_scene_is_refused_with_the_reason(bad, why):
    problems = scenes.check(bad)
    assert any(why in p for p in problems), problems
    with pytest.raises(scenes.SceneError):
        scenes.compile_scene(bad, CTX)


def test_the_agent_stands_like_a_valorant_agent():
    b = scenes.compile_scene({"layout": "open", "behavior": "still"}, CTX)
    ch = next(iter(b.sce["profiles"].values()))["char"]
    head_y = ch["height"] + ch["headRadius"] + ch["headOffset"]
    assert ch["shape"] == "Humanoid"
    assert abs(head_y - scenes.EYE_Y) < 1  # the head at the player's eye height
    # the duel distance comes from the head's angular size in the match (6-25 m)
    assert 600 <= CTX.distance <= 2500
    # the compiled agent is the real one; the level sets where the adaptive scale starts
    # (the bots spread from 0.8 to 1.25 × the duel distance)
    lo, hi = (math.degrees(math.atan2(scenes.AGENT_HEAD_R, CTX.distance * k)) for k in (1.3, 0.8))
    assert lo <= b.meta["radiusDeg"] <= hi
    assert b.meta["adaptive"]["param"] == "scale" and b.meta["adaptive"]["start"] == CTX.start_scale
    w = b.sce["player"]["weapon"]
    assert w["damage"] * w["headMult"] >= ch["health"] > w["damage"] * 3  # one tap to the head, 4 to the body


def test_the_deathmatch_level_sets_where_the_difficulty_starts():
    beg = scenes.compile_scene({"layout": "open", "behavior": "adad"}, scenes.SceneCtx(level=0.0))
    eli = scenes.compile_scene({"layout": "open", "behavior": "adad"}, scenes.SceneCtx(level=1.0))
    assert beg.meta["adaptive"]["start"] > eli.meta["adaptive"]["start"] + 0.8
    assert beg.estimate["at_start"]["beginner"] > eli.estimate["at_start"]["beginner"]
    # a bad last drill starts the next one easier
    worse = scenes.SceneCtx(level=0.5, start_shift=0.4).start_scale
    assert worse > scenes.SceneCtx(level=0.5).start_scale


def test_wide_swings_start_toward_the_gap():
    b = scenes.compile_scene({"layout": "doorway", "behavior": "wide_swing", "bots": 2}, CTX)
    for name, prof in b.sce["profiles"].items():
        spawn_x = [p[0] for p in b.sce["map"]["botSpawns"] if name in (p[4]["only"] if len(p) > 4 else [])]
        assert spawn_x and all((x < 0) == (prof["dodges"][0]["firstDir"] > 0) for x in spawn_x)


def test_bottleneck_speed_vs_precision():
    def rows(**g):
        return [{"technique": k, "gap": v, "confidence": "high"} for k, v in g.items()]

    slow = skill.profile([], rows(reaction=0.9, micro=0.8, commit=0.7, braking=0.2, shot_timing=0.1, vertical=0.2))
    sloppy = skill.profile([], rows(reaction=0.1, micro=0.2, commit=0.2, braking=0.9, shot_timing=0.8, vertical=0.7))
    good = skill.profile([], rows(reaction=0.1, micro=0.1, braking=0.1, shot_timing=0.05))
    assert slow["bottleneck"] == "speed" and "TIME PRESSURE" in slow["advice"]
    assert sloppy["bottleneck"] == "precision"
    assert good["tier"] in ("advanced", "elite") and good["level"] > slow["level"]


def test_drill_ideas_are_buildable_and_vary():
    for idea in knowledge._ideas()["ideas"]:
        b = idea["build"]
        if "block" in b:
            assert b["block"] in composer.BY_ID, idea["id"]
        else:
            assert not scenes.check(b["scene"]), (idea["id"], scenes.check(b["scene"]))
            assert set(idea["trains"]) & set(scenes.trains(b["scene"])), idea["id"]
    speed = knowledge.drill_ideas(["reaction", "commit"], "speed", k=5)
    assert speed[0]["id"] in ("pokeball_frenzy", "ball_spread_timed", "reflex_flicks", "long_flicks", "pokeball_heads",
                              "wide_swings", "gap_runners")
    assert len({json.dumps(i["build"]) for i in speed}) == 5


# ---------------------------------------------------------------- the composer


def duels():
    return [{"flick_deg": 6.0 + i, "head_radius_deg": 0.35, "enemy_speed_deg_s": 11.0, "enemy_reversals": 2,
             "duration_ms": 1500, "reaction_ms": 230.0, "offset_yaw": 8.0 - 2 * i, "head_offset_pitch": 0.5}
            for i in range(8)]


def test_a_plan_with_a_free_scene_closes_the_drill():
    plan = {"name": "x", "phases": [
        {"block": "micro_static", "technique": "braking", "why": "48% past", "seconds": 25},
        {"scene": {"layout": "boxes", "behavior": "crouch_spam", "bots": 2, "headshot_only": True},
         "name": "Crates", "technique": "vertical", "why": "1.5° high", "seconds": 25},
    ]}
    spec = composer.compose(duels(), plan, level=0.7)
    last = spec["phases"][-1]
    assert last["scene"]["map"]["brushes"] and last["block"].startswith("scene:crouch_spam/agent:")
    assert last["scene"]["timelimit"] == 25.0 and last["durationMs"] == 25000
    assert "crouch" in spec["source"]["rules"][-1].lower()
    assert not composer.validate(spec)


def test_two_alike_phases_are_refused():
    plan = {"phases": [
        {"block": "micro_static", "technique": "braking", "why": "a", "seconds": 20},
        {"block": "duel_brake", "technique": "micro", "why": "b", "seconds": 20},
        {"block": "adad_duel", "technique": "strafe_follow", "why": "c", "seconds": 20},
    ]}
    with pytest.raises(composer.PlanError, match="same target and motion"):
        composer.compose(duels(), plan)


def test_a_scene_that_does_not_train_the_technique_is_refused():
    plan = {"phases": [{"scene": {"layout": "open", "behavior": "still"}, "technique": "strafe_follow", "why": "a",
                        "seconds": 40}]}
    with pytest.raises(composer.PlanError, match="does not train"):
        composer.compose(duels(), plan)


def test_a_block_in_the_last_two_drills_rests():
    def drill(*blocks):
        return {"phases": [{"block": b} for b in blocks]}

    recent = [drill("micro_static", "wide_swings"), drill("vertical_heads", "wide_swings")]
    plan = {"phases": [
        {"block": "timed_flicks", "technique": "reaction", "why": "a", "seconds": 25},
        {"block": "wide_swings", "technique": "strafe_follow", "why": "b", "seconds": 25},
    ]}
    with pytest.raises(composer.PlanError, match="rotate"):
        composer.compose(duels(), plan, recent=recent)
    plan["phases"][1] = {"block": "adad_duel", "technique": "strafe_follow", "why": "b", "seconds": 25}
    assert composer.compose(duels(), plan, recent=recent)["phases"][1]["scene"]


@pytest.mark.parametrize("model", ["agent", "head"])
@pytest.mark.parametrize("level", [0.0, 0.5, 1.0])
def test_window_heads_sit_in_the_middle_of_their_window(model, level):
    """Bug of 2026-11-30: floating heads sat ~48 cm below the window (only a sliver showed)."""
    ctx = scenes.SceneCtx(head_r=0.3, level=level)
    m = scenes.compile_scene({"layout": "windows", "behavior": "still", "model": model}, ctx).sce
    ch = next(iter(m["profiles"].values()))["char"]
    # walls with a hole: the window's bottom and top are the pieces' edges right above/below the gap
    for x, plat, z, *_ in m["map"]["botSpawns"]:
        body_c = plat + ch["height"] / 2 + ch["spawnOffset"] + 0.5
        head = body_c + ch["height"] / 2 + ch["headRadius"] + ch["headOffset"]
        pieces = [b for b in m["map"]["brushes"] if b["s"] == 1 and min(v[0] for v in b["v"]) <= x <= max(v[0] for v in b["v"])
                  and min(v[2] for v in b["v"]) < z and max(v[1] for v in b["v"]) < 2000 and min(v[2] for v in b["v"]) > 100]
        inside = [b for b in pieces if min(v[1] for v in b["v"]) < head < max(v[1] for v in b["v"])]
        assert not inside, (model, level, "the head is inside the wall", head)
        below = max((max(v[1] for v in b["v"]) for b in pieces if max(v[1] for v in b["v"]) <= head), default=0)
        above = min((min(v[1] for v in b["v"]) for b in pieces if min(v[1] for v in b["v"]) >= head), default=1e9)
        assert below + ch["headRadius"] <= head <= above - ch["headRadius"], (model, level, below, head, above)
        assert abs(head - (below + above) / 2) < 10


def test_floor_tiles_only_show_their_top():
    m = scenes.compile_scene({"layout": "open", "behavior": "still"}, CTX).sce
    tiles = [b for b in m["map"]["brushes"] if max(v[1] for v in b["v"]) == 0 and min(v[1] for v in b["v"]) == -20]
    assert tiles and all(sum(f[-1] != -2 for f in b["f"]) == 1 for b in tiles)


# ---------------------------------------------------------------- drawn plans (ADR 0019)

FACADE = {
    "structures": [
        {"id": "F", "type": "wall", "x": 0, "z": 14, "w": 12, "h": 5,
         "openings": [{"x": -3.5, "y": 1.2, "w": 1.2, "h": 0.9}, {"x": 0.5, "y": 2.8, "w": 1.0, "h": 0.8},
                      {"x": 4.0, "y": 0, "w": 1.4, "h": 2.4}]},
        {"id": "C", "type": "crate", "x": -2, "z": 9, "w": 1.4, "h": 1.0},
        {"id": "P", "type": "platform", "x": 7, "z": 11, "w": 3, "h": 2.2},
    ],
    "groups": [
        {"model": "head", "behavior": "still", "count": 1, "from": {"opening": "F", "index": 1}},
        {"model": "agent", "behavior": "jiggle", "count": 1, "from": {"edge": "C", "side": "right"}},
        {"model": "agent", "behavior": "crouch_spam", "count": 1, "from": {"on": "P"}},
    ],
    "headshot_only": True,
}


def test_a_drawn_plan_compiles_with_every_anchor():
    b = scenes.compile_scene(FACADE, CTX)
    m = b.sce
    # the facade is cut around its openings: no brush covers the window's centre
    cx, cy, z = 0.5 * 100, (2.8 + 0.4) * 100, 14 * 100 + 15
    assert not any(min(v[0] for v in br["v"]) < cx < max(v[0] for v in br["v"]) and
                   min(v[1] for v in br["v"]) < cy < max(v[1] for v in br["v"]) and
                   min(v[2] for v in br["v"]) <= z <= max(v[2] for v in br["v"]) for br in m["map"]["brushes"])
    assert len(m["slots"]) == 3 and len(m["profiles"]) >= 3
    assert {"vertical", "placement", "reaction", "switching"} <= set(scenes.trains(FACADE))
    assert scenes.is_transfer(FACADE) and scenes.moving_agents(FACADE)
    assert b.meta["adaptive"]["param"] == "scale"


@pytest.mark.parametrize("change, why", [
    (lambda p: p["groups"][1]["from"].update(edge="Z"), "no structure 'Z'"),
    (lambda p: p["groups"][0]["from"].update(index=7), "openings (index"),
    (lambda p: p["groups"].append({"behavior": "wide_swing", "from": {"area": [-2, 2, 8, 10]}}), "needs cover"),
    (lambda p: p["structures"].append({"id": "X", "type": "crate", "x": 0, "z": 0.5}), "z"),
    (lambda p: p["structures"].append({"id": "B", "type": "wall", "x": 0, "z": 4, "w": 30, "h": 6}), "never visible"),
])
def test_a_bad_drawing_is_refused_with_the_reason(change, why):
    import copy

    plan = copy.deepcopy(FACADE)
    change(plan)
    problems = scenes.check(plan, CTX)
    assert any(why in p for p in problems), problems


def test_generators_draw_a_different_plan_every_time():
    for style in scenes.STYLES:
        if style == "open":
            continue
        hashes = {scenes.geometry_hash(scenes.generate(style, CTX, __import__("random").Random(s))) for s in range(8)}
        assert len(hashes) >= 6, style
        for d in scenes.propose(style, CTX, n=3, seed=5):
            assert not scenes.check(d["plan"], CTX) and "P" in d["top_view"]


def test_preview_shows_the_drawing_and_the_difficulty():
    out = scenes.preview(FACADE, CTX)
    assert out["ok"] and "#" in out["top_view"] and len(out["groups"]) == 3
    e = out["expected_success"]
    assert e["easiest"]["beginner"] > e["at_start"]["beginner"] >= e["hardest"]["beginner"]
    assert e["at_start"]["good"] >= e["at_start"]["beginner"]
    bad = scenes.preview({**FACADE, "groups": [{"behavior": "still", "from": {"behind": "nope"}}]}, CTX)
    assert not bad["ok"] and bad["problems"]


def test_the_closing_phase_needs_moving_agents():
    plan = {"phases": [
        {"block": "micro_static", "technique": "braking", "why": "a", "seconds": 25},
        {"scene": {"structures": FACADE["structures"], "groups": [FACADE["groups"][0]]}, "technique": "vertical",
         "why": "b", "seconds": 25},
    ]}
    with pytest.raises(composer.PlanError, match="MOVE"):
        composer.compose(duels(), plan)
    plan["phases"][1]["scene"] = FACADE
    spec = composer.compose(duels(), plan, level=0.7)
    assert spec["phases"][1]["plan"]["groups"] and spec["phases"][1]["adaptive"]["start"] < 1.5


def test_scene_blocks_draw_a_new_place_each_drill():
    plan = {"phases": [{"block": "wide_swings", "technique": "reaction", "why": "a", "seconds": 40}]}
    hashes = {scenes.geometry_hash(composer.compose(duels(), plan)["phases"][0]["plan"]) for _ in range(5)}
    assert len(hashes) >= 4


def test_recent_results_move_the_start():
    from lakaim import skill

    assert skill.start_shift({"finals": [2.2, 2.0, 2.4]}, 1.5) > 0.2  # they ended much bigger: start easier
    assert skill.start_shift({"finals": [0.9, 0.8]}, 1.5) < -0.2
    assert skill.start_shift({"rates": [0.3, 0.4]}, 1.5) > 0.3
    assert skill.start_shift({}, 1.5) == 0.0


def test_deathmatch_outcomes_raise_the_level():
    from lakaim import skill

    rows = [{"technique": "braking", "gap": 0.6, "confidence": "high"}]
    ds = [{"flick_deg": 5, "likely_kill": True, "reaction_ms": 190, "first_shot_on_body": True} for _ in range(12)]
    ds[0]["likely_kill"] = False
    weak = [{**d, "likely_kill": False, "reaction_ms": 320, "first_shot_on_body": False} for d in ds]
    assert skill.profile(ds, rows)["level"] > skill.profile(weak, rows)["level"] + 0.4
    assert skill.profile(ds, rows)["deathmatch_level"] == 1.0
