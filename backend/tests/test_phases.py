"""A composed scenario (ADR 0016): the browser engine runs one phase after another
(scenarios.ts phasedScenario) and the analysis splits the session by phase. The
fixture is a bot session of a 3-phase spec (npm run bot -- --spec), 5 s per phase:
static micro flicks with accuracy weighting, 600 ms timed targets, strafing heads
held to kill."""

import gzip
import json
from pathlib import Path

from lakaim.analyze import analyze

FIX = Path(__file__).parent / "fixtures" / "composed_bot.json.gz"


def session():
    return json.loads(gzip.decompress(FIX.read_bytes()))


def test_each_phase_is_analyzed_on_its_own_window():
    s = session()
    out = analyze(s)
    ph = out["phases"]
    assert [p["technique"] for p in ph] == ["braking", "reaction", "strafe_follow"]
    assert [p["start_ms"] for p in ph] == [0, 5000, 10000]
    # every target belongs to exactly one phase, by its spawn time
    assert sum(p["targets"] for p in ph) == len(s["targets"])
    # each phase is read with its own interaction: clicks, then clicks, then hold to kill
    assert ph[0]["score"]["abates"] > 0 and ph[0]["score"]["pontos"] is not None  # accuracy-weighted
    assert "aproveitamento" in ph[2]["score"]
    assert out["score"]["fases"] == 3
    assert out["score"]["abates"] == sum(p["score"]["abates"] for p in ph)


def test_timed_targets_that_expire_are_counted():
    out = analyze(session())
    timed = out["phases"][1]
    assert timed["expired"] == timed["targets"] - timed["score"]["abates"]
    assert timed["expired"] >= 1


def test_target_ids_do_not_collide_across_phases():
    s = session()
    ids = [t["id"] for t in s["targets"]]
    assert len(ids) == len(set(ids))
    assert min(t["id"] for t in s["targets"] if t["spawn_ms"] >= 10000) > 200000
