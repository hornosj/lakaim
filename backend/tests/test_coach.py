"""O agente com um cliente roteirizado: nenhum teste chama o Claude de verdade."""

import json
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from lakaim import server
from lakaim.analyze import analyze
from lakaim.coach import agent, llm, tools
from lakaim.coach.store import Store
from lakaim.synth import flick_session, tracking_session

YAWS = [15.0, -10.0, 22.0, 5.0, -18.0, 30.0]


def text(t):
    return NS(type="text", text=t)


def tool_use(id_, name, input_):
    return NS(type="tool_use", id=id_, name=name, input=input_)


def reply(stop, *blocks):
    return NS(stop_reason=stop, content=list(blocks), usage=NS(input_tokens=100, output_tokens=20))


class FakeClient:
    """Devolve as respostas do roteiro, na ordem, e guarda cada pedido."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []
        self.messages = self

    def create(self, **kw):
        self.calls.append(json.loads(json.dumps(kw, default=lambda o: o.__dict__)))
        return self.script.pop(0)


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path)
    for sid, sess in [
        ("20261124-100000-aaaaaa", flick_session(YAWS, overshoot_deg=2.5)),
        ("20261124-110000-bbbbbb", flick_session(YAWS, overshoot_deg=0.5)),
        ("20261124-120000-cccccc", tracking_session(lag_ms=120)),
    ]:
        a = analyze(sess)
        a["session_id"] = sid
        s.save_session(sid, sess, a)
    return s


# ------------------------------------------------------------------ tools


def test_list_sessions_is_newest_first_and_filters(store):
    out = tools.list_sessions(store, scenario="flick")
    assert [r["session_id"] for r in out["sessions"]] == ["20261124-110000-bbbbbb", "20261124-100000-aaaaaa"]
    assert out["sessions"][0]["medians"]["overshoot_deg"] < 1.0


def test_compare_shows_the_real_difference(store):
    out = tools.compare_sessions(store, "20261124-100000-aaaaaa", "20261124-110000-bbbbbb")
    d = out["medians"]["overshoot_deg"]["diferenca"]
    assert d == pytest.approx(-2.0, abs=0.3)


def test_compare_refuses_different_scenarios(store):
    assert "error" in tools.compare_sessions(store, "20261124-100000-aaaaaa", "20261124-120000-cccccc")


def test_trials_filter_by_distance(store):
    out = tools.get_trials(store, "20261124-100000-aaaaaa", distance_bin="longe (> 25°)")
    assert out["total"] >= 1
    assert all(t["distance_deg"] > 25 for t in out["trials"])


def test_unknown_session_and_tool_are_errors_not_crashes(store):
    assert "error" in tools.get_session(store, "nao-existe")
    content, is_error = tools.run_tool(store, "apaga_tudo", {})
    assert is_error


def test_remember_persists_and_caps_length(store):
    tools.remember(store, "Antecipa muito quando está na borda.")
    assert store.notes()[0]["text"] == "Antecipa muito quando está na borda."
    assert "error" in tools.remember(store, "x" * 700)


# ------------------------------------------------------------------ laço


def test_loop_runs_the_tool_and_returns_the_text(store):
    fake = FakeClient(
        [
            reply("tool_use", tool_use("t1", "get_session", {"session_id": "20261124-110000-bbbbbb"})),
            reply("end_turn", text("Overshoot caiu. Treine flick.")),
        ]
    )
    res = agent.coach_session(store, "20261124-110000-bbbbbb", client=fake)
    assert res.text == "Overshoot caiu. Treine flick."
    assert res.tool_calls == ["get_session"]
    # a segunda ida leva o resultado da ferramenta, casado pelo id
    result = fake.calls[1]["messages"][-1]["content"][0]
    assert result["tool_use_id"] == "t1" and result["is_error"] is False
    assert json.loads(result["content"])["scenario"] == "flick"
    first = fake.calls[0]
    assert first["model"] == llm.MODEL
    assert first["thinking"] == {"type": "adaptive"}
    assert {t["name"] for t in first["tools"]} == set(tools.HANDLERS)


def test_loop_stops_at_the_turn_cap(store, monkeypatch):
    monkeypatch.setattr(agent, "MAX_TURNS", 3)
    fake = FakeClient([reply("tool_use", tool_use(f"t{i}", "read_memory", {})) for i in range(3)])
    res = agent.coach_session(store, "20261124-110000-bbbbbb", client=fake)
    assert res.turns == 3 and "limite" in res.text


def test_refusal_is_handled(store):
    res = agent.coach_session(store, "x", client=FakeClient([reply("refusal")]))
    assert "não conseguiu" in res.text


def test_chat_keeps_history_and_alternates_roles(store):
    agent.chat(store, "oi", client=FakeClient([reply("end_turn", text("Olá!"))]))
    fake = FakeClient([reply("end_turn", text("Treine tracking."))])
    agent.chat(store, "e agora?", session_id="20261124-120000-cccccc", client=fake)
    msgs = fake.calls[0]["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    assert "20261124-120000-cccccc" in msgs[-1]["content"]
    assert [h["role"] for h in store.chat_history()] == ["player", "coach", "player", "coach"]


# ------------------------------------------------------------------ llm


def test_gateway_mode_uses_the_connector_url(monkeypatch):
    monkeypatch.setenv("LAKAIM_ANTHROPIC_CONNECTION", "conn123")
    c = llm.make_client()
    assert str(c.base_url).rstrip("/") == "https://api.sprites.dev/v1/gateway/anthropic/conn123"


def test_without_connector_or_key_the_coach_is_off():
    assert llm.mode() == "off" and llm.make_client() is None


# ------------------------------------------------------------------ servidor


def test_server_writes_the_coach_reading(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path)
    monkeypatch.setattr(server, "RUN_COACH_INLINE", True)
    monkeypatch.setenv("LAKAIM_ANTHROPIC_CONNECTION", "conn123")
    fake = FakeClient([reply("end_turn", text("Boa sessão."))])
    monkeypatch.setattr(llm, "make_client", lambda: fake)
    c = TestClient(server.app)
    body = c.post("/api/sessions", content=json.dumps(flick_session(YAWS))).json()
    coach = c.get(f"/api/sessions/{body['session_id']}/coach").json()
    assert coach["status"] == "done" and coach["text"] == "Boa sessão."


def test_server_marks_coach_off_without_credentials(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path)
    c = TestClient(server.app)
    body = c.post("/api/sessions", content=json.dumps(flick_session(YAWS))).json()
    assert body["coach"]["status"] == "off"
    assert c.post("/api/chat", json={"message": "oi"}).status_code == 503
