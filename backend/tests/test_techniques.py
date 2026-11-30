"""Technique measures inside each duel (recording._technique) and the gap
diagnosis (techniques.py): each planted habit shows up in the right technique."""

from lakaim import recording, techniques
from lakaim.synth_recording import SynthDuel, write


def duels_of(tmp_path, **kw):
    base = dict(world_pitch=-1.0, body_deg=4.0)
    ds = [SynthDuel(appear_ms=500 + 2000 * i, world_yaw=y, **{**base, **kw})
          for i, y in enumerate([12.0, -8.0, 16.0, -10.0, 9.0, -14.0])]
    rep = recording.extract(recording.load(write(tmp_path / "rec", ds, hud=False)))
    return rep, rep.to_dict()


def test_clean_flicks_start_straight_and_land_on_the_head(tmp_path):
    rep, _ = duels_of(tmp_path)
    assert len(rep.duels) == 6
    for d in rep.duels:
        assert d.direction_error_deg is not None and d.direction_error_deg < 10
        assert abs(d.landing_along_deg) < 1.0
        assert d.corrections is not None and d.corrections <= 1
        assert d.peak_speed_deg_s > 25


def test_overshoot_lands_past_the_head_and_raises_the_braking_gap(tmp_path):
    clean = {r["technique"]: r for r in duels_of(tmp_path / "a")[1]["technique"]["techniques"]}
    rep, out = duels_of(tmp_path / "b", overshoot_deg=2.5)
    assert all(d.landing_along_deg > 1.0 for d in rep.duels)
    over = {r["technique"]: r for r in out["technique"]["techniques"]}
    assert over["braking"]["gap"] > clean["braking"]["gap"]
    assert over["braking"]["gap"] >= 0.8


def test_an_early_shot_is_fired_before_reaching_and_while_sliding(tmp_path):
    rep, out = duels_of(tmp_path, early_shot=True)
    assert all(d.shot_before_reach for d in rep.duels if d.shot_before_reach is not None)
    assert max(d.shot_rel_speed_deg_s for d in rep.duels) > 20
    top = {r["technique"]: r for r in out["technique"]["techniques"]}
    assert top["shot_timing"]["gap"] >= 0.5


def test_the_hand_at_rest_is_measured(tmp_path):
    rep, _ = duels_of(tmp_path)
    assert rep.hold["mouse_hz"] and rep.hold["mouse_hz"] > 100
    assert "still_s" in rep.hold


def test_diagnose_ranks_gaps_and_flags_a_coarse_mouse():
    duels = [{"reaction_ms": 300, "anticipated": False, "landing_along_deg": 2.0, "head_radius_deg": 0.2,
              "overshoot_deg": 2.5, "shot_before_reach": True, "shot_rel_speed_deg_s": 80,
              "landing_pitch_deg": 0.1, "shot_pitch_deg": 0.1, "head_offset_pitch": 0.0, "flick_deg": 3.0}
             for _ in range(25)]
    out = techniques.diagnose(duels, {"mouse_hz": 125.0})
    ids = [r["technique"] for r in out["techniques"]]
    gaps = {r["technique"]: r["gap"] for r in out["techniques"]}
    assert gaps["braking"] == 1.0 and gaps["shot_timing"] == 1.0 and gaps["reaction"] == 1.0
    assert gaps["vertical"] == 0.0 and gaps["placement"] == 0.0
    assert ids.index("vertical") > ids.index("braking")
    # the shot speed is kinematic: at 125 Hz its confidence drops
    st = next(r for r in out["techniques"] if r["technique"] == "shot_timing")
    assert st["confidence"] == "medium"
    assert out["notes"] and "125 Hz" in out["notes"][0]


def test_every_technique_says_how_to_train_it():
    for t in techniques.TECHNIQUES:
        assert t.cue and t.mistake and t.trains_with and t.skills
        assert t.signature or t.measured_in == ("trainer",)
        for m in t.signature:
            assert m.good != m.poor
