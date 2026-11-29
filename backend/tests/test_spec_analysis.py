"""The catalog scenarios: each measure recovers what the synthetic session injected."""

import numpy as np
import pytest

from lakaim.analyze import InvalidSession, analyze
from lakaim.synth import grid_click_session, switching_session, track_spec_session

YAWS = [15.0, -10.0, 22.0, 5.0, -18.0, 30.0, -4.0, 12.0, -25.0]


def test_static_click_counts_kills_from_the_previous_kill():
    res = analyze(grid_click_session(YAWS, reaction_ms=180))
    assert res["score"]["abates"] == len(YAWS)
    assert res["score"]["acerto"] == 1.0
    # with 3 targets on screen, the trial starts at the previous kill, not at the spawn
    assert res["summary"]["reaction_ms"]["median"] == pytest.approx(180, abs=15)
    assert res["summary"]["time_to_kill_ms"]["median"] == pytest.approx(180 + 200 + 100, abs=5)
    assert res["category"] == "clicking"


def test_static_click_recovers_overshoot():
    clean = analyze(grid_click_session(YAWS, overshoot_deg=0.0))["summary"]
    over = analyze(grid_click_session(YAWS, overshoot_deg=2.0))["summary"]
    assert clean["overshoot_deg"]["median"] < 0.3
    assert over["overshoot_deg"]["median"] == pytest.approx(2.0, abs=0.3)
    assert over["corrections"]["median"] >= 1


def test_tracking_hold_scores_only_while_holding():
    held = analyze(track_spec_session(lag_ms=30, hold=True))["score"]
    loose = analyze(track_spec_session(lag_ms=30, hold=False))["score"]
    assert held["tempo_na_mira"] == pytest.approx(held["mira_no_alvo"], abs=0.01)
    assert held["mira_no_alvo"] > 0.8
    assert loose["tempo_na_mira"] == 0.0 and loose["mira_no_alvo"] > 0.8


def test_tracking_lag_is_recovered():
    res = analyze(track_spec_session(lag_ms=150))
    assert res["summary"]["reversal_lag_ms"]["median"] == pytest.approx(150, abs=40)
    assert res["summary"]["lead_deg"]["median"] < 0


def test_switching_measures_switch_time_and_efficiency():
    res = analyze(switching_session(YAWS, hp_ms=300, reaction_ms=150, move_ms=200))
    assert res["score"]["abates"] == len(YAWS)
    # the switch: from the previous kill until it starts draining the next one (arrives before the movement ends)
    switch = res["summary"]["switch_ms"]["median"]
    assert 150 + 100 < switch < 150 + 200 + 5
    assert res["summary"]["time_to_kill_ms"]["median"] == pytest.approx(150 + 200 + 300, abs=5)
    assert 0.4 < res["score"]["aproveitamento"] < 0.7


def test_switching_faster_switches_discriminate():
    fast = analyze(switching_session(YAWS, reaction_ms=120, move_ms=150))
    slow = analyze(switching_session(YAWS, reaction_ms=260, move_ms=320))
    assert slow["summary"]["switch_ms"]["median"] > fast["summary"]["switch_ms"]["median"] + 200
    assert fast["score"]["abates_por_minuto"] > slow["score"]["abates_por_minuto"]


def test_invalid_spec_is_rejected():
    s = grid_click_session(YAWS)
    s["spec"]["interaction"] = "explode"
    with pytest.raises(InvalidSession):
        analyze(s)
    s = grid_click_session(YAWS)
    s["spec"]["radiusDeg"] = 0
    with pytest.raises(InvalidSession):
        analyze(s)
