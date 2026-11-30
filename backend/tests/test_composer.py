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
    {"block": "strafe_heads", "technique": "strafe_follow", "why": "2° behind a strafing head", "seconds": 20},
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
    assert [p["block"] for p in spec["phases"]] == ["micro_static", "timed_flicks", "strafe_heads"]
    assert spec["durationMs"] == 60000 and sum(p["durationMs"] for p in spec["phases"]) == 60000
    micro, timed, transfer = spec["phases"]
    assert micro["accuracyWeighted"] and micro["spawnNear"]["minDeg"] == 2.0
    assert 450 <= timed["lifetimeMs"] <= 900
    assert transfer["motion"]["kind"] == "strafe" and transfer["adaptive"]["param"] == "radius"
    assert transfer["spawn"]["offsets"]  # the duel angles
    # the room fits every phase
    assert spec["box"]["yaw"] >= max(p["box"]["yaw"] for p in spec["phases"])
    assert timed["inspired_by"] == "Cooler TAF"


@pytest.mark.parametrize("change, msg", [
    (lambda p: p["phases"].pop(), "exactly 3 phases"),
    (lambda p: p["phases"].reverse(), "transfer block"),
    (lambda p: p["phases"][0].update(block="nope"), "unknown blocks"),
    (lambda p: p["phases"][1].update(block="micro_static"), "each block only once"),
    (lambda p: p["phases"][0].update(seconds=40), "10–30 s"),
    (lambda p: p["phases"][0].update(technique="arm_control"), "does not train"),
    (lambda p: p["phases"][0].update(why=" "), "say why"),
])
def test_bad_plans_are_refused_with_a_reason(rec, change, msg):
    _, _, rep = rec
    plan = json.loads(json.dumps(PLAN))
    change(plan)
    with pytest.raises(composer.PlanError, match=msg):
        composer.compose(rep["duels"], plan)


def test_the_tool_publishes_once_and_refuses_the_same_drill_again(rec):
    store, rid, _ = rec
    out = tools.compose_scenario(store, rid, **PLAN)
    assert out["scenario_id"].startswith("composto-")
    assert store.generated()[0]["phases"][0]["technique"] == "shot_timing"
    again = tools.compose_scenario(store, rid, **PLAN)
    assert "already has this exact drill" in again["error"]
    other = json.loads(json.dumps(PLAN))
    other["phases"][1]["block"] = "vertical_heads"
    other["phases"][1]["technique"] = "vertical"
    assert "scenario_id" in tools.compose_scenario(store, rid, **other)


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
