"""The routine's life, KovaaK's runs, the timeline and the side coach's control (ADR 0023)."""

import calendar
import json
import time

import pytest

from lakaim import handmaps, kvk_stats, routine, routine_eval, timeline
from lakaim.coach import knowledge, tools
from lakaim.coach.store import Store

CSV = """Kill #,Timestamp,Bot,Weapon,TTK,Shots,Hits,Accuracy,Damage Done,Damage Possible,Efficiency,Cheated,OverShots
1,19:13:42.282,Target,LG,0.799000s,17,9,0.529412,63.000000,119.000000,0.529412,0,5
2,19:13:43.232,Target,LG,0.650000s,14,9,0.642857,63.000000,98.000000,0.642857,0,3

Weapon,Shots,Hits,Damage Done,Damage Possible,,Sens Scale
LG,31,18,126.0,217.0,

Kills:,2
Deaths:,0
Fight Time:,46.952
Avg TTK:,0.72
Total Overshots:,8
Hit Count:,18
Miss Count:,13
Score:,{score}
Scenario:,VT Pasu Dodge Intermediate
Hash:,abc
Game Version:,3.9.14

Sens Scale:,Valorant
Horiz Sens:,0.3
FOV:,103.0
"""


def _csv(score=900.0):
    return CSV.replace("{score}", str(score))


def _match(store: Store, rid: str, gaps: dict, duels: int = 60):
    d = store.recordings_dir / rid
    d.mkdir(parents=True)
    (d / "meta.json").write_text(json.dumps({"mode": "deathmatch"}))
    tech = {"techniques": [{"technique": t, "name": t, "gap": g, "confidence": "high"} for t, g in gaps.items()]}
    (d / "duels.json").write_text(json.dumps({"duels": [], "summary": {"duels": duels, "first_shot_on_body_rate": 0.5},
                                              "technique": tech, "body": {}}))


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path)


def test_parse_kovaaks_stats_and_skip_duplicates(store):
    name = "VT Pasu Dodge Intermediate - Challenge - 2026.11.22-19.14.41 Stats.csv"
    run = kvk_stats.parse(name, _csv(), tz_offset_min=180)
    assert run["scenario"] == "VT Pasu Dodge Intermediate" and run["score"] == 900.0 and run["kills"] == 2
    assert run["accuracy"] == round(18 / 31, 4) and run["overshots_per_kill"] == 4.0
    assert run["played_at"] == "2026-11-22 19:14:41"
    assert run["ts"] == calendar.timegm(time.strptime("2026-11-22 22:14:41", "%Y-%m-%d %H:%M:%S"))
    with pytest.raises(kvk_stats.StatsError):
        kvk_stats.parse("notes.txt", "x")
    files = [{"name": name, "text": _csv()},
             {"name": name.replace("19.14.41", "20.00.00"), "text": _csv(1000)}]
    assert kvk_stats.import_files(store, files)["added"] == 2
    assert kvk_stats.import_files(store, files) | {} == {"added": 0, "skipped": 2, "errors": [], "total": 2}
    s = kvk_stats.by_scenario(kvk_stats.runs(store))[0]
    assert s["runs"] == 2 and s["first"] == 900 and s["best"] == 1000 and s["change"] == pytest.approx(0.111, abs=1e-3)


def test_timeline_then_and_now(store):
    _match(store, "rec-20261120-100000-aaaaaa", {"shot_timing": 0.9, "braking": 0.8})
    _match(store, "rec-20261121-100000-bbbbbb", {"shot_timing": 0.8, "braking": 0.7})
    _match(store, "rec-20261201-100000-cccccc", {"shot_timing": 0.2, "vertical": 0.8})
    _match(store, "rec-20261202-100000-dddddd", {"shot_timing": 0.3, "vertical": 0.7})
    t = timeline.build(store)
    assert [p["id"] for p in t["matches"]][0] == "rec-20261120-100000-aaaaaa"  # oldest first
    tn = t["then_now"]
    assert "shot_timing" in tn["gone"] and "vertical" in tn["new"]
    assert tn["moved"][0]["technique"] == "shot_timing" and tn["moved"][0]["delta"] < 0


def _routine(store, monkeypatch, based_on):
    monkeypatch.setattr(knowledge, "find_map", lambda ref: {"id": "mapa:vt-pasu", "name": "VT Pasu Dodge Intermediate",
                                                            "subcategory": "Dynamic Clicking", "valorant": "high"}
                        if ref else None)
    monkeypatch.setattr(knowledge, "sce_index", lambda: {})
    monkeypatch.setattr(handmaps, "punish_table", lambda: {})
    blocks = [{"kind": "warmup", "minutes": 4, "map": "VT Pasu Dodge Intermediate"},
              {"kind": "technique", "minutes": 8, "map": "VT Pasu Dodge Intermediate", "technique": "shot_timing"},
              {"kind": "game", "minutes": 10, "task": "one DM"}]
    plan = {"title": "Clicar parado", "focus": [{"technique": "shot_timing", "why": "x"}],
            "days": [{"name": "Dia 1", "blocks": blocks}], "check": {"map": "VT Pasu Dodge Intermediate"}}
    return routine.save(store, routine.check(store, plan, "kovaaks"), {"recordings": based_on}), plan


