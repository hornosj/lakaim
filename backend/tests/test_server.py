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
    c = client(tmp_path, monkeypatch)
    monkeypatch.setattr(server, "ACCESS_CODE", "segredo-da-demo")
    assert c.get("/api/access").json() == {"required": True, "ok": False}
    assert c.get("/api/health").status_code == 200  # o health fica aberto para o Fly
    assert c.get("/api/sessions").status_code == 401
    assert c.post("/api/chat", json={"message": "oi"}).status_code == 401
    assert c.get("/api/sessions", headers={"x-lakaim-code": "errado"}).status_code == 401
    ok = {"x-lakaim-code": "segredo-da-demo"}
    assert c.get("/api/access", headers=ok).json() == {"required": True, "ok": True}
    assert c.get("/api/sessions", headers=ok).status_code == 200


def test_without_access_code_the_api_is_open(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    assert c.get("/api/access").json() == {"required": False, "ok": True}
    assert c.get("/api/sessions").status_code == 200


def test_invalid_session_is_422(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    res = c.post("/api/sessions", content=json.dumps({"schema": 1, "scenario": "flick"}))
    assert res.status_code == 422
