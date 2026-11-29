"""Measured duels → generated scenario: the scenario's numbers come from the duels."""

import pytest

from lakaim import generator, recording
from lakaim.synth_recording import SynthDuel, write


def duels(tmp_path, moving=False, overshoot=0.0):
    ds = [
        SynthDuel(appear_ms=500 + 2000 * i, world_yaw=y, world_pitch=p,
                  speed=(16.0 if i % 2 else -16.0) if moving else 0.0, reversal_ms=500 if moving else 0.0,
                  visible_ms=1300, overshoot_deg=overshoot if i % 2 else 0.0)
        for i, (y, p) in enumerate([(14, -1), (-6, 0.5), (20, -2), (3, 0), (-12, -1.5), (9, 1)])
    ]
    rep = recording.extract(recording.load(write(tmp_path / "rec", ds, hud=False)))
    return [d.__dict__ for d in rep.duels]


def test_spawns_come_from_the_duels_mirrored(tmp_path):
    ds = duels(tmp_path)
    spec = generator.generate(ds)
    offs = spec["spawn"]["offsets"]
    assert len(offs) == 2 * len(ds)
    for d in ds:
        assert [round(d["offset_yaw"], 2), round(d["head_offset_pitch"], 2)] in offs
        assert [round(-d["offset_yaw"], 2), round(d["head_offset_pitch"], 2)] in offs
    assert generator.validate(spec) == []


def test_static_enemies_make_a_static_scenario(tmp_path):
    spec = generator.generate(duels(tmp_path))
    assert spec["motion"]["kind"] == "static"
    # the real head at a 4° body has a 0.26° radius: smaller than the playable floor in the browser
    assert 0.065 * 4.0 < generator.RADIUS_RANGE[0]
    assert spec["radiusDeg"] == generator.RADIUS_RANGE[0]


def test_big_heads_keep_their_measured_size(tmp_path):
    ds = duels(tmp_path)
    for d in ds:
        d["head_radius_deg"] = 0.9  # close-range duels
    assert generator.generate(ds)["radiusDeg"] == pytest.approx(0.9)


def test_strafing_enemies_make_a_strafe_at_their_speed(tmp_path):
    spec = generator.generate(duels(tmp_path, moving=True))
    assert spec["motion"]["kind"] == "strafe"
    assert spec["motion"]["speed"] == pytest.approx(16.0, rel=0.3)


def test_generated_scenario_adapts_the_target_size_toward_the_real_head(tmp_path):
    spec = generator.generate(duels(tmp_path))
    ad = spec["adaptive"]
    assert ad["param"] == "radius" and ad["harderIs"] == "down"
    # starts bigger than the real head and can reach it
    assert ad["start"] > spec["radiusDeg"] >= ad["min"]


def test_side_switch_period_and_name(tmp_path):
    spec = generator.generate(duels(tmp_path, moving=True), focus="overshoot")
    # the enemies switch sides every 500 ms: the generated strafe range must contain that
    assert spec["motion"]["minMs"] <= 500 <= spec["motion"]["maxMs"]
    assert spec["name"] == "Your duels · past the head"


def test_speed_is_capped_by_the_adaptive_equilibrium(tmp_path):
    spec = generator.generate(duels(tmp_path, moving=True), scores={"faisca_equilibrium": 12.0})
    assert spec["motion"]["speed"] == pytest.approx(0.85 * 12.0, abs=0.1)
    assert any("equilibrium" in r for r in spec["source"]["rules"])


def test_focus_doubles_the_focused_duels(tmp_path):
    ds = duels(tmp_path, overshoot=2.5)
    spec = generator.generate(ds, focus="overshoot")
    assert spec["source"]["focus_duels"] == 3
    assert len(spec["spawn"]["offsets"]) == 2 * (len(ds) + 3)


def test_too_few_duels_is_refused(tmp_path):
    with pytest.raises(generator.NotEnoughDuels):
        generator.generate(duels(tmp_path)[:2])


def test_unknown_focus_is_refused(tmp_path):
    with pytest.raises(ValueError):
        generator.generate(duels(tmp_path), focus="everything-at-once")


def test_validate_catches_broken_specs(tmp_path):
    spec = generator.generate(duels(tmp_path))
    spec["radiusDeg"] = 9
    spec["spawn"]["offsets"].append([500, 0])
    problems = generator.validate(spec)
    assert any("radius" in p for p in problems) and any("outside the area" in p for p in problems)


def test_spawn_points_beyond_the_arena_are_dropped_not_fatal(tmp_path):
    ds = duels(tmp_path)
    ds[0] = {**ds[0], "head_offset_pitch": 33.0}  # a head way above the crosshair (stairs), beyond the ±25° cap
    spec = generator.generate(ds)
    assert all(abs(o[1]) <= spec["box"]["pitch"] for o in spec["spawn"]["offsets"])
    assert len(spec["spawn"]["offsets"]) == 2 * len(ds) - 2
    assert any("beyond the arena" in r for r in spec["source"]["rules"])
    assert generator.validate(spec) == []
