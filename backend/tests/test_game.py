import datetime as dt

import pytest

from lakaim import game, ruler

DAY = 86400.0
# noon on a Monday in Brasília (15:00 UTC)
MON = dt.datetime(2026, 11, 23, 15, 0, tzinfo=dt.timezone.utc).timestamp()


def rec(at, family="grade", tier="intermediario", metric=120.0, kind="livre", scenario=None, **kw):
    r = {
        "sid": f"s{at:.0f}{family}{kind}{metric}", "at": at, "scenario": scenario or f"{family}-{tier}",
        "family": family, "tier": tier, "kind": kind, "metric": metric,
        "raw_energy": ruler.energy(family, tier, metric) if tier in game.TIERS else None,
        "duration_s": 60.0, "radius_deg": None, "equilibrium": None, "score": {}, "summary": {}, "rates": {},
    }
    r.update(kw)
    return r


def placement(at, level=0.5):
    """All 9 families measured, at the same relative metric (0..1 between the medio and bom personas)."""
    out = []
    for i, f in enumerate(ruler.FAMILIES):
        pts = ruler.load()["table"][f"{f}-intermediario"]["points"]
        lo, hi = pts[1][0], pts[2][0]
        out.append(rec(at + i * 60, family=f, metric=lo + (hi - lo) * level, kind="placement"))
    return out


def test_no_score_until_all_nine_measured():
    recs = placement(MON)[:8]
    p = game.progress(recs, dict(game.DEFAULT_PROFILE), now=MON + 3600)
    assert p["score"] is None
    assert p["placement"]["done"] is False
    assert p["placement"]["missing"] == ["ricochete"]


def test_placement_gives_score_and_rank():
    p = game.progress(placement(MON), dict(game.DEFAULT_PROFILE), now=MON + 3600)
    assert p["placement"]["done"]
    assert 450 <= p["score"] <= 650
    assert p["rank"]["name"] in ("Gold", "Platinum", "Diamond")
    assert len(p["skills"]) == 9 and all(s["energy"] for s in p["skills"])
    assert p["provisional"] is True
    assert any(a["id"] == "avaliado" and a["unlocked"] for a in p["achievements"])


def test_xp_personal_best_and_soft_cap():
    recs = [rec(MON + i * 60, metric=100 + i) for i in range(50)]
    ev = game.xp_events(recs)
    assert ev[0]["xp"] == 10 and not ev[0]["pb"]
    assert ev[1]["xp"] == 15 and ev[1]["pb"]  # personal best
    assert ev[46]["tired"] and ev[46]["xp"] == 7  # after 45 min, half


def test_streak_with_weekly_rest_day():
    today = dt.date(2026, 11, 27)  # Friday
    played = {today - dt.timedelta(days=k) for k in (0, 1, 3, 4)}  # rest day on Wednesday (k=2)
    s = game.streak(played, today)
    assert s["days"] == 4 and s["rest_days"] == ["2026-11-25"]
    assert s["rest_available"] is False
    played2 = {today - dt.timedelta(days=k) for k in (0, 1, 4)}  # two days without: breaks
    assert game.streak(played2, today)["days"] == 2


def test_streak_alive_before_playing_today():
    today = dt.date(2026, 11, 27)
    s = game.streak({today - dt.timedelta(days=1), today - dt.timedelta(days=2)}, today)
    assert s["days"] == 2 and not s["today_done"]


def test_fatigue_from_in_day_drop():
    recs = [rec(MON, metric=180), rec(MON + 60, metric=180), rec(MON + 120, metric=90)]
    f = game.fatigue(recs)
    assert f["level"] >= 0.75 and "rest" in f["message"]
    assert game.fatigue(recs[:2])["level"] == 0


def test_quests_are_stable_for_the_day():
    d = dt.date(2026, 11, 24)
    a = game.quests(d, [], [], False)
    b = game.quests(d, [], [], False)
    assert [q["id"] for q in a] == [q["id"] for q in b]
    assert len({q["id"] for q in a}) == 3
    assert all(q["id"] != "generated" for q in a)