def test_a_map_for_another_game_or_no_clicking_is_rejected(store, monkeypatch):
    monkeypatch.setattr(knowledge, "sce_index", lambda: {})
    monkeypatch.setattr(handmaps, "punish_table", lambda: {})
    maps = {"fortnite": {"id": "m:f", "name": "patTargetSG TPS Crouch", "valorant": "low", "kovaaks_tags": ["Fortnite"],
                         "subcategory": "Other"},
            "track": {"id": "m:t", "name": "Track", "valorant": "high", "subcategory": "Precise Tracking"}}
    monkeypatch.setattr(knowledge, "find_map", lambda ref: maps.get(ref))
    day = lambda m: {"name": "A", "blocks": [{"kind": "warmup", "minutes": 4, "map": m},  # noqa: E731
                                            {"kind": "technique", "minutes": 8, "map": m},
                                            {"kind": "game", "minutes": 10, "task": "DM"}]}
    plan = {"focus": [{"technique": "shot_timing"}], "check": {"map": "track"}}
    with pytest.raises(routine.RoutineError, match="made for another game"):
        routine.check(store, {**plan, "days": [day("fortnite")]}, "kovaaks")
    with pytest.raises(routine.RoutineError, match="needs clicking"):
        routine.check(store, {**plan, "days": [day("track")]}, "kovaaks")


def test_routine_life_and_evaluation(store, monkeypatch):
    _match(store, "rec-20261120-100000-aaaaaa", {"shot_timing": 0.9})
    _match(store, "rec-20261121-100000-bbbbbb", {"shot_timing": 0.8})
    r, _ = _routine(store, monkeypatch, ["rec-20261120-100000-aaaaaa", "rec-20261121-100000-bbbbbb"])
    assert routine.status(r) == "built"
    t0 = time.mktime(time.strptime("2026-11-22 10:00", "%Y-%m-%d %H:%M"))
    routine.start(store, r["id"], when=t0)
    # KovaaK's runs during the routine
    for i, sc in enumerate((700, 820, 900)):
        store._append(kvk_stats.FILE, {"scenario": "VT Pasu Dodge Intermediate", "played_at": f"x{i}",
                                       "ts": t0 + 3600 * (i + 1), "score": sc, "accuracy": 0.5})
    routine.finish(store, r["id"], when=t0 + 3 * 86400)
    _match(store, "rec-20261126-100000-cccccc", {"shot_timing": 0.3})
    r = routine.get(store, r["id"])
    after = routine.after_candidates(store, r)
    assert [c["id"] for c in after] == ["rec-20261126-100000-cccccc"]
    ev = routine_eval.evaluate(store, r, [c["id"] for c in after])
    assert ev["verdict"] == "worked" and ev["confidence"] == "low"
    assert ev["focus"][0]["trend"] == "better" and ev["errors_gone"] == ["shot_timing"]
    assert ev["kovaaks"]["check"]["first"] == 700 and ev["kovaaks"]["check"]["best"] == 900


def test_side_coach_controls_the_routine(store, monkeypatch):
    _match(store, "rec-20261120-100000-aaaaaa", {"shot_timing": 0.9})
    r, plan = _routine(store, monkeypatch, ["rec-20261120-100000-aaaaaa"])
    out = tools.routine_progress(store, r["id"], "start")
    assert out["routine"]["status"] == "started"
    # an edit the player asked for: the whole plan, checked, the old one kept
    longer = {**plan, "days": [plan["days"][0], {**plan["days"][0], "name": "Dia 2"}]}
    out = tools.edit_routine(store, r["id"], longer, "um dia a mais")
    assert len(out["routine"]["days"]) == 2 and routine.get(store, r["id"])["history"][0]["days"][0]["name"] == "Dia 1"
    assert "evaluate" not in tools.routine_progress(store, r["id"], "evaluate").get("note", "")  # nothing after it
    # browser actions are queued for the chat endpoint
    acts: list = []
    token = tools.CLIENT_ACTIONS.set(acts)
    try:
        assert tools.ask_browser(store, "open_tab", tab="rotina")["queued"] == "open_tab"
        assert "error" in tools.ask_browser(store, "format_disk")
    finally:
        tools.CLIENT_ACTIONS.reset(token)
    assert acts == [{"action": "open_tab", "tab": "rotina", "label": ""}]
    assert "Routine" in tools.player_brief(store)
    assert {"get_routines", "edit_routine", "ask_browser"} <= {t["name"] for t in tools.CHAT_TOOLS}


def test_the_hand_maps_include_clicking_for_shot_timing():
    fs = [{"finding": "arm_past", "defects": {"overflick": 1.0}, "weight": 1.0},
          {"finding": "clicks_early", "defects": {"shoot_through": 1.0}, "weight": 1.0}]
    out = handmaps.rank(fs, 47.0, "arm", k=8)
    assert any("Clicking" in (m["subcategory"] or "") for m in out)
    lows = {m["id"] for m in knowledge.raw_maps()["maps"] if m.get("valorant") == "low"}
    assert not lows & {m["id"] for m in out}
