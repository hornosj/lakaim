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


def test_adaptive_sessions_compare_by_equilibrium(store):
    from lakaim.synth import grid_click_session

    spec = {"param": "speed", "start": 36, "min": 8, "max": 140, "harderIs": "up", "step": 1.15,
            "fineStep": 1.06, "fineAfter": 4, "upAfter": 2, "trialTimeoutMs": 2000}
    for sid, eq_trace in [("20261124-130000-dddddd", 0.8), ("20261124-140000-eeeeee", 1.0)]:
        s = grid_click_session(YAWS)
        s["spec"]["adaptive"] = spec
        s["scenario"] = "faisca-adaptativo"
        # escada sintética que oscila em volta de 30 * eq_trace
        base = 30 * eq_trace
        s["adaptive_trace"] = [[i * 500.0, base * (1.06 if i % 4 < 2 else 1.0), 1 if i % 3 else 0] for i in range(60)]
        a = analyze(s)
        a["session_id"] = sid
        store.save_session(sid, s, a)
    out = tools.compare_sessions(store, "20261124-130000-dddddd", "20261124-140000-eeeeee")
    assert out["equilibrium"]["param"] == "speed"
    head = tools.list_sessions(store, scenario="faisca-adaptativo")["sessions"][0]
    assert "trace" not in head["adaptive"]
    assert "trace" not in tools.get_session(store, "20261124-140000-eeeeee")["adaptive"]


def test_agent_tools_read_duels_and_generate_a_scenario(store, tmp_path):
    from lakaim import recording
    from lakaim.synth_recording import SynthDuel, write

    ds = [SynthDuel(appear_ms=500 + 2000 * i, world_yaw=y, world_pitch=-1.0, overshoot_deg=2.0 if i % 2 else 0.0)
          for i, y in enumerate([14, -6, 20, 3, -12, 9])]
    rid = store.new_recording({"name": "partida"})
    folder = store.recording_dir(rid)
    write(folder, ds)
    rep = recording.extract(recording.load(folder)).to_dict()
    (folder / "duels.json").write_text(json.dumps(rep), encoding="utf-8")

    assert tools.list_recordings(store)["recordings"][0]["summary"]["duels"] == 6
    assert len(tools.get_duels(store, rid)["duels"]) == 6
    content, is_error = tools.run_tool(store, "create_scenario", {"recording_id": rid, "focus": "overshoot"})
    out = json.loads(content)
    assert not is_error and out["scenario_id"].startswith("gerado-")
    assert out["created"]["focus"] == "overshoot"
    assert store.generated()[0]["source"]["focus"] == "overshoot"
    # gravação inexistente e foco inventado viram erro de ferramenta, não exceção
    assert "error" in tools.create_scenario(store, "rec-20990101-000000-abcdef")
    assert "error" in tools.generate_scenario(store, "rec-20990101-000000-abcdef")
    assert tools.run_tool(store, "create_scenario", {"recording_id": rid, "focus": "chute"})[1]

    # o coach de análise delega ao agente gerador (outro modelo, outras ferramentas)
    fake = FakeClient(
        [
            reply("tool_use", tool_use("c1", "generate_scenario", {"recording_id": rid})),  # coach
            reply("tool_use", tool_use("g1", "get_duels", {"recording_id": rid})),  # gerador
            reply("tool_use", tool_use("g2", "create_scenario", {"recording_id": rid, "focus": "overshoot"})),
            reply("end_turn", text("Foco em overshoot: 3 de 6 duelos passaram da cabeça.")),  # gerador explica
            reply("end_turn", text("Gerei o seu mapa de overshoot.")),  # coach repassa
        ]
    )
    res = agent.chat(store, "gera um mapa da minha partida", client=fake)
    assert res.text == "Gerei o seu mapa de overshoot."
    models = [c["model"] for c in fake.calls]
    assert models == [llm.MODEL, llm.GEN_MODEL, llm.GEN_MODEL, llm.GEN_MODEL, llm.MODEL]
    gen_tools = {t["name"] for t in fake.calls[1]["tools"]}
    assert gen_tools == {"list_recordings", "get_duels", "create_scenario"}
    coach_result = json.loads(fake.calls[4]["messages"][-1]["content"][0]["content"])
    assert coach_result["cenario"]["focus"] == "overshoot" and "overshoot" in coach_result["explicacao_do_gerador"]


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
    assert {t["name"] for t in first["tools"]} == set(tools.HANDLERS) - {"create_scenario"}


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
    assert "20261124-120000-cccccc" in msgs[-1]["content"][-1]["text"]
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
    # pedir de novo uma leitura pronta devolve a gravada, sem chamar o modelo (o roteiro acabou)
    again = c.post(f"/api/sessions/{body['session_id']}/coach").json()
    assert again["status"] == "done" and again["text"] == "Boa sessão." and fake.script == []


