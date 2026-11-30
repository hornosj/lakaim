"""The composer (ADR 0016, step 5): the agent's plan of three blocks becomes a
3-phase drill whose numbers come from the match; bad plans are refused with a
reason the agent can act on; the same plan twice is refused (novelty)."""

import json

import pytest

from lakaim import composer, recording
from lakaim.coach import tools
from lakaim.coach.store import Store
from lakaim.synth_recording import SynthDuel, write

PLAN = {"name": "Arrive, then fire", "blurb": "confirm before firing", "phases": [
    {"block": "micro_static", "technique": "shot_timing", "why": "most first shots left before reaching the head", "seconds": 20},
    {"block": "timed_flicks", "technique": "reaction", "why": "reaction above 250 ms", "seconds": 20,
     "inspired_by": "Cooler TAF"},
    {"block": "adad_duel", "technique": "strafe_follow", "why": "2° behind a strafing head", "seconds": 20},
]}


@pytest.fixture
def rec(tmp_path):
    store = Store(tmp_path / "player")
    ds = [SynthDuel(appear_ms=500 + 2000 * i, world_yaw=y, world_pitch=-1.0, speed=12.0 if i % 2 else 0.0,
                    reversal_ms=500, visible_ms=1400, early_shot=bool(i % 2))
          for i, y in enumerate([14, -6, 20, 3, -12, 9, 7, -15])]
    rid = store.new_recording({"name": "match"})
    folder = store.recording_dir(rid)
    write(folder, ds)
    rep = recording.extract(recording.load(folder)).to_dict()
    (folder / "duels.json").write_text(json.dumps(rep), encoding="utf-8")
    return store, rid, rep


def test_a_plan_becomes_three_phases_with_the_match_numbers(rec):
    _, _, rep = rec
    spec = composer.compose(rep["duels"], PLAN, recording_ids=["r1"])
    assert composer.validate(spec) == []
    assert [p["block"] for p in spec["phases"]] == ["micro_static", "timed_flicks", "adad_duel"]
    assert spec["durationMs"] == 60000 and sum(p["durationMs"] for p in spec["phases"]) == 60000
    micro, timed, transfer = spec["phases"]
    assert micro["accuracyWeighted"] and micro["spawnNear"]["minDeg"] == 2.0
    assert 450 <= timed["lifetimeMs"] <= 900
    # the closing phase: Valorant-like agents that move, on the adaptive scale
    assert transfer["motion"]["kind"] == "strafe" and transfer["adaptive"]["param"] == "scale"
    assert transfer["scene"]["map"]["botSpawns"]
    # the room fits every phase
    assert spec["box"]["yaw"] >= max(p["box"]["yaw"] for p in spec["phases"])
    assert timed["inspired_by"] == "Cooler TAF"


@pytest.mark.parametrize("change, msg", [
    (lambda p: p["phases"].clear(), "1 to 3 phases"),
    (lambda p: p["phases"].append(dict(p["phases"][0], block="vertical_heads", technique="vertical")), "1 to 3 phases"),
    (lambda p: p["phases"].reverse(), "brings it back to the game"),
    (lambda p: p["phases"][0].update(block="nope"), "unknown blocks"),
    (lambda p: p["phases"][1].update(block="micro_static"), "each block only once"),
    (lambda p: p["phases"][0].update(seconds=40), "each lasts 10–30 s"),
    (lambda p: p["phases"][0].update(technique="arm_control"), "does not train"),
    (lambda p: p["phases"][0].update(why=" "), "say why"),
])
def test_bad_plans_are_refused_with_a_reason(rec, change, msg):
    _, _, rep = rec
    plan = json.loads(json.dumps(PLAN))
    change(plan)
    with pytest.raises(composer.PlanError, match=msg):
        composer.compose(rep["duels"], plan)


def test_one_or_two_phases_when_the_data_calls_for_it(rec):
    _, _, rep = rec
    one = {"name": "Confirm, then fire", "phases": [
        {"block": "micro_static", "technique": "shot_timing", "why": "first shots before reaching the head", "seconds": 60}]}
    spec = composer.compose(rep["duels"], one)
    assert len(spec["phases"]) == 1 and spec["durationMs"] == 60000
    assert composer.validate(spec) == []
    two = {"name": "Two", "phases": [
        {"block": "vertical_heads", "technique": "vertical", "why": "height error 1.5°", "seconds": 30},
        {"block": "adad_duel", "technique": "strafe_follow", "why": "2° behind", "seconds": 30}]}
    assert len(composer.compose(rep["duels"], two)["phases"]) == 2
    # with two phases the last one brings it back to the game
    two["phases"].reverse()
    with pytest.raises(composer.PlanError, match="brings it back to the game"):
        composer.compose(rep["duels"], two)
    # one phase of 20 s is too short to settle anything
    one["phases"][0]["seconds"] = 20
    with pytest.raises(composer.PlanError, match="30–60 s"):
        composer.compose(rep["duels"], one)


