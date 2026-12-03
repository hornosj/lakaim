"""The agent with a scripted client: no test calls the real Claude."""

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
    """Returns the scripted replies, in order, and keeps every request."""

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
        # synthetic staircase oscillating around 30 * eq_trace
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
    rid = store.new_recording({"name": "match"})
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
    # a missing recording and a made-up focus become tool errors, not exceptions
    assert "error" in tools.create_scenario(store, "rec-20990101-000000-abcdef")
    assert "error" in tools.generate_scenario(store, "rec-20990101-000000-abcdef")
    assert tools.run_tool(store, "create_scenario", {"recording_id": rid, "focus": "chute"})[1]

    # the analysis coach delegates to the generator agent (another model, other tools)
    fake = FakeClient(
        [
            reply("tool_use", tool_use("c1", "generate_scenario", {"recording_id": rid})),  # coach
            reply("tool_use", tool_use("g1", "get_duels", {"recording_id": rid})),  # generator
            reply("tool_use", tool_use("g2", "create_scenario", {"recording_id": rid, "focus": "overshoot"})),
            reply("end_turn", text("Focus on overshoot: 3 of 6 duels went past the head.")),  # generator explains
            reply("end_turn", text("I generated your overshoot map.")),  # coach relays
        ]
    )
    res = agent.chat(store, "make a map from my match", client=fake)
    assert res.text == "I generated your overshoot map."
    models = [c["model"] for c in fake.calls]
    assert models == [llm.MODEL, llm.GEN_MODEL, llm.GEN_MODEL, llm.GEN_MODEL, llm.MODEL]
    gen_tools = {t["name"] for t in fake.calls[1]["tools"]}
    assert gen_tools == {"list_recordings", "get_duels", "get_technique_gaps", "get_body_read", "maps_for_my_hand", "find_maps", "drill_ideas",
                         "propose_layouts", "preview_scene", "compose_scenario", "create_scenario"}
    coach_result = json.loads(fake.calls[4]["messages"][-1]["content"][0]["content"])
    assert coach_result["cenario"]["focus"] == "overshoot" and "overshoot" in coach_result["explicacao_do_gerador"]


def test_trials_filter_by_distance(store):
    out = tools.get_trials(store, "20261124-100000-aaaaaa", distance_bin=tools.DISTANCE_BINS[2])  # far (> 25°)
    assert out["total"] >= 1
    assert all(t["distance_deg"] > 25 for t in out["trials"])


def test_unknown_session_and_tool_are_errors_not_crashes(store):
    assert "error" in tools.get_session(store, "does-not-exist")
    content, is_error = tools.run_tool(store, "delete_everything", {})
    assert is_error


def test_remember_persists_and_caps_length(store):
    tools.remember(store, "Anticipates a lot when at the edge.")
    assert store.notes()[0]["text"] == "Anticipates a lot when at the edge."
    assert "error" in tools.remember(store, "x" * 700)


# ------------------------------------------------------------------ loop


def test_loop_runs_the_tool_and_returns_the_text(store):
    fake = FakeClient(
        [
            reply("tool_use", tool_use("t1", "get_session", {"session_id": "20261124-110000-bbbbbb"})),
            reply("end_turn", text("Overshoot dropped. Train flick.")),
        ]
    )
    res = agent.coach_session(store, "20261124-110000-bbbbbb", client=fake)
    assert res.text == "Overshoot dropped. Train flick."
    assert res.tool_calls == ["get_session"]
    # the second round trip carries the tool result, matched by id
    result = fake.calls[1]["messages"][-1]["content"][0]
    assert result["tool_use_id"] == "t1" and result["is_error"] is False
    assert json.loads(result["content"])["scenario"] == "flick"
    first = fake.calls[0]
    assert first["model"] == llm.MODEL
    assert first["thinking"] == {"type": "adaptive"}
    assert {t["name"] for t in first["tools"]} == set(tools.HANDLERS) - {"create_scenario", "compose_scenario", "find_maps", "drill_ideas", "propose_layouts", "preview_scene", "save_routine"} - tools.CONTROL_NAMES


def test_loop_stops_at_the_turn_cap(store, monkeypatch):
    monkeypatch.setattr(agent, "MAX_TURNS", 3)
    fake = FakeClient([reply("tool_use", tool_use(f"t{i}", "read_memory", {})) for i in range(3)])
    res = agent.coach_session(store, "20261124-110000-bbbbbb", client=fake)
    assert res.turns == 3 and "limit" in res.text


def test_refusal_is_handled(store):
    res = agent.coach_session(store, "x", client=FakeClient([reply("refusal")]))
    assert "couldn't" in res.text


