"""Each player with their own coach: one player's data never shows up for another."""

import json

import pytest
from fastapi.testclient import TestClient

from lakaim import players, server
from lakaim.synth import flick_session

YAWS = [15.0, -10.0, 22.0, 5.0, -18.0, 30.0]
OWNER_CODE = "test-owner-code"


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path)
    monkeypatch.setattr(server, "OWNER_CODE_SHA256", players.code_hash(OWNER_CODE))
    monkeypatch.setattr(server, "OWNER_NAME", "João")
    monkeypatch.setattr(server, "DEMO", False)
    return TestClient(server.app)


def as_(code):
    return {"x-lakaim-code": code}


def new_friend(site, name="Friend"):
    r = site.post("/api/admin/players", json={"name": name}, headers=as_(OWNER_CODE))
    assert r.status_code == 200, r.text
    return r.json()


def test_codes_are_stored_only_as_hashes(site, tmp_path):
    friend = new_friend(site)
    raw = (tmp_path / "players.json").read_text(encoding="utf-8")
    assert friend["code"] not in raw and OWNER_CODE not in raw
    assert players.code_hash(friend["code"]) in raw


def test_each_player_sees_only_their_own_sessions(site):
    friend = new_friend(site)
    mine = site.post("/api/sessions", content=json.dumps(flick_session(YAWS)), headers=as_(OWNER_CODE)).json()
    theirs = site.post("/api/sessions", content=json.dumps(flick_session(YAWS)), headers=as_(friend["code"])).json()
    owner_list = [s["session_id"] for s in site.get("/api/sessions", headers=as_(OWNER_CODE)).json()]
    friend_list = [s["session_id"] for s in site.get("/api/sessions", headers=as_(friend["code"])).json()]
    assert owner_list == [mine["session_id"]]
    assert friend_list == [theirs["session_id"]]
    # not even by the direct id
    assert site.get(f"/api/sessions/{mine['session_id']}", headers=as_(friend["code"])).status_code == 404


def test_memory_chat_and_generated_are_separate(site, tmp_path):
    friend = new_friend(site)
    owner = players.Registry(tmp_path).resolve(OWNER_CODE)
    owner_dir = players.Registry(tmp_path).folder(owner.id)
    (owner_dir / "memory.jsonl").write_text(json.dumps({"at": "x", "text": "owner's secret"}) + "\n", encoding="utf-8")
    assert site.get("/api/memory", headers=as_(friend["code"])).json() == []
    assert site.get("/api/memory", headers=as_(OWNER_CODE)).json()[0]["text"] == "owner's secret"
    assert site.get("/api/scenarios/generated", headers=as_(friend["code"])).json() == []


def test_no_code_wrong_code_and_revoked_code_are_refused(site):
    friend = new_friend(site)
    assert site.get("/api/sessions").status_code == 401
    assert site.get("/api/sessions", headers=as_("guess")).status_code == 401
    assert site.post(f"/api/admin/players/{friend['id']}/revoke", headers=as_(OWNER_CODE)).status_code == 200
    assert site.get("/api/sessions", headers=as_(friend["code"])).status_code == 401


def test_only_the_owner_manages_players(site):
    friend = new_friend(site)
    assert site.post("/api/admin/players", json={"name": "x"}, headers=as_(friend["code"])).status_code == 403
    assert site.get("/api/admin/players", headers=as_(friend["code"])).status_code == 403
    listed = site.get("/api/admin/players", headers=as_(OWNER_CODE)).json()
    assert {p["name"] for p in listed} == {"João", "Friend"}
    assert "code" not in json.dumps(listed) or all("code_sha256" not in p for p in listed)


def test_access_says_who_you_are(site):
    friend = new_friend(site, "Pedro")
    me = site.get("/api/access", headers=as_(friend["code"])).json()
    assert me["ok"] and me["player"]["name"] == "Pedro" and me["player"]["owner"] is False
    assert site.get("/api/access").json() == {"required": True, "ok": False, "player": None, "guests": True}


def test_owner_inherits_the_old_loose_data(tmp_path, monkeypatch):
    # data from before players existed, loose in the root
    (tmp_path / "sessions" / "20261124-100000-aaaaaa").mkdir(parents=True)
    (tmp_path / "memory.jsonl").write_text('{"at":"x","text":"old"}\n', encoding="utf-8")
    monkeypatch.setattr(server, "DATA", tmp_path)
    monkeypatch.setattr(server, "OWNER_CODE_SHA256", players.code_hash(OWNER_CODE))
    c = TestClient(server.app)
    assert c.get("/api/memory", headers=as_(OWNER_CODE)).json()[0]["text"] == "old"
    assert not (tmp_path / "memory.jsonl").exists()


