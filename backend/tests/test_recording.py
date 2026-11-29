"""Valorant recording → duels: each measurement recovers what was planted, and the
fake enemies (wide strip, fixed HUD) are left out."""

import pytest

from lakaim import recording
from lakaim.synth_recording import SynthDuel, write

DUELS = [
    SynthDuel(appear_ms=500, world_yaw=14.0, world_pitch=-1.0, reaction_ms=210),
    SynthDuel(appear_ms=2500, world_yaw=-6.0, world_pitch=0.5, reaction_ms=190),
    SynthDuel(appear_ms=4500, world_yaw=20.0, world_pitch=-2.0, reaction_ms=230),
    SynthDuel(appear_ms=6500, world_yaw=2.0, world_pitch=0.0, reaction_ms=200),
]


def report(tmp_path, duels=DUELS, **kw):
    return recording.extract(recording.load(write(tmp_path / "rec", duels, **kw)))


def test_finds_each_duel_and_drops_the_fakes(tmp_path):
    rep = report(tmp_path)
    assert len(rep.duels) == len(DUELS)
    assert rep.dropped_hud + rep.dropped_static >= 1  # the fixed HUD icon (it sits in Valorant's bottom bar)
    # the wide strip doesn't even become a candidate (wrong shape)
    assert all(d.body_height_deg > 1 for d in rep.duels)


def test_appear_times_and_flick_angles_are_recovered(tmp_path):
    rep = report(tmp_path)
    for d, s in zip(rep.duels, DUELS):
        assert d.t_appear_ms == pytest.approx(s.appear_ms, abs=10)
    # the first one: the camera is at 0,0; the head ~14° to the right
    first = rep.duels[0]
    assert first.offset_yaw == pytest.approx(14.0, abs=0.3)
    assert first.flick_deg == pytest.approx(14.0, abs=1.2)


def test_reaction_is_recovered(tmp_path):
    rep = report(tmp_path)
    for d, s in zip(rep.duels, DUELS):
        assert d.reaction_ms == pytest.approx(s.reaction_ms, abs=25)
        assert not d.anticipated


def test_crosshair_placement_error_is_the_head_height(tmp_path):
    # enemy in the center, 3° below: the head is below the crosshair (negative error)
    rep = report(tmp_path, [SynthDuel(appear_ms=500, world_yaw=8.0, world_pitch=-3.0, body_deg=4.0)], hud=False)
    head = -3.0 + 4.0 * (0.5 - 0.09)
    assert rep.duels[0].head_offset_pitch == pytest.approx(head, abs=0.3)


def test_shot_on_target_and_likely_kill(tmp_path):
    rep = report(tmp_path, [SynthDuel(appear_ms=500, world_yaw=10.0, world_pitch=0.0, visible_ms=550)], hud=False)
    d = rep.duels[0]
    assert d.first_shot_ms == pytest.approx(200 + 180 + 15, abs=10)
    assert d.first_shot_on_body is True
    assert d.likely_kill is True


def test_enemy_strafe_speed_is_measured_in_the_world(tmp_path):
    moving = [SynthDuel(appear_ms=500, world_yaw=10.0, world_pitch=0.0, speed=18.0, reversal_ms=400, visible_ms=1500)]
    rep = report(tmp_path, moving, hud=False)
    d = rep.duels[0]
    # the camera follows them, but their speed in the world is still ~18°/s
    assert d.enemy_speed_deg_s == pytest.approx(18.0, rel=0.25)
    assert d.enemy_reversals >= 2


def test_enemy_side_switch_period_is_recovered(tmp_path):
    # switches direction every 550 ms: pixel and count jaggedness must not become a switch
    moving = [SynthDuel(appear_ms=500, world_yaw=10.0, world_pitch=0.0, speed=14.0, reversal_ms=550, visible_ms=2400)]
    d = report(tmp_path, moving, hud=False).duels[0]
    period = d.duration_ms / max(d.enemy_reversals, 1)
    assert period == pytest.approx(550, rel=0.25)


def test_big_flicks_do_not_invent_side_switches(tmp_path):
    # big flicks and overshoot: the crosshair turns fast while the enemy is on screen
    ds = [
        SynthDuel(appear_ms=500 + 2200 * i, world_yaw=y, world_pitch=p, speed=14.0 * (-1) ** i, reversal_ms=550,
                  visible_ms=1400, reaction_ms=r, overshoot_deg=o)
        for i, (y, p, r, o) in enumerate([(14, -1, 230, 0), (-6, 0.5, 190, 1.5), (20, -2, 260, 0), (3, 0, 200, 2.0)])
    ]
    for d in report(tmp_path, ds).duels:
        # 1400 ms switching every 550 ms: 2 switches (accepts 1 to 3 because of the window edge)
        assert 1 <= d.enemy_reversals <= 3, (d.t_appear_ms, d.enemy_reversals)


