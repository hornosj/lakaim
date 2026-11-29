"""Harness regression (web/scripts/harness.ts): simulated players played the
adaptive Faísca with the browser's real engine.

- The Python staircase replays the browser's TRIAL BY TRIAL and reaches the same
  equilibrium (if either one changes on its own, this breaks).
- A better player settles at a higher speed, with no overlap.
- The success rate after converging stays near the 70.7% of the 2-up-1-down rule.

To regenerate: run `npm run harness` in web/ and copy
sprite/.build/harness/fixture.json to tests/fixtures/faisca_harness.json.
"""

import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import pytest

from lakaim.spec_analysis import adaptive_summary

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "faisca_harness.json").read_text(encoding="utf-8"))
ORDER = ["iniciante", "medio", "bom", "elite"]


def summaries():
    by = defaultdict(list)
    for run in FIXTURE["runs"]:
        by[run["player"]].append((run, adaptive_summary(FIXTURE["spec"], run["trace"])))
    return by


def test_python_replays_the_browser_staircase_exactly():
    for runs in summaries().values():
        for run, ad in runs:
            assert ad["replay_ok"], f"{run['player']} seed {run['seed']}"
            if run["ts_equilibrium"] is None:
                assert ad["equilibrium"] is None
            else:
                assert ad["equilibrium"] == pytest.approx(run["ts_equilibrium"], rel=1e-9)


def test_better_players_settle_at_higher_speeds_without_overlap():
    by = summaries()
    ranges = []
    for name in ORDER:
        eqs = [ad["equilibrium"] for _, ad in by[name]]
        assert all(e is not None for e in eqs), f"{name} did not converge on every seed"
        ranges.append((min(eqs), max(eqs)))
    for (lo_a, hi_a), (lo_b, hi_b) in zip(ranges, ranges[1:]):
        assert hi_a < lo_b


def test_success_after_convergence_is_near_70_percent():
    rates = [ad["success_rate_after_convergence"] for runs in summaries().values() for _, ad in runs]
    assert 0.62 < float(np.mean(rates)) < 0.78