def test_server_marks_coach_off_without_credentials(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path)
    c = TestClient(server.app)
    body = c.post("/api/sessions", content=json.dumps(flick_session(YAWS))).json()
    assert body["coach"]["status"] == "off"
    assert c.post("/api/chat", json={"message": "oi"}).status_code == 503


def test_get_progress_tool_without_sessions(tmp_path):
    from lakaim.coach import tools
    from lakaim.coach.store import Store

    content, is_error = tools.run_tool(Store(tmp_path), "get_progress", {})
    assert not is_error
    out = json.loads(content)
    assert out["score"] is None and out["placement"]["measured"] == 0
    assert out["provisional_ruler"] is True and len(out["suggested_order"]) == 9


def test_system_prompt_carries_the_playbook_and_stays_static():
    from lakaim.coach import playbook, prompts

    # o playbook vai inteiro no prompt de sistema, depois das medidas
    assert prompts.SYSTEM.endswith(playbook.PLAYBOOK)
    assert prompts.SYSTEM.index("## As medidas") < prompts.SYSTEM.index("## Como um bom coach")
    # o prompt de sistema é estável (o cache depende disso): nada para formatar
    assert "{session_id}" not in prompts.SYSTEM
    # os números dos exemplos estão marcados como fictícios
    assert "FICTÍCIOS" in playbook.PLAYBOOK
    # e a tarefa da sessão pede um foco principal, não uma lista
    assert "foco principal" in prompts.SESSION_TASK


def test_answer_written_with_the_last_tool_is_not_lost(store):
    # o modelo escreve a resposta junto do `remember` e a última ida volta só com thinking
    fake = FakeClient(
        [
            reply("tool_use", text("Não é a sens: pouse a mira."), tool_use("t1", "remember", {"note": "falou de sens"})),
            reply("end_turn"),
        ]
    )
    res = agent.chat(store, "é minha sens?", client=fake)
    assert res.text == "Não é a sens: pouse a mira."
    assert store.chat_history()[-1]["text"] == "Não é a sens: pouse a mira."


def test_empty_final_turn_gets_one_more_ask(store):
    # Opus 5.5: a resposta escrita antes do `remember` volta como thinking vazio
    fake = FakeClient(
        [
            reply("tool_use", tool_use("t1", "remember", {"note": "overshoot"})),
            reply("end_turn"),
            reply("end_turn", text("Pouse a mira: Grade, intermediário.")),
        ]
    )
    res = agent.coach_session(store, "20261124-110000-bbbbbb", client=fake)
    assert res.text == "Pouse a mira: Grade, intermediário." and res.turns == 3
    # só acrescenta ao histórico: a ida vazia volta como assistant e o pedido vem depois
    last = fake.calls[2]["messages"]
    assert last[-2]["role"] == "assistant" and last[-1]["role"] == "user"
    assert [b["text"] for b in last[-1]["content"]] == [agent.ASK_FINAL]


def test_empty_answer_never_reaches_the_player(store):
    res = agent.coach_session(store, "x", client=FakeClient([reply("end_turn"), reply("end_turn")]))
    assert res.text and "não conseguiu" in res.text and res.turns == 2


# ------------------------------------------------------------------ custo (ADR 0012)


def _breakpoints(call: dict) -> list[str]:
    """Onde estão os cache_control de um pedido (system e mensagens)."""
    out = [f"system[{i}]" for i, b in enumerate(call["system"]) if "cache_control" in b]
    for i, m in enumerate(call["messages"]):
        if isinstance(m["content"], list):
            out += [f"messages[{i}][{j}]" for j, b in enumerate(m["content"])
                    if isinstance(b, dict) and "cache_control" in b]
    return out