def test_guests_have_a_daily_coach_limit(site, monkeypatch):
    friend = new_friend(site)
    monkeypatch.setattr(server, "GUEST_LLM_PER_DAY", 2)
    monkeypatch.setenv("LAKAIM_ANTHROPIC_CONNECTION", "conn")
    from lakaim.coach import agent

    monkeypatch.setattr(agent, "chat", lambda store, text, session_id=None, **kw: type("R", (), {"text": "ok", "tool_calls": []})())
    codes = [site.post("/api/chat", json={"message": "hi"}, headers=as_(friend["code"])).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    # the owner has no cap
    assert all(site.post("/api/chat", json={"message": "hi"}, headers=as_(OWNER_CODE)).status_code == 200 for _ in range(3))


def test_local_dev_without_owner_stays_open(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path)
    monkeypatch.setattr(server, "OWNER_CODE_SHA256", "")
    c = TestClient(server.app)
    assert c.get("/api/access").json()["required"] is False
    assert c.get("/api/sessions").status_code == 200


@pytest.fixture
def demo_site(site, monkeypatch):
    monkeypatch.setattr(server, "DEMO", True)
    return site


def test_no_code_enters_the_empty_demo_account(demo_site):
    mine = demo_site.post("/api/sessions", content=json.dumps(flick_session(YAWS)), headers=as_(OWNER_CODE)).json()
    me = demo_site.get("/api/access").json()
    assert me["ok"] and me["player"]["demo"] is True and me["player"]["owner"] is False
    assert demo_site.get("/api/sessions").json() == []  # starts empty: the owner's data is not there
    theirs = demo_site.post("/api/sessions", content=json.dumps(flick_session(YAWS))).json()
    assert [s["session_id"] for s in demo_site.get("/api/sessions").json()] == [theirs["session_id"]]
    assert theirs["session_id"] not in [s["session_id"] for s in demo_site.get("/api/sessions", headers=as_(OWNER_CODE)).json()]
    assert mine["session_id"] != theirs["session_id"]


def test_demo_is_a_guest_and_a_wrong_code_is_still_refused(demo_site):
    assert demo_site.get("/api/sessions", headers=as_("guess")).status_code == 401
    assert demo_site.get("/api/admin/players").status_code == 403
    listed = demo_site.get("/api/admin/players", headers=as_(OWNER_CODE)).json()
    demo = [p for p in listed if p["demo"]]
    assert len(demo) == 1 and not demo[0]["owner"]
    # revoking the demo account in the Players panel turns the demo off
    assert demo_site.post(f"/api/admin/players/{demo[0]['id']}/revoke", headers=as_(OWNER_CODE)).status_code == 200
    assert demo_site.get("/api/sessions").status_code == 401
    assert demo_site.get("/api/access").json()["ok"] is False


# ------------------------------------------------- accounts per browser (ADR 0017)

@pytest.fixture
def guest_site(site, monkeypatch):
    monkeypatch.setattr(server, "GUESTS", True)
    monkeypatch.setattr(server, "_guest_ips", {})
    return site


def test_each_browser_gets_an_account_of_its_own(guest_site):
    mine = guest_site.post("/api/sessions", content=json.dumps(flick_session(YAWS)), headers=as_(OWNER_CODE)).json()
    a = guest_site.post("/api/guest").json()
    b = guest_site.post("/api/guest").json()
    assert a["code"] != b["code"] and a["player"]["id"].startswith("guest-")
    me = guest_site.get("/api/access", headers=as_(a["code"])).json()
    assert me["ok"] and me["player"]["guest"] is True and me["player"]["owner"] is False
    sa = guest_site.post("/api/sessions", content=json.dumps(flick_session(YAWS)), headers=as_(a["code"])).json()
    # A sees only A's session; B starts empty; the owner's data is in neither
    assert [s["session_id"] for s in guest_site.get("/api/sessions", headers=as_(a["code"])).json()] == [sa["session_id"]]
    assert guest_site.get("/api/sessions", headers=as_(b["code"])).json() == []
    assert mine["session_id"] not in {s["session_id"] for s in guest_site.get("/api/sessions", headers=as_(a["code"])).json()}
    # a guest is not an admin
    assert guest_site.get("/api/admin/players", headers=as_(a["code"])).status_code == 403


def test_new_guests_are_limited_per_network(guest_site, monkeypatch):
    monkeypatch.setattr(server, "GUESTS_PER_IP_HOUR", 2)
    codes = [guest_site.post("/api/guest", headers={"x-lakaim-client-ip": "1.2.3.4"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert guest_site.post("/api/guest", headers={"x-lakaim-client-ip": "5.6.7.8"}).status_code == 200


def test_all_guests_share_one_daily_coach_ceiling(guest_site, monkeypatch):
    monkeypatch.setattr(server, "GUESTS_LLM_PER_DAY_TOTAL", 3)
    monkeypatch.setenv("LAKAIM_ANTHROPIC_CONNECTION", "conn")
    from lakaim.coach import agent

    monkeypatch.setattr(agent, "chat", lambda store, text, session_id=None, **kw: type("R", (), {"text": "ok", "tool_calls": []})())
    guests = [guest_site.post("/api/guest").json()["code"] for _ in range(2)]
    got = [guest_site.post("/api/chat", json={"message": "hi"}, headers=as_(g)).status_code for g in guests for _ in range(2)]
    assert got == [200, 200, 200, 429]


def test_idle_guests_are_removed(tmp_path):
    import os
    import time as _t

    reg = players.Registry(tmp_path)
    old, _ = reg.create_guest()
    new, _ = reg.create_guest()
    past = _t.time() - 20 * 86400
    os.utime(reg.folder(old.id), (past, past))
    assert reg.prune_guests(14) == 1
    ids = {p["id"] for p in reg.list()}
    assert new.id in ids and old.id not in ids and not reg.folder(old.id).exists()


def test_guests_can_be_turned_off(guest_site, monkeypatch):
    monkeypatch.setattr(server, "GUESTS", False)
    assert guest_site.post("/api/guest").status_code == 404
