"""Each measure must recover the property injected into the synthetic session."""

import numpy as np
import pytest

from lakaim.analyze import InvalidSession, analyze
from lakaim.synth import flick_session, tracking_session

YAWS = [15.0, -10.0, 22.0, 5.0, -18.0, 30.0, -4.0, 12.0]


def trials(res):
    return [t for t in res["trials"] if t["killed"]]


def test_reaction_time_is_recovered():
    res = analyze(flick_session(YAWS, reaction_ms=180))
    reactions = [t["reaction_ms"] for t in trials(res)]
    assert np.median(reactions) == pytest.approx(180, abs=15)


def test_clean_flick_has_no_overshoot_or_corrections():
    res = analyze(flick_session(YAWS, overshoot_deg=0.0))
    for t in trials(res):
        assert t["overshoot_deg"] < 0.3
        assert t["corrections"] == 0
        assert t["direction_error_deg"] < 5
        assert t["efficiency"] > 0.95


def test_overshoot_is_recovered_and_counts_a_correction():
    res = analyze(flick_session(YAWS, overshoot_deg=2.5))
    ts = trials(res)
    assert np.median([t["overshoot_deg"] for t in ts]) == pytest.approx(2.5, abs=0.3)
    assert all(t["overshot_edge"] for t in ts)  # 2.5° goes past the edge of a 1.5° target
    assert np.median([t["corrections"] for t in ts]) >= 1


def test_slow_small_correction_still_counts():
    # 1.8° corrected in 140 ms: a ~24°/s peak, below the bout threshold
    res = analyze(flick_session(YAWS, overshoot_deg=1.8, correction_ms=140))
    assert all(t["corrections"] == 1 for t in trials(res))


# The real hand: a sens of 0.028°/count (800 DPI, 0.4 in Valorant) and a tremor
# of ±4 counts, which gives ~10 peaks per second above 6°/s with the hand "still".
REAL = dict(dpc=0.028, hand_noise_counts=4.0)


def test_residual_motion_at_spawn_does_not_hide_the_reaction():
    # the hand is still sliding AWAY from the new target when it spawns
    res = analyze(flick_session(YAWS, reaction_ms=180, residual_deg_s=40, **REAL))
    ts = trials(res)[1:]
    reactions = [t["reaction_ms"] for t in ts]
    assert None not in reactions
    assert np.median(reactions) == pytest.approx(180, abs=15)
    assert not any(t["anticipated"] for t in ts)
    assert np.median([t["direction_error_deg"] for t in ts]) < 10


def test_hand_tremor_is_not_a_correction():
    res = analyze(flick_session(YAWS, overshoot_deg=0.0, **REAL))
    assert [t["corrections"] for t in trials(res)] == [0] * len(YAWS)


def test_slow_correction_counts_through_hand_tremor():
    res = analyze(flick_session(YAWS, overshoot_deg=1.8, correction_ms=140, **REAL))
    assert [t["corrections"] for t in trials(res)] == [1] * len(YAWS)


def test_movement_before_100ms_is_anticipation_not_reaction():
    res = analyze(flick_session(YAWS, reaction_ms=50, **REAL))
    assert all(t["anticipated"] for t in trials(res))
    assert res["summary"]["reaction_ms"]["n"] == 0
    assert res["rates"]["anticipated"] == 1.0


def test_overshoot_discriminates_conditions():
    small = analyze(flick_session(YAWS, overshoot_deg=0.5))["summary"]["overshoot_deg"]["median"]
    large = analyze(flick_session(YAWS, overshoot_deg=3.0))["summary"]["overshoot_deg"]["median"]
    assert large > small + 2.0


def test_jittered_timestamps_do_not_break_the_measures():
    res = analyze(flick_session(YAWS, reaction_ms=200, jitter_ms=0.4))
    assert np.median([t["reaction_ms"] for t in trials(res)]) == pytest.approx(200, abs=25)


def test_kill_time_and_score():
    res = analyze(flick_session(YAWS))
    assert res["score"]["abates"] == len(YAWS)
    assert res["score"]["acerto"] == 1.0


def test_tracking_reversal_lag_is_recovered():
    res = analyze(tracking_session(lag_ms=120))
    lag = res["summary"]["reversal_lag_ms"]["median"]
    assert lag == pytest.approx(120, abs=40)
    # whoever follows with a lag stays BEHIND the target
    assert res["summary"]["lead_deg"]["median"] < 0


def test_smooth_curve_is_not_a_reversal():
    # on the sine the target slows down to a stop: there is no jolt to realign to
    smooth = analyze(tracking_session(lag_ms=120, shape="sine"))
    assert smooth["score"]["mudancas_de_direcao"] == 0
    assert smooth["score"]["realinhamentos_perdidos"] == 0
    sharp = analyze(tracking_session(lag_ms=120))
    assert sharp["score"]["mudancas_de_direcao"] == 11


def test_tracking_lag_discriminates():
    # 30 ms at 40°/s = 1.2° of error, inside the 2.2° target; 250 ms = 10°, outside
    fast = analyze(tracking_session(lag_ms=30))
    slow = analyze(tracking_session(lag_ms=250))
    assert slow["summary"]["reversal_lag_ms"]["median"] > fast["summary"]["reversal_lag_ms"]["median"] + 120
    assert fast["score"]["tempo_na_mira"] > slow["score"]["tempo_na_mira"]
    assert slow["score"]["realinhamentos_perdidos"] == 0  # 250 ms is still less than 350 ms


def test_rejects_unknown_schema():
    s = flick_session(YAWS)
    s["schema"] = 99
    with pytest.raises(InvalidSession):
        analyze(s)
