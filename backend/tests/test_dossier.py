"""The dossier (every match read together) and the routine's checks (ADR 0022)."""

import json

import pytest

from lakaim import dossier, routine
from lakaim.coach import tools
from lakaim.coach.store import Store


def _match(store: Store, rid: str, *, gaps: dict, arm=(8, 0.0), wrist=(25, 0.4), mode=None, duels=60, signs=()):
    d = store.recordings_dir / rid
    d.mkdir(parents=True)
    (d / "meta.json").write_text(json.dumps({"name": rid, **({"mode": mode} if mode else {})}))
    body = {"cm_per_360": 40.0,
            "parts": {"by_part": {"arm": {"moves": arm[0], "share": 0.2, "past": 0.5, "short": 0.3, "fixed": 0.8,
                                          "clean": arm[1]},
                                  "wrist": {"moves": wrist[0], "share": 0.8, "past": 0.2, "short": 0.2, "fixed": 0.4,
                                            "clean": wrist[1]}}},
            "flicks": {"moves": 30, "past": 0.4, "short": 0.2, "two_plus_fixes": 0.3, "habit": "past"},
            "reaction": {"median_ms": 240, "n": 30, "band": "normal"},
            "clicks": {"clicks": 40, "before_reaching": 0.5},
            "tension": {"level": "some" if signs else "none", "signs": [{"sign": s, "rate": 0.4} for s in signs]}}
    tech = {"techniques": [{"technique": t, "name": t, "gap": g, "confidence": "high", "evidence": []}
                           for t, g in gaps.items()]}
    (d / "duels.json").write_text(json.dumps({"duels": [], "summary": {"duels": duels, "reaction_ms": 240},
                                              "technique": tech, "body": body}))


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path)


def test_not_ready_says_what_is_missing(store):
    _match(store, "rec-20261201-100000-aaaaaa", gaps={"braking": 0.8})
    d = dossier.build(store)
    assert not d["ready"] and d["missing"] == {"matches": 2, "duels": 90}


def test_pools_matches_and_counts_where_a_weakness_showed_up(store):
    # braking is bad in all three matches; shot timing only in one
    _match(store, "rec-20261201-100000-aaaaaa", gaps={"braking": 0.9, "shot_timing": 0.1}, mode="deathmatch")
    _match(store, "rec-20261201-110000-bbbbbb", gaps={"braking": 0.7, "shot_timing": 0.9}, mode="deathmatch",
           signs=("shaky_landing",))
    _match(store, "rec-20261201-120000-cccccc", gaps={"braking": 0.8, "shot_timing": 0.1}, mode="competitive",
           signs=("shaky_landing",))
    d = dossier.build(store)
    assert d["ready"] and d["matches"] == 3 and d["duels"] == 180
    assert d["modes"] == {"competitive": 1, "deathmatch": 2}
    first = d["gaps"][0]
    assert first["technique"] == "braking" and first["seen_in"] == 3 and first["of"] == 3 and first["consistent"]
    timing = next(g for g in d["gaps"] if g["technique"] == "shot_timing")
    assert timing["seen_in"] == 1 and not timing["consistent"]
    # the arm made 8 moves per match: alone too few to call; pooled (24) it is the weakest part
    assert d["hand"]["parts"]["by_part"]["arm"]["moves"] == 24
    assert d["hand"]["parts"]["weakest"] == "arm"
    # a tension hint counts when it came back in more than one match
    assert d["hand"]["tension"]["signs"] == [{"sign": "shaky_landing", "matches": 2}]
    assert dossier.build(store, "deathmatch")["matches"] == 2


def test_routine_check_rejects_what_the_site_cannot_play(store, monkeypatch):
    from lakaim.coach import knowledge

    maps = {"vt pasu": {"id": "mapa:vt-pasu", "name": "VT Pasu"}, "pw tracking": {"id": "mapa:pw", "name": "PW Tracking"}}
    monkeypatch.setattr(knowledge, "find_map", lambda ref: maps.get((ref or "").lower()))
    monkeypatch.setattr(knowledge, "sce_index", lambda: {})
    from lakaim import handmaps

    monkeypatch.setattr(handmaps, "punish_table", lambda: {"mapa:pw": {"playable": False, "costs": {}}})
    day = {"name": "A", "blocks": [{"kind": "warmup", "minutes": 4, "map": "VT Pasu"},
                                   {"kind": "technique", "minutes": 8, "map": "VT Pasu", "technique": "braking"},
                                   {"kind": "game", "minutes": 10, "task": "one DM, stop on the head"}]}
    plan = {"title": "T", "focus": [{"technique": "braking", "why": "past in 3 of 3"}], "days": [day],
            "check": {"map": "VT Pasu", "how": "first and last"}}
    clean = routine.check(store, plan)
    assert clean["days"][0]["minutes"] == 22 and clean["check"]["map_id"] == "mapa:vt-pasu"
    with pytest.raises(routine.RoutineError, match="not in the catalog"):
        routine.check(store, {**plan, "check": {"map": "Made Up"}})
    with pytest.raises(routine.RoutineError, match="does not run well"):
        routine.check(store, {**plan, "check": {"map": "PW Tracking"}})
    bad_drill = {"name": "B", "blocks": [day["blocks"][0], {"kind": "drill", "minutes": 5, "drill_id": "composto-x"}]}
    with pytest.raises(routine.RoutineError, match="was not generated"):
        routine.check(store, {**plan, "days": [bad_drill]})
    # saved, read back, explained
    item = routine.save(store, clean, {"matches": 3})
    assert routine.latest(store)["id"] == item["id"]
    assert routine.set_explanation(store, item["id"], "texto")["explanation"] == "texto"
    assert routine.latest(store)["explanation"] == "texto"


def test_save_routine_tool_reports_the_reason(store):
    out = tools.save_routine(store, {"days": []})
    assert out["error"].startswith("routine rejected: days")


def test_the_same_match_uploaded_twice_counts_once(store):
    for rid in ("rec-20261201-100000-aaaaaa", "rec-20261201-110000-bbbbbb"):
        _match(store, rid, gaps={"braking": 0.8})
        meta = store.recordings_dir / rid / "meta.json"
        meta.write_text(json.dumps({"local_session": "valorant_2026-12-01_15-37-38"}))
    assert dossier.build(store)["matches"] == 1
