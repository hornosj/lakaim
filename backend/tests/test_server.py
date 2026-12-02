import json

from fastapi.testclient import TestClient

from lakaim import server
from lakaim.synth import flick_session


def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path)
    return TestClient(server.app)


def test_post_session_analyzes_and_stores(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    res = c.post("/api/sessions", content=json.dumps(flick_session([12.0, -8.0, 20.0, 6.0])))
    assert res.status_code == 200
    body = res.json()
    assert body["score"]["abates"] == 4
    stored = tmp_path / "sessions" / body["session_id"]
    assert (stored / "session.json").exists()
    assert c.get(f"/api/sessions/{body['session_id']}").json()["scenario"] == "flick"
    assert c.get("/api/sessions").json()[0]["session_id"] == body["session_id"]


def test_access_code_closes_the_api(tmp_path, monkeypatch):
    # codes are now per player (test_players.py); health stays open for Fly
    from lakaim import players

    c = client(tmp_path, monkeypatch)
    monkeypatch.setattr(server, "OWNER_CODE_SHA256", players.code_hash("owner"))
    monkeypatch.setattr(server, "DEMO", False)
    assert c.get("/api/health").status_code == 200
    assert c.get("/api/sessions").status_code == 401
    assert c.get("/api/sessions", headers={"x-lakaim-code": "owner"}).status_code == 200


def test_invalid_session_is_422(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    res = c.post("/api/sessions", content=json.dumps({"schema": 1, "scenario": "flick"}))
    assert res.status_code == 422


def test_a_sce_run_keeps_what_it_would_have_scored_in_kovaaks(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    session = flick_session([12.0, -8.0])
    session["kovaaks_score"] = {"score": 812.5, "exact": False, "notes": ["mbs"], "movementMax": 40, "kills": 2,
                                "hits": 2, "shots": 3, "damage": 200, "junk": {"x": 1}}
    body = c.post("/api/sessions", content=json.dumps(session)).json()
    assert body["kovaaks_score"]["score"] == 812.5 and body["kovaaks_score"]["notes"] == ["mbs"]
    assert "junk" not in body["kovaaks_score"]
    assert c.get(f"/api/sessions/{body['session_id']}").json()["kovaaks_score"]["exact"] is False