def test_the_loop_moves_one_cache_breakpoint_to_the_last_message(store):
    fake = FakeClient(
        [
            reply("tool_use", tool_use("t1", "read_memory", {})),
            reply("tool_use", tool_use("t2", "get_session", {"session_id": "20261124-110000-bbbbbb"})),
            reply("end_turn", text("Treine flick.")),
        ]
    )
    res = agent.coach_session(store, "20261124-110000-bbbbbb", client=fake)
    assert res.text == "Treine flick."
    # system (com as ferramentas antes dele) + o último bloco da última mensagem, a cada ida
    assert _breakpoints(fake.calls[0]) == ["system[0]", "messages[0][0]"]
    assert _breakpoints(fake.calls[1]) == ["system[0]", "messages[2][0]"]
    assert _breakpoints(fake.calls[2]) == ["system[0]", "messages[4][0]"]
    # o marcador não fica no histórico: a ida 3 tem a primeira mensagem sem ele
    assert isinstance(fake.calls[2]["messages"][0]["content"], str)


def test_usage_counts_cache_and_cost(store):
    usage = NS(input_tokens=1000, output_tokens=200, cache_creation_input_tokens=4000, cache_read_input_tokens=10000)
    fake = FakeClient([NS(stop_reason="end_turn", content=[text("ok")], usage=usage)])
    res = agent.coach_session(store, "20261124-110000-bbbbbb", client=fake)
    assert (res.input_tokens, res.cache_write_tokens, res.cache_read_tokens, res.output_tokens) == (1000, 4000, 10000, 200)
    # Sonnet 5.5: 1000×2 + 4000×2,5 + 10000×0,1 + 200×10, por milhão
    assert res.usd == pytest.approx((2000 + 10000 + 1000 + 2000) / 1e6)
    assert res.per_turn == [{"input_tokens": 1000, "cache_creation_input_tokens": 4000,
                             "cache_read_input_tokens": 10000, "output_tokens": 200}]


def test_chat_history_window_moves_in_steps_and_marks_its_end(store):
    for i in range(14):
        store.add_chat("player" if i % 2 == 0 else "coach", f"m{i}")
    seen = []
    for msg in ("a", "b"):
        fake = FakeClient([reply("end_turn", text("ok " + msg))])
        agent.chat(store, msg, client=fake)
        seen.append(fake.calls[0])
    # 14 mensagens -> começa na 4; 16 -> continua na 4 (a janela anda de 4 em 4)
    first, second = ([b["text"] for m in c["messages"] for b in m["content"]] for c in seen)
    assert first[0] == "m4" and second[0] == "m4"
    assert first[:-1] == second[: len(first) - 1]  # o começo é o mesmo: o cache reaproveita
    # breakpoints: system, fim do histórico, fim da mensagem nova
    assert len(_breakpoints(seen[0])) == 3
    assert agent._history_start(12) == 0 and agent._history_start(13) == 4 and agent._history_start(16) == 4
    assert agent._history_start(17) == 8


def test_tool_outputs_are_lean(store):
    out = tools.get_session(store, "20261124-110000-bbbbbb")
    for b in out["by_distance"].values():
        assert set(b) == {"n", "medians"}
    assert all("mean" not in v for v in out["summary"].values() if isinstance(v, dict))
    cards = tools.search_knowledge(store, weakness="overshoot")["cards"]
    maps = [c for c in cards if c["kind"] == "mapa"]
    assert maps and all(c["kovaaks_name"] and "tags" not in c and "sources" not in c for c in maps)
    assert all("tags" not in c for c in cards)


def test_cache_ttl_of_the_prefix_is_configurable(store, monkeypatch):
    monkeypatch.setenv("LAKAIM_CACHE_TTL", "1h")
    fake = FakeClient([reply("end_turn", text("ok"))])
    agent.coach_session(store, "20261124-110000-bbbbbb", client=fake)
    assert fake.calls[0]["system"][0]["cache_control"] == {"type": "ephemeral", "ttl": "1h"}
    # só o prefixo fixo fica 1 hora; o breakpoint móvel continua com 5 min (o mais longo vem antes)
    assert fake.calls[0]["messages"][-1]["content"][-1]["cache_control"] == {"type": "ephemeral"}
    assert llm.cost_usd("claude-sonnet-5-5", 0, 0, cache_write=1000, cache_write_1h=1000) == pytest.approx(0.004)


def test_chat_effort_can_differ_from_the_reading(store, monkeypatch):
    monkeypatch.setenv("LAKAIM_CHAT_EFFORT", "low")
    chat = FakeClient([reply("end_turn", text("oi"))])
    agent.chat(store, "oi", client=chat)
    reading = FakeClient([reply("end_turn", text("ok"))])
    agent.coach_session(store, "20261124-110000-bbbbbb", client=reading)
    assert chat.calls[0]["output_config"] == {"effort": "low"}
    assert reading.calls[0]["output_config"] == {"effort": agent.EFFORT}
