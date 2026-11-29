"""The KovaaK's maps playable on the site: the library route, looking up a map
by name and the variants the coach creates (create_map_variant)."""

import json

from fastapi.testclient import TestClient

from lakaim import game, server
from lakaim.coach import knowledge, prompts, tools
from lakaim.coach.store import Store


def _a_map(category: str = "Clicking") -> dict:
    return next(m for m in knowledge.raw_maps()["maps"] if m["category"] == category)


def test_find_map_by_id_slug_or_exact_name_ignoring_case():
    m = _a_map()
    assert knowledge.find_map(m["id"])["id"] == m["id"]
    assert knowledge.find_map(m["id"].split(":", 1)[1])["id"] == m["id"]
    assert knowledge.find_map(m["name"].upper())["id"] == m["id"]
    assert knowledge.find_map("map that does not exist") is None
    assert knowledge.find_map("") is None


def test_library_route_serves_every_map_compressed(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path)
    c = TestClient(server.app)
    res = c.get("/api/kovaaks/maps", headers={"accept-encoding": "gzip"})
    assert res.status_code == 200
    assert res.headers.get("content-encoding") == "gzip"
    body = res.json()
    assert len(body["maps"]) == len(knowledge.raw_maps()["maps"]) > 700
    assert {"id", "name", "category", "target", "difficulty", "summary"} <= set(body["maps"][0])
    assert c.get("/api/kovaaks/variants").json() == []


def test_variant_is_stored_once_and_listed(tmp_path, monkeypatch):
    m = _a_map()
    store = Store(tmp_path)
    out = tools.create_map_variant(store, map=m["name"], radius_scale=1.3, speed_scale=0.8,
                                   why="1.4° overshoot on the long targets")
    assert "error" not in out
    v = out["created"]
    assert v["map_id"] == m["id"] and v["radius_scale"] == 1.3 and v["speed_scale"] == 0.8
    assert v["name"].startswith(m["name"])
    again = tools.create_map_variant(store, map=m["id"], radius_scale=1.3, speed_scale=0.8, why="again")
    assert again["created"]["id"] == v["id"] and "already existed" in again["note"]
    assert [x["id"] for x in store.variants()] == [v["id"]]

    monkeypatch.setattr(server, "DATA", tmp_path)
    listed = TestClient(server.app).get("/api/kovaaks/variants").json()
    assert listed[0]["id"] == v["id"]


def test_variant_rejects_unknown_map_out_of_range_and_no_change(tmp_path):
    store = Store(tmp_path)
    assert "not found" in tools.create_map_variant(store, map="Made Up 3000", why="x")["error"]
    m = _a_map()
    assert "out of range" in tools.create_map_variant(store, map=m["name"], radius_scale=3, why="x")["error"]
    assert "out of range" in tools.create_map_variant(store, map=m["name"], duration_s=600, why="x")["error"]
    assert "changes nothing" in tools.create_map_variant(store, map=m["name"], why="x")["error"]
    tr = _a_map("Tracking")
    assert "one target only" in tools.create_map_variant(store, map=tr["name"], targets=3, why="x")["error"]
    assert store.variants() == []


def test_tool_is_offered_to_the_coach_and_the_prompt_says_maps_are_playable(tmp_path):
    names = [t["name"] for t in tools.TOOLS]
    assert "create_map_variant" in names
    assert "create_map_variant" not in [t["name"] for t in tools.GEN_TOOLS]
    content, is_error = tools.run_tool(Store(tmp_path), "create_map_variant",
                                       {"map": _a_map()["name"], "speed_scale": 0.9, "why": "y"})
    assert not is_error and json.loads(content)["created"]["speed_scale"] == 0.9
    assert "Maps tab" in prompts.SYSTEM and "create_map_variant" in prompts.SYSTEM


def test_a_kovaaks_session_counts_for_quests_but_not_for_the_score():
    rec = game.record("20261125-120000-abcdef", {
        "scenario": "kvk-x", "spec": {"family": "vespa", "tier": "kovaaks", "interaction": "track", "durationMs": 60000},
        "score": {"tempo_na_mira": 0.4}, "context": {"kind": "livre"},
    })
    assert rec["raw_energy"] is None
    assert game.GROUP_OF[rec["family"]] == "tracking"
