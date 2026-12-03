"""The body read recovers the property planted in a synthetic session."""

import math

import numpy as np

from lakaim import body
from lakaim.analyze import analyze
from lakaim.kinematics import from_mouse
from lakaim.segments import movement_bouts
from lakaim.synth import flick_session

# dpc 0.01 at 800 DPI: 3.15° per cm on the pad (114 cm/360)
DPCM = 0.01 * 800 / 2.54
SMALL = [2.5, -2.0, 3.0, -2.8, 2.2, -3.2, 2.7, -2.4]  # < 1.2 cm: fingers
MEDIUM = [8.0, -9.0, 10.0, -7.5, 11.0, -8.5, 9.5, -10.5]  # 2.4–3.5 cm: wrist
BIG = [25.0, -28.0, 30.0, -26.0, 27.0, -29.0, 31.0, -24.0]  # 7.6–9.8 cm: arm


def _interleave(*lists):
    out = []
    for xs in zip(*lists):
        out.extend(xs)
    return out


def _yaw_targets(rel):
    """Targets placed relative to the previous one (the synth flicks from target to target)."""
    cur, out = 0.0, []
    for r in rel:
        cur += r
        out.append(cur)
    return out


def test_body_part_bands_follow_the_pad_centimetres():
    assert body.part_of(1.0) == "fingers"
    assert body.part_of(3.0) == "wrist"
    assert body.part_of(9.0) == "arm"
    assert body.deg_per_cm({"dpi": 800, "deg_per_count": 0.01}) == np.float64(DPCM) or math.isclose(
        body.deg_per_cm({"dpi": 800, "deg_per_count": 0.01}), DPCM)
    assert body.deg_per_cm({"dpi": None, "deg_per_count": 0.01}) is None


def test_misses_on_big_moves_point_at_the_arm():
    rel = _interleave(SMALL, MEDIUM, BIG)
    yaws = _yaw_targets(rel)
    over = [2.0 if abs(r) >= 20 else 0.0 for r in rel]  # only the arm-sized flicks go past
    res = analyze(flick_session(yaws, overshoot_deg=over))
    parts = res["body"]["parts"]
    assert parts["by_part"]["arm"]["past"] > 0.8
    assert parts["by_part"]["wrist"]["past"] < 0.2
    assert parts["weakest"] == "arm"


def test_no_dpi_means_no_body_parts():
    s = flick_session(_yaw_targets(_interleave(MEDIUM, BIG)))
    s["settings"]["dpi"] = 0
    res = analyze(s)
    assert res["body"]["parts"] is None
    assert res["body"]["missing"] == "dpi"
    assert res["body"]["reaction"]["band"] in ("fast", "normal")


def test_reaction_bands():
    assert body.reaction([170, 175, 172])["band"] == "fast"
    assert body.reaction([300, 310, 290])["band"] == "slow"
    assert body.reaction([210, 220])["band"] if body.reaction([210, 220]) else True


def _session_from_yaw(yaw: np.ndarray, clicks=None, dpc=0.01):
    from lakaim.synth import _client, _settings, _to_mouse

    return {"schema": 1, "scenario": "flick", "duration_ms": float(len(yaw)), "settings": _settings(dpc),
            "client": _client(), "mouse": _to_mouse(yaw, np.zeros_like(yaw), dpc, 0.0), "clicks": clicks or [],
            "targets": [], "target_path": []}


def _flicks_then(after: np.ndarray, n: int = 10) -> np.ndarray:
    """n flicks of 12° (min-jerk, 200 ms), each followed by `after` (deg offsets) and a rest."""
    out = []
    cur = 0.0
    for i in range(n):
        d = 12.0 if i % 2 == 0 else -12.0
        k = np.linspace(0, 1, 200)
        mj = k ** 3 * (10 - 15 * k + 6 * k * k)
        out.extend(cur + d * mj)
        cur += d
        out.extend(cur + after)
        out.extend([cur] * 300)
    return np.array(out)


def test_a_shaky_stop_after_the_flick_is_a_tension_hint():
    t = np.arange(220)
    shake = 0.35 * np.sin(2 * math.pi * 12 * t / 1000.0) * np.exp(-t / 120.0)  # 12 Hz wobble dying out
    calm = _flicks_then(np.zeros(220))
    shaky = _flicks_then(shake)
    kin_c = from_mouse(np.array(_session_from_yaw(calm)["mouse"], float), 0.01, float(len(calm)))
    kin_s = from_mouse(np.array(_session_from_yaw(shaky)["mouse"], float), 0.01, float(len(shaky)))
    mc = body.moves_from_bouts(kin_c, movement_bouts(kin_c))
    ms = body.moves_from_bouts(kin_s, movement_bouts(kin_s))
    rc, _ = body._shaky_landings(kin_c, mc)
    rs, _ = body._shaky_landings(kin_s, ms)
    assert rc is not None and rc < 0.2
    assert rs is not None and rs >= body.HINT_SHAKY