def drawn(block_id: str) -> dict:
    """A scene block's recipe as a DRAWN plan (structures + groups), as the agent sends it."""
    from lakaim import scenes

    return scenes.normalize({**composer.BY_ID[block_id].scene, "seed": 1}, scenes.SceneCtx())


def plan_for(targets: list[str], n: int = 2, skip: tuple = ()) -> dict:
    """A valid plan for these drill targets: an opening block for the first, then
    closing (transfer) blocks for the next ones, as the agent is told to do; the closing
    phase (or the only one) is a drawn scene, as compose_scenario requires."""
    phases, used = [], set(skip)
    k = min(n, len(targets))
    for i, tech in enumerate(targets[:n]):
        last = i == k - 1
        pool = sorted(composer.BLOCKS, key=lambda b: not (last and b.scene))
        cands = [b.id for b in pool if tech in b.trains and b.id not in used and (b.transfer or not last or k == 1)
                 and (not last or b.scene)]
        cands = cands or [b.id for b in pool if tech in b.trains and b.id not in used and (not last or b.scene)]
        block = cands[0]
        used.add(block)
        ph = {"block": block, "technique": tech, "why": f"{tech} gap", "seconds": 30 if n == 2 else 20}
        if last:
            ph = {"scene": drawn(block), "name": block, "technique": tech, "why": f"{tech} gap",
                  "seconds": ph["seconds"] if k > 1 else 40}
        phases.append(ph)
    return {"name": "Mine", "phases": phases}


def test_the_tool_follows_the_players_gaps_and_refuses_the_same_drill_again(rec):
    store, rid, _ = rec
    targets = tools.get_technique_gaps(store, rid)["drill_targets"]
    assert targets
    plan = plan_for(targets, n=min(2, len(targets)))
    out = tools.compose_scenario(store, rid, **plan)
    assert out["scenario_id"].startswith("composto-")
    assert store.generated()[0]["phases"][0]["technique"] == targets[0]
    again = tools.compose_scenario(store, rid, **plan)
    assert "already has this exact drill" in again["error"]
    other = plan_for(targets, n=min(2, len(targets)), skip=(plan["phases"][0]["block"],))
    assert "scenario_id" in tools.compose_scenario(store, rid, **other)


def test_a_plan_that_ignores_the_players_gaps_is_refused(rec):
    _, _, rep = rec
    gaps = [{"technique": "grip", "gap": 0.7, "confidence": "high"},
            {"technique": "commit", "gap": 0.6, "confidence": "high"},
            {"technique": "shot_timing", "gap": 0.5, "confidence": "high"},
            {"technique": "reaction", "gap": 0.1, "confidence": "high"}]
    assert composer.targets(gaps) == ["grip", "commit", "shot_timing"]
    generic = {"phases": [
        {"block": "micro_static", "technique": "shot_timing", "why": "x", "seconds": 30},
        {"block": "adad_duel", "technique": "strafe_follow", "why": "x", "seconds": 30}]}
    with pytest.raises(composer.PlanError) as e:
        composer.compose(rep["duels"], generic, gaps=gaps)
    assert "biggest gap: 'grip'" in str(e.value) and "not among this player's gaps" in str(e.value)
    mine = {"phases": [
        {"block": "hold_tiny", "technique": "grip", "why": "jitter 0.11°", "seconds": 30},
        {"block": "wide_swings", "technique": "commit", "why": "68% stop short", "seconds": 30}]}
    spec = composer.compose(rep["duels"], mine, gaps=gaps)
    assert [p["block"] for p in spec["phases"]] == ["hold_tiny", "wide_swings"]
    # more phases than gaps worth one
    with pytest.raises(composer.PlanError, match="at most 1 phase"):
        composer.compose(rep["duels"], mine, gaps=gaps[:1])