def test_stars_for_generated_maps():
    assert game.stars(0.5, 1.2) == 0
    assert game.stars(0.5, 0.95) == 1
    assert game.stars(0.5, 0.7) == 2
    assert game.stars(0.5, 0.5) == 3


def test_trail_suggests_weakest_first_but_lists_all():
    recs = placement(MON)
    weak = ruler.load()["table"]["fio-intermediario"]["points"][0][0]
    recs.append(rec(MON + 3000, family="fio", metric=weak))
    recs.append(rec(MON + 3100, family="fio", metric=weak))
    recs.append(rec(MON + 3200, family="fio", metric=weak))
    en = game.energies(recs, dict(game.DEFAULT_PROFILE))
    t = game.trail(recs, en)
    assert t["suggested"][0] == "fio"
    assert len(t["units"]) == 9
    assert "the choice is yours" in t["note"]


def test_trail_prova_unlocks_after_three_lessons():
    recs = [rec(MON + i * 60, family="vespa", kind="lesson", metric=0.5) for i in range(3)]
    u = next(u for u in game.trail(recs, game.energies(recs, {}))["units"] if u["family"] == "vespa")
    assert u["prova_ready"] and u["lessons_done"] == 3
    recs.append(rec(MON + 600, family="vespa", kind="prova", metric=0.6))
    u = next(u for u in game.trail(recs, game.energies(recs, {}))["units"] if u["family"] == "vespa")
    assert not u["prova_ready"] and u["crowns"] == 1 and u["lessons_done"] == 0


def test_bench_anchor_shifts_energies():
    recs = placement(MON)
    raw = game.energies(recs, {})["faisca"]
    prof = {"bench": {"energies": {"faisca": raw + 200}, "linked_at": MON + DAY}}
    assert game.energies(recs, prof)["faisca"] == pytest.approx(raw + 200)
    assert game.energies(recs, prof)["grade"] == pytest.approx(game.energies(recs, {})["grade"])
    assert game.progress(recs, prof, now=MON + DAY)["provisional"] is False


def test_league_ranks_by_weekly_evolution_not_score():
    last_week = MON - 3 * DAY
    strong = placement(last_week, level=0.9) + placement(MON + 3600, level=0.92)
    rising = placement(last_week, level=0.1) + placement(MON + 3600, level=0.4)
    lg = game.league([("a", "Strong", strong, {}), ("b", "Rising", rising, {}), ("c", "New", [], {})],
                     me="b", now=MON + 7200)
    names = [r["name"] for r in lg["rows"]]
    assert names == ["Rising", "Strong", "New"]
    assert lg["rows"][0]["me"] is True
    assert lg["rows"][2]["pct"] is None


def test_transferiu_from_next_recording():
    spec = {"id": "gerado-x", "radiusDeg": 0.5, "source": {"recordings": ["rec-1"]}}
    recs = [rec(MON, family=None, tier="gerado", scenario="gerado-x"),
            rec(MON + 60, family=None, tier="gerado", scenario="gerado-x")]
    recordings = [{"id": "rec-1", "at": MON - DAY, "summary": {"reach_ms": 400, "overshoot_deg": 2.0}},
                  {"id": "rec-2", "at": MON + DAY, "summary": {"reach_ms": 360, "overshoot_deg": 2.0}}]
    t = game.transferred(recs, [spec], recordings)
    assert t and t[0]["to"] == "rec-2"
    recordings[1]["summary"]["reach_ms"] = 395
    assert game.transferred(recs, [spec], recordings) == []


def test_rewards_report_what_changed():
    prof = dict(game.DEFAULT_PROFILE)
    recs = placement(MON)
    before = game.progress(recs[:8], prof, now=MON + 3600)
    after = game.progress(recs, prof, now=MON + 3600)
    r = game.rewards(before, after, recs[-1]["sid"])
    assert r["placement_done_now"] and r["score_before"] is None and r["score_after"]
    assert r["xp"] == 20  # 10 for the minute + 10 for the placement
    assert any(a["id"] == "avaliado" for a in r["achievements_new"])