def test_following_a_strafing_enemy_is_not_overshoot(tmp_path):
    # following a moving enemy is not going past the head: the reference is the head NOW
    moving = [SynthDuel(appear_ms=500, world_yaw=12.0, world_pitch=0.0, speed=14.0, reversal_ms=550, visible_ms=1400)]
    assert report(tmp_path, moving, hud=False).duels[0].overshoot_deg < 0.5
    over = [SynthDuel(appear_ms=500, world_yaw=12.0, world_pitch=0.0, speed=14.0, reversal_ms=550, visible_ms=1400,
                      overshoot_deg=2.0)]
    assert report(tmp_path / "b", over, hud=False).duels[0].overshoot_deg == pytest.approx(2.0, abs=0.6)


def test_overshoot_is_recovered(tmp_path):
    rep = report(tmp_path, [SynthDuel(appear_ms=500, world_yaw=16.0, world_pitch=0.0, overshoot_deg=2.0)], hud=False)
    assert rep.duels[0].overshoot_deg == pytest.approx(2.0, abs=0.5)


def test_summary(tmp_path):
    s = report(tmp_path).to_dict()["summary"]
    assert s["duels"] == len(DUELS)
    assert 180 <= s["reaction_ms"] <= 240
    # the side is relative to the CROSSHAIR at the moment of the duel: after the 1st (14°),
    # the 2nd (-6°) is on the left, the 3rd (20°) on the right and the 4th (2°) on the left
    assert s["side_right_rate"] == pytest.approx(0.5)


def test_report_is_json_serializable(tmp_path):
    import json

    json.dumps(report(tmp_path).to_dict())


# ------------------------------------------------- diagnosis (2026-11-25)
# The first real match gave 0 duels without saying why: recorder 0.2.0's screen
# capture stopped at 4.7 s of 303 s (ACCESS_LOST when entering exclusive
# fullscreen) and the mouse recorded on its own. These tests reproduce that match.

LONG = 40_000.0  # a "long" match: the coverage diagnosis only applies from 30 s on


def codes(rep):
    return [p["code"] for p in rep.problems]


def test_a_healthy_recording_has_no_problems(tmp_path):
    assert report(tmp_path).problems == []


def test_screen_that_stopped_is_named_with_the_fix(tmp_path):
    rep = report(tmp_path, total_ms=LONG, screen_until_ms=4_700, app_version="0.2.0",
                 game_window_mode="fullscreen", enemy_color="yellow")
    assert codes(rep)[0] == "screen_stopped"
    msg = rep.problems[0]["message"]
    assert "stopped at 5 s of 40 s" in msg
    assert "0.3.0" in msg and "exclusive fullscreen" in msg
    assert rep.quality["screen_coverage"] < 0.2


def test_new_recorder_with_gaps_points_to_borderless(tmp_path):
    rep = report(tmp_path, total_ms=LONG, screen_until_ms=4_700, app_version="0.3.0",
                 stats_extra={"reopens": 7, "last_error": "DuplicateOutput: E_ACCESSDENIED"})
    assert codes(rep)[0] == "screen_gaps"
    assert "E_ACCESSDENIED" in rep.problems[0]["message"] and "borderless window" in rep.problems[0]["message"]