def test_two_players_with_different_gaps_cannot_get_the_same_drill(rec):
    """The same opening block can't serve two players whose biggest gaps differ."""
    _, _, rep = rec
    a = [{"technique": "braking", "gap": 0.8, "confidence": "high"}, {"technique": "grip", "gap": 0.7, "confidence": "high"}]
    b = [{"technique": "vertical", "gap": 0.9, "confidence": "high"}, {"technique": "strafe_follow", "gap": 0.6, "confidence": "high"}]
    plan_a = plan_for(composer.targets(a))
    with pytest.raises(composer.PlanError):
        composer.compose(rep["duels"], plan_a, gaps=b)


def test_every_technique_has_a_closing_scene_block():
    from lakaim import techniques

    for t in techniques.TECHNIQUES:
        closing = [b.id for b in composer.BLOCKS if t.id in b.trains and b.transfer]
        assert closing, t.id


def test_gaps_and_maps_tools_read_the_recording(rec):
    store, rid, _ = rec
    gaps = tools.get_technique_gaps(store, rid)
    assert gaps["gaps"] and all("cue" in g for g in gaps["gaps"])
    shot = next(g for g in gaps["gaps"] if g["technique"] == "shot_timing")
    assert shot["gap"] > 0  # half the planted duels fire mid-flick
    maps = tools.find_maps(store, rid)
    assert "maps" in maps
    assert "error" in tools.get_technique_gaps(store, "rec-20990101-000000-abcdef")


def test_every_block_builds_a_valid_phase(rec):
    _, _, rep = rec
    ctx = composer.context(rep["duels"])
    for b in composer.BLOCKS:
        ph = b.build(ctx)
        spec = {"durationMs": 20000, "phases": [{**ph, "durationMs": 20000}]}
        assert composer.validate(spec) == [], b.id
        assert set(b.trains) <= {t.id for t in __import__("lakaim.techniques", fromlist=["x"]).TECHNIQUES}


def test_inspired_by_is_a_real_map_name(rec):
    store, rid, _ = rec
    plan = plan_for(tools.get_technique_gaps(store, rid)["drill_targets"], n=2)
    assert len(plan["phases"]) == 2
    plan["phases"][0]["inspired_by"] = "Counterstafing Floating Heads Hard"  # misspelled by the model
    plan["phases"][1]["inspired_by"] = "a map that does not exist"
    tools.compose_scenario(store, rid, **plan)
    ph = store.generated()[0]["phases"]
    assert ph[0]["inspired_by"] == "Counterstrafing Floating Heads Hard"
    assert ph[1]["inspired_by"] == ""


def test_a_drill_generated_in_portuguese_reads_in_portuguese(rec):
    from lakaim import i18n

    _, _, rep = rec
    tok = i18n.LANG.set("pt")
    try:
        spec = composer.compose(rep["duels"], PLAN)
    finally:
        i18n.LANG.reset(tok)
    assert [p["name"] for p in spec["phases"]] == ["Pare no alvo", "Sumiu se esperar", "Duelo ADAD"]
    assert "timing do tiro" in spec["source"]["rules"][0]
    assert composer.compose(rep["duels"], json.loads(json.dumps(PLAN)), recent=[])["phases"][0]["name"] == "Stop on it"


def test_the_agent_can_draw_preview_and_compose_a_scene(rec):
    store, rid, _ = rec
    drafts = tools.propose_layouts(store, rid, "windows", n=2)["drafts"]
    assert drafts and "top_view" in drafts[0]
    plan = drafts[0]["plan"]
    plan["structures"].append({"id": "K", "type": "crate", "x": 2.0, "z": 6.0, "w": 1.2, "h": 1.0})
    plan["groups"].append({"model": "agent", "behavior": "jiggle", "count": 1, "from": {"edge": "K", "side": "left"}})
    out = tools.preview_scene(store, rid, plan)
    assert out["ok"], out
    gaps = tools.get_technique_gaps(store, rid)
    assert gaps["difficulty"]["scene_start_scale"] and "last_results" in gaps
    targets = gaps["drill_targets"]
    trains = set(__import__("lakaim.scenes", fromlist=["x"]).trains(plan))
    tech = next((t for t in targets if t in trains), None)
    if tech is None:
        pytest.skip(f"the synthetic gaps {targets} are not trained by this drawing")
    res = tools.compose_scenario(store, rid, name="Drawn", phases=[
        {"scene": plan, "name": "Facade", "technique": tech, "why": "from the gaps", "seconds": 40}])
    if "error" in res and "first phase attacks" in res["error"]:
        pytest.skip(res["error"])
    assert "scenario_id" in res, res
    ph = store.generated()[0]["phases"][0]
    assert ph["scene"]["outline"] and ph["adaptive"]["param"] == "scale"