def test_chat_keeps_history_and_alternates_roles(store):
    agent.chat(store, "hi", client=FakeClient([reply("end_turn", text("Hey!"))]))
    fake = FakeClient([reply("end_turn", text("Train tracking."))])
    agent.chat(store, "what now?", session_id="20261124-120000-cccccc", client=fake)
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


# ------------------------------------------------------------------ server


def test_server_writes_the_coach_reading(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path)
    monkeypatch.setattr(server, "RUN_COACH_INLINE", True)
    monkeypatch.setenv("LAKAIM_ANTHROPIC_CONNECTION", "conn123")
    fake = FakeClient([reply("end_turn", text("Good session."))])
    monkeypatch.setattr(llm, "make_client", lambda: fake)
    c = TestClient(server.app)
    body = c.post("/api/sessions", content=json.dumps(flick_session(YAWS))).json()
    coach = c.get(f"/api/sessions/{body['session_id']}/coach").json()
    assert coach["status"] == "done" and coach["text"] == "Good session."
    # asking again for a finished reading returns the saved one, without calling the model (the script is over)
    again = c.post(f"/api/sessions/{body['session_id']}/coach").json()
    assert again["status"] == "done" and again["text"] == "Good session." and fake.script == []


def test_server_marks_coach_off_without_credentials(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path)
    c = TestClient(server.app)
    body = c.post("/api/sessions", content=json.dumps(flick_session(YAWS))).json()
    assert body["coach"]["status"] == "off"
    assert c.post("/api/chat", json={"message": "hi"}).status_code == 503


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

    # the whole playbook goes into the system prompt, after the measures
    assert prompts.SYSTEM.endswith(playbook.PLAYBOOK)
    assert prompts.SYSTEM.index("## The measures") < prompts.SYSTEM.index("## How a good aim coach talks")
    # the system prompt is static (the cache depends on it): nothing to format
    assert "{session_id}" not in prompts.SYSTEM
    # the numbers in the examples are marked as fictional
    assert "FICTIONAL" in playbook.PLAYBOOK
    # and the session task asks for a main focus, not a list
    assert "main focus" in prompts.SESSION_TASK
    # the coach answers in English, even when old notes and chats on disk are in Portuguese
    assert "Always answer in English" in prompts.SYSTEM and "português" not in prompts.SYSTEM


def test_answer_written_with_the_last_tool_is_not_lost(store):
    # the model writes the answer alongside `remember` and the last round trip comes back with thinking only
    fake = FakeClient(
        [
            reply("tool_use", text("It's not your sens: land the crosshair."), tool_use("t1", "remember", {"note": "asked about sens"})),
            reply("end_turn"),
        ]
    )
    res = agent.chat(store, "is it my sens?", client=fake)
    assert res.text == "It's not your sens: land the crosshair."
    assert store.chat_history()[-1]["text"] == "It's not your sens: land the crosshair."


def test_empty_final_turn_gets_one_more_ask(store):
    # Opus 5.5: the answer written before `remember` comes back as empty thinking
    fake = FakeClient(
        [
            reply("tool_use", tool_use("t1", "remember", {"note": "overshoot"})),
            reply("end_turn"),
            reply("end_turn", text("Land the crosshair: VT 1w3ts Intermediate S5.")),
        ]
    )
    res = agent.coach_session(store, "20261124-110000-bbbbbb", client=fake)
    assert res.text == "Land the crosshair: VT 1w3ts Intermediate S5." and res.turns == 3
    # it only appends to the history: the empty round trip goes back as assistant and the ask comes after
    last = fake.calls[2]["messages"]
    assert last[-2]["role"] == "assistant" and last[-1]["role"] == "user"
    assert [b["text"] for b in last[-1]["content"]] == [agent.ASK_FINAL]


def test_empty_answer_never_reaches_the_player(store):
    res = agent.coach_session(store, "x", client=FakeClient([reply("end_turn"), reply("end_turn")]))
    assert res.text and "couldn't" in res.text and res.turns == 2


# ------------------------------------------------------------------ cost (ADR 0012)


def _breakpoints(call: dict) -> list[str]:
    """Where a request's cache_control markers are (system and messages)."""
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
            reply("end_turn", text("Train flick.")),
        ]
    )
    res = agent.coach_session(store, "20261124-110000-bbbbbb", client=fake)
    assert res.text == "Train flick."
    # system (with the tools before it) + the last block of the last message, on every round trip
    assert _breakpoints(fake.calls[0]) == ["system[0]", "messages[0][0]"]
    assert _breakpoints(fake.calls[1]) == ["system[0]", "messages[2][0]"]
    assert _breakpoints(fake.calls[2]) == ["system[0]", "messages[4][0]"]
    # the marker does not stay in the history: round trip 3 has the first message without it
    assert isinstance(fake.calls[2]["messages"][0]["content"], str)


