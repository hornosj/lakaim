"""As rotas da gamificação: progresso, recompensas, meta, liga e âncora do bench."""

import json

import pytest
from fastapi.testclient import TestClient

from lakaim import bench, players, ruler, server

OWNER = "codigo-do-dono"


def canned(session):
    """Análise de mentira: a fiação das rotas é o que se testa aqui."""
    fam, tier, metric = session["fam"], session["tier"], session["metric"]
    key = ruler.PRIMARY_KEY_OF[fam]
    inter = "track" if key == "tempo_na_mira" else "click"
    return {"scenario": f"{fam}-{tier}", "spec": {"family": fam, "tier": tier, "interaction": inter,
                                                  "durationMs": 40000},
            "score": {key: metric}, "summary": {}, "rates": {}}


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path)
    monkeypatch.setattr(server, "OWNER_CODE_SHA256", players.code_hash(OWNER))
    monkeypatch.setattr(server, "analyze", canned)
    monkeypatch.setattr(server, "start_coach", lambda sid: "off")
    return TestClient(server.app)


def h(code):
    return {"x-lakaim-code": code}


def play(site, code, fam, metric, kind="placement", tier="intermediario"):
    r = site.post("/api/sessions", content=json.dumps({"fam": fam, "tier": tier, "metric": metric,
                                                       "context": {"kind": kind}}), headers=h(code))
    assert r.status_code == 200, r.text
    return r.json()


def mid(fam, level=0.5):
    pts = ruler.load()["table"][f"{fam}-intermediario"]["points"]
    return pts[1][0] + (pts[2][0] - pts[1][0]) * level


def test_placement_then_score_and_rewards(site):
    first = play(site, OWNER, "faisca", mid("faisca"))
    assert first["context"] == {"kind": "placement"}
    assert first["rewards"]["xp"] > 0
    assert site.get("/api/progress", headers=h(OWNER)).json()["score"] is None
    for fam in ruler.FAMILIES[1:]:
        last = play(site, OWNER, fam, mid(fam))
    assert last["rewards"]["placement_done_now"]
    p = site.get("/api/progress", headers=h(OWNER)).json()
    assert p["score"] and p["placement"]["done"] and len(p["skills"]) == 9
    t = site.get("/api/trail", headers=h(OWNER)).json()
    assert len(t["units"]) == 9 and t["note"]


def test_daily_goal(site):
    assert site.post("/api/progress/goal", json={"minutes": 20}, headers=h(OWNER)).status_code == 200
    assert site.get("/api/progress", headers=h(OWNER)).json()["daily_goal"]["minutes"] == 20
    assert site.post("/api/progress/goal", json={"minutes": 7}, headers=h(OWNER)).status_code == 400


def test_league_lists_active_players_only_with_public_fields(site):
    friend = site.post("/api/admin/players", json={"name": "Amigo"}, headers=h(OWNER)).json()
    gone = site.post("/api/admin/players", json={"name": "Saiu"}, headers=h(OWNER)).json()
    site.post(f"/api/admin/players/{gone['id']}/revoke", headers=h(OWNER))
    play(site, friend["code"], "grade", mid("grade"))
    lg = site.get("/api/league", headers=h(friend["code"])).json()
    names = {r["name"] for r in lg["rows"]}
    assert "Amigo" in names and "Saiu" not in names
    me = [r for r in lg["rows"] if r["me"]]
    assert len(me) == 1 and me[0]["name"] == "Amigo"
    assert set(lg["rows"][0]) == {"id", "name", "pct", "score", "week_xp", "me", "position"}


def test_bench_link_and_unlink(site, monkeypatch):
    fake = {"steam_id": "76561197960287930", "energies": {f: (650.0 if f == "faisca" else None)
                                                          for f in ruler.FAMILIES},
            "benches": {"intermediario": {}}, "played": 1}
    monkeypatch.setattr(bench, "fetch_bench", lambda sid: fake)
    r = site.post("/api/bench", json={"account": "76561197960287930"}, headers=h(OWNER))
    assert r.status_code == 200, r.text
    p = site.get("/api/progress", headers=h(OWNER)).json()
    assert p["provisional"] is False and p["bench"]["played"] == 1
    assert site.post("/api/bench", json={"account": "x/y"}, headers=h(OWNER)).status_code == 404
    site.post("/api/bench/unlink", headers=h(OWNER))
    assert site.get("/api/progress", headers=h(OWNER)).json()["provisional"] is True