def _hist(peak_deg: float) -> list[int]:
    h = [0] * 36
    h[int(peak_deg // 10)] = 5000
    h[0] = 50  # a bit of red from the map
    return h


def test_no_color_seen_near_the_range_blames_the_calibration(tmp_path):
    rep = report(tmp_path, enemies=False, hud=False, desktop_strip=False, enemy_color="yellow",
                 stats_extra={"hue_hist": _hist(44), "enemy_hue_range": [48, 66]})
    assert codes(rep) == ["no_color_seen"]
    msg = rep.problems[0]["message"]
    assert "No yellow outline" in msg and "45°" in msg and "calibration" in msg


def test_no_color_seen_far_from_the_range_asks_for_the_game_setting(tmp_path):
    rep = report(tmp_path, enemies=False, hud=False, desktop_strip=False, enemy_color="yellow",
                 stats_extra={"hue_hist": _hist(125), "enemy_hue_range": [48, 66]})
    msg = rep.problems[0]["message"]
    assert "different color" in msg and "Accessibility" in msg


def test_only_wide_boxes_are_not_people(tmp_path):
    rep = report(tmp_path, enemies=False, hud=False, desktop_strip=True)
    # the strip is cut either as Valorant HUD (it sits over the kill banner) or by its shape
    assert rep.boxes > 0 and rep.candidates == 0
    assert rep.dropped_shape + rep.dropped_static + rep.dropped_busy == rep.boxes
    assert codes(rep) == ["no_person_shape"]


def test_few_duels_says_how_many_are_needed(tmp_path):
    rep = report(tmp_path, DUELS[:2])
    assert codes(rep) == ["few_duels"] and "at least 4" in rep.problems[0]["message"]


def test_box_angles_use_the_screen_width_of_each_frame(tmp_path):
    # 2560 px monitor; screen_stats (as in the old recorder) says 1920
    rep = report(tmp_path, [DUELS[0]], hud=False, width=2560, stats_width=1920)
    assert rep.duels[0].offset_yaw == pytest.approx(14.0, abs=0.3)


def test_screen_spots_lit_while_the_camera_turns_are_masked_as_hud():
    import numpy as np

    from lakaim.recording import _static_mask

    n = 1000
    t = np.repeat(np.arange(n, dtype=float), 2)  # two boxes per frame
    x = np.empty(2 * n)
    y = np.empty(2 * n)
    x[0::2], y[0::2] = 500.0, -350.0  # kill feed: same spot in every frame
    x[1::2] = np.linspace(-700, 700, n)  # an enemy sweeping across the screen as the camera turns
    y[1::2] = 40.0
    sw = np.full(2 * n, 1920.0)
    turning = np.full(2 * n, 120.0)
    drop = _static_mask(t, x, y, sw, turning)
    assert drop[0::2].all()
    assert drop[1::2].mean() < 0.05
    # an enemy held at the crosshair while tracking is never masked
    x[1::2], y[1::2] = 10.0, -20.0
    assert not _static_mask(t, x, y, sw, turning)[1::2].any()
    # with the camera still there is nothing to learn from
    assert not _static_mask(t, x, y, sw, np.zeros(2 * n)).any()



def _box(t, cx, cy, w, h, cells=10, sw=1920.0):
    return [t, 0, cx, cy, w, h, cy - h / 2, cells, sw]


def test_valorant_hud_zones_and_flooded_frames():
    import numpy as np

    from lakaim.recording import _hud_and_busy

    e = np.array([
        _box(1.0, 700, -400, 40, 30),  # kill feed, top right
        _box(1.0, -850, -420, 10, 10),  # minimap
        _box(1.0, 500, 350, 80, 60),  # the weapon in hand
        _box(1.0, 20, 300, 60, 60),  # the kill banner's skull
        _box(1.0, -60, -40, 30, 90),  # an enemy near the crosshair
        _box(2.0, -60, -40, 30, 90, cells=400),  # the scoreboard floods frame 2
    ])
    hud, busy = _hud_and_busy(e, 1080 / 1920)
    assert hud.tolist() == [True, True, True, True, False, False]
    assert busy.tolist() == [False, False, False, False, False, True]


def test_pieces_of_one_outline_become_one_box():
    import numpy as np

    from lakaim.recording import _merge_pieces

    e = np.array([
        _box(1.0, 0, -40, 30, 50),  # head and torso
        _box(1.0, 4, 30, 26, 60),  # legs, just below
        _box(1.0, 400, 0, 30, 90),  # another enemy, far to the side
        _box(2.0, 0, 0, 30, 90),
    ])
    m = _merge_pieces(e)
    assert len(m) == 3
    one = m[(m[:, 0] == 1.0) & (np.abs(m[:, 2]) < 50)][0]
    assert one[5] == 125 and one[6] == -65 and one[7] == 20  # height 125 (−65..60), top −65, cells summed


def _rows(t0, t1, yaw, pitch=0.0, step=5.0):
    import numpy as np

    t = np.arange(t0, t1, step)
    z = np.zeros(len(t))
    # t, ax, ay, ahead, hdeg, wdeg, world_yaw, world_pitch
    return np.column_stack([t, z, z, z, z + 2, z + 1, z + yaw, z + pitch])


def test_an_enemy_that_reappears_nearby_is_the_same_sighting():
    from lakaim.recording import DuelReport, _sightings

    rep = DuelReport()
    out = _sightings([
        _rows(0, 300, yaw=10.0),
        _rows(500, 900, yaw=12.0),  # back 200 ms later, 2° away: behind cover
        _rows(950, 1200, yaw=40.0),  # someone else, far away
        _rows(3000, 3300, yaw=12.5),  # same place, but much later: a new duel
    ], rep)
    assert [len(s) for s in out] == [140, 50, 60] and rep.rejoined == 1


def test_a_duel_needs_the_crosshair_to_come_close():
    from lakaim.recording import Duel, _engaged

    base = dict(t_appear_ms=0, duration_ms=500, offset_yaw=5, offset_pitch=0, head_offset_pitch=0, flick_deg=5,
                head_radius_deg=0.2, body_height_deg=3.0, enemy_speed_deg_s=0, enemy_reversals=0, reaction_ms=200,
                anticipated=False, reach_ms=None, first_shot_ms=None, first_shot_on_body=None, overshoot_deg=None,
                likely_kill=False)
    assert _engaged(Duel(**base, closest_deg=1.2))  # within half a body (1.5°)
    assert not _engaged(Duel(**base, closest_deg=4.0))  # never aimed at it: scenery, death cam
    assert not _engaged(Duel(**base))  # unknown


def test_the_two_sides_of_a_thin_outline_become_one_box():
    import numpy as np

    from lakaim.recording import _merge_pieces

    e = np.array([
        _box(1.0, 37.5, -4.5, 9, 63),  # left side of a far enemy
        _box(1.0, 73.5, -4.5, 9, 63),  # right side, same height, 27 px apart
        _box(1.0, 300, -4.5, 9, 63),  # a lamp post far to the side: not part of it
    ])
    m = _merge_pieces(e)
    assert len(m) == 2
    one = m[np.argmin(np.abs(m[:, 2] - 55))]
    assert one[4] == 45 and one[5] == 63
