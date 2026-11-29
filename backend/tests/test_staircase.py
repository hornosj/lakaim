"""The staircase converges to the 70.7% point of a known observer, and the
analysis reads the equilibrium from the trace recorded by the browser."""

import math
import random

import pytest

from lakaim import staircase
from lakaim.analyze import analyze
from lakaim.synth import grid_click_session

# the same Faísca configuration as in catalog.ts
FAISCA = {
    "param": "speed",
    "start": 36,
    "min": 8,
    "max": 140,
    "harderIs": "up",
    "step": 1.15,
    "fineStep": 1.06,
    "fineAfter": 4,
    "upAfter": 2,
    "trialTimeoutMs": 2000,
}
CFG = staircase.Config.from_spec(FAISCA)


def observer(threshold: float, slope: float):
    """The chance of success falls with speed (logistic, on the log of the speed)."""

    def p(v: float) -> float:
        return 1.0 / (1.0 + math.exp((math.log(v) - math.log(threshold)) / slope))

    # the 70.7% point: p(v) = 0.707
    v707 = math.exp(math.log(threshold) + slope * math.log(1 / 0.7071 - 1))
    return p, v707


def run(threshold: float, trials: int, seed: int, slope: float = 0.12) -> tuple[staircase.State, list, float]:
    rng = random.Random(seed)
    p, v707 = observer(threshold, slope)
    s = staircase.start(CFG)
    trace = []
    for i in range(trials):
        ok = rng.random() < p(s.value)
        trace.append([i * 600.0, s.value, 1 if ok else 0])
        s = staircase.step(CFG, s, ok)
    return s, trace, v707


@pytest.mark.parametrize("threshold", [20.0, 45.0, 90.0])
def test_converges_to_the_70_percent_point(threshold):
    errors = []
    for seed in range(20):
        s, _, v707 = run(threshold, trials=80, seed=seed)
        eq = staircase.equilibrium(s.reversals)
        assert eq is not None
        errors.append(abs(math.log(eq / v707)))
    # median error below 12% over 20 seeds
    assert sorted(errors)[len(errors) // 2] < math.log(1.12)


def test_stronger_player_settles_faster():
    weak = [staircase.equilibrium(run(25.0, 80, seed)[0].reversals) for seed in range(10)]
    strong = [staircase.equilibrium(run(60.0, 80, seed)[0].reversals) for seed in range(10)]
    assert min(strong) > max(weak)


def test_too_few_trials_has_no_equilibrium():
    s, _, _ = run(45.0, trials=6, seed=1)
    assert staircase.equilibrium(s.reversals) is None


def test_never_leaves_the_bounds():
    s, trace, _ = run(500.0, trials=120, seed=3)  # a player off the scale
    assert max(v for _, v, _ in trace) <= FAISCA["max"]
    s, trace, _ = run(2.0, trials=120, seed=3)
    assert min(v for _, v, _ in trace) >= FAISCA["min"]


def test_analysis_reads_the_equilibrium_from_the_trace():
    s, trace, v707 = run(45.0, trials=70, seed=7)
    session = grid_click_session([15.0, -10.0, 22.0, 5.0])
    session["spec"]["adaptive"] = FAISCA
    session["spec"]["tier"] = "adaptativo"
    session["adaptive_trace"] = trace
    res = analyze(session)
    ad = res["adaptive"]
    assert ad["param"] == "speed" and ad["trials"] == 70
    assert ad["equilibrium"] == pytest.approx(staircase.equilibrium(s.reversals))
    assert res["score"]["equilibrio"] == pytest.approx(ad["equilibrium"])
    assert 0.55 < ad["success_rate_after_convergence"] < 0.85
    assert len(ad["trace"]) == 70


def test_analysis_without_convergence_says_so():
    _, trace, _ = run(45.0, trials=5, seed=7)
    session = grid_click_session([15.0, -10.0, 22.0, 5.0])
    session["spec"]["adaptive"] = FAISCA
    session["adaptive_trace"] = trace
    ad = analyze(session)["adaptive"]
    assert ad["equilibrium"] is None and ad["converged"] is False