def test_stepped_slow_moves_are_a_tension_hint():
    # a slow steady move: 2 counts every ms (smooth) vs 6 counts every 3 ms (in steps)
    # (both start with a fast flick that shows the mouse polls at 1000 Hz)
    T = 3000
    flick = [[float(t), 20.0, 0.0] for t in range(1, 101)]
    smooth = np.array(flick + [[float(t), 2.0, 0.0] for t in range(400, T)])
    steps = np.array(flick + [[float(t), 6.0, 0.0] for t in range(400, T) if t % 3 == 0])
    for m, expect in ((smooth, False), (steps, True)):
        kin = from_mouse(m, 0.01, float(T))
        r = body._stepped(kin, m)
        assert r is not None
        assert (r >= body.HINT_STEPPED) == expect


def test_a_mouse_that_jumps_on_the_click_is_a_loose_grip_hint():
    T = 6000
    rows = [[float(t), 0.0, 0.0] for t in range(1, T, 1)]
    clicks = []
    for k in range(10):
        t0 = 300 + k * 500
        clicks.append([float(t0), "down", -1])
        for j in range(8, 20):  # ~0.6 mm push right after the press, at 800 DPI
            rows[t0 + j][2] += 2.0
    m = np.array(rows)
    mm, n = body._click_push_mm(m, clicks, 800.0, float(T))
    assert n == 10 and mm > body.HINT_CLICK_PUSH_MM
    m2 = np.array([[float(t), 0.0, 0.0] for t in range(1, T)])
    mm2, _ = body._click_push_mm(m2, clicks, 800.0, float(T))
    assert mm2 < 0.05


def test_match_moves_use_the_head_landing():
    duels = [{"flick_deg": 10.0, "landing_along_deg": 0.8, "head_radius_deg": 0.3, "corrections": 1},
             {"flick_deg": 10.0, "landing_along_deg": -0.8, "head_radius_deg": 0.3, "corrections": 1},
             {"flick_deg": 10.0, "landing_along_deg": 0.0, "head_radius_deg": 0.3, "corrections": 0}]
    ms = body.moves_from_duels(duels)
    assert [m.past for m in ms] == [True, False, False]
    assert [m.short for m in ms] == [False, True, False]


def test_since_last_reports_real_changes_only():
    yaws = _yaw_targets(_interleave(MEDIUM, BIG))
    before = analyze(flick_session(yaws, overshoot_deg=2.0))
    after = analyze(flick_session(yaws, overshoot_deg=0.0))
    res = body.since_last({**before, "session_id": "old"}, after)
    keys = {c["key"]: c for c in res["changes"]}
    assert res["previous"] == "old"
    assert keys["flicks_past"]["better"] and keys["flicks_past"]["after"] < keys["flicks_past"]["before"]
    # the same session twice: nothing to celebrate
    same = body.since_last({**after, "session_id": "old"}, after)
    assert same["changes"] == []
    assert body.since_last(None, after) is None


def test_facts_speak_in_counts_and_centimetres_not_degrees():
    rel = _interleave(SMALL, MEDIUM, BIG)
    res = analyze(flick_session(_yaw_targets(rel), overshoot_deg=[2.0 if abs(r) >= 20 else 0.0 for r in rel]))
    text = " ".join(body.facts(res["body"]))
    assert "°" not in text and "deg" not in text
    assert "of 8" in text and "cm" in text
    assert "arm" in text


def test_map_demand_turns_a_map_into_a_body_part_at_the_players_sens():
    sizes = body.map_sizes()
    assert sizes, "map_sizes.json is missing (web/scripts/humanbot/mapsizes.ts)"
    mid, m = next((k, v) for k, v in sizes.items() if v.get("median_deg"))
    slow = body.map_demand(mid, 160)
    fast = body.map_demand(mid, 10)
    assert slow["typical_move_cm"] > fast["typical_move_cm"]
    order = {"fingers": 0, "wrist": 1, "arm": 2}
    assert order[slow["trains"]] >= order[fast["trains"]]