def test_usage_counts_cache_and_cost(store):
    usage = NS(input_tokens=1000, output_tokens=200, cache_creation_input_tokens=4000, cache_read_input_tokens=10000)
    fake = FakeClient([NS(stop_reason="end_turn", content=[text("ok")], usage=usage)])
    res = agent.coach_session(store, "20261124-110000-bbbbbb", client=fake)
    assert (res.input_tokens, res.cache_write_tokens, res.cache_read_tokens, res.output_tokens) == (1000, 4000, 10000, 200)
    # Sonnet 5.5: 1000×2 + 4000×2.5 + 10000×0.1 + 200×10, per million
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
    # 14 messages -> starts at 4; 16 -> still at 4 (the window moves 4 at a time)
    first, second = ([b["text"] for m in c["messages"] for b in m["content"]] for c in seen)
    assert first[0] == "m4" and second[0] == "m4"
    assert first[:-1] == second[: len(first) - 1]  # the start is the same: the cache reuses it
    # breakpoints: system, end of the history, end of the new message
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
    # only the fixed prefix gets 1 hour; the moving breakpoint stays at 5 min (the longer one comes first)
    assert fake.calls[0]["messages"][-1]["content"][-1]["cache_control"] == {"type": "ephemeral"}
    assert llm.cost_usd("claude-sonnet-5-5", 0, 0, cache_write=1000, cache_write_1h=1000) == pytest.approx(0.004)


def test_chat_effort_can_differ_from_the_reading(store, monkeypatch):
    monkeypatch.setenv("LAKAIM_CHAT_EFFORT", "low")
    chat = FakeClient([reply("end_turn", text("hi"))])
    agent.chat(store, "hi", client=chat)
    reading = FakeClient([reply("end_turn", text("ok"))])
    agent.coach_session(store, "20261124-110000-bbbbbb", client=reading)
    assert chat.calls[0]["output_config"] == {"effort": "low"}
    assert reading.calls[0]["output_config"] == {"effort": agent.EFFORT}


def test_the_coach_writes_in_the_interface_language(store):
    """x-lakaim-lang: pt adds a short block AFTER the cached one, so the cached prefix is the same."""
    tok = agent.LANG.set("pt")
    try:
        fake = FakeClient([reply("end_turn", text("Ok."))])
        agent.coach_session(store, "20261124-110000-bbbbbb", client=fake)
    finally:
        agent.LANG.reset(tok)
    sys_pt = fake.calls[0]["system"]
    fake_en = FakeClient([reply("end_turn", text("Ok."))])
    agent.coach_session(store, "20261124-110000-bbbbbb", client=fake_en)
    sys_en = fake_en.calls[0]["system"]
    assert len(sys_en) == 1 and len(sys_pt) == 2
    assert sys_pt[0] == sys_en[0] and "cache_control" in sys_pt[0]
    assert "Brazilian Portuguese" in sys_pt[1]["text"] and "cache_control" not in sys_pt[1]


def test_degrees_in_the_final_text_get_one_rewrite(store):
    # the player never reads degrees (ADR 0020): a session read with "2,34°" is sent back once
    fake = FakeClient([reply("end_turn", text("Seu erro de altura é de 2,34°.")),
                       reply("end_turn", text("Sua mira chega meia cabeça abaixo."))])
    res = agent.run(store, [{"role": "user", "content": "x"}], fake, plain=True)
    assert res.text == "Sua mira chega meia cabeça abaixo."
    assert fake.calls[-1]["messages"][-1]["content"][0]["text"] == agent.ASK_PLAIN
    # only once: a second answer with degrees is kept rather than looping
    fake = FakeClient([reply("end_turn", text("2,34°")), reply("end_turn", text("3 graus"))])
    assert agent.run(store, [{"role": "user", "content": "x"}], fake, plain=True).text == "3 graus"
    # the chat can talk degrees when the player asks for them
    fake = FakeClient([reply("end_turn", text("2,34°"))])
    assert agent.run(store, [{"role": "user", "content": "x"}], fake).text == "2,34°"


def test_has_degrees():
    assert agent.has_degrees("de 2,34°") and agent.has_degrees("12 graus") and agent.has_degrees("3 degrees off")
    assert not agent.has_degrees("uma cabeça acima, 5 cm de mouse")
