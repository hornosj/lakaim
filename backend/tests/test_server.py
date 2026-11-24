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


def test_invalid_session_is_422(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    res = c.post("/api/sessions", content=json.dumps({"schema": 1, "scenario": "flick"}))
    assert res.status_code == 422
