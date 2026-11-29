"""The coach only sees the KovaaK's names, even when reading sessions, notes and chats
from before ADR 0010 (when the catalog had Faísca, Grade, Órbita…). The inputs below
are legacy Portuguese text on purpose: that is what old data looks like."""

import json
import re
from pathlib import Path

from lakaim import names
from lakaim.coach import agent, knowledge, tools
from lakaim.coach.store import Store

CATALOG = Path(__file__).resolve().parents[2] / "web" / "src" / "trainer" / "catalog.ts"


def test_names_match_the_web_catalog():
    src = CATALOG.read_text(encoding="utf-8")
    for fam, tiers in names.KVK.items():
        block = re.search(rf'family: "{fam}",\s*name: "([^"]+)",\s*kvk: \{{([^}}]+)\}}', src)
        assert block, fam
        assert block.group(1) == names.FAMILY[fam]
        for tier, kvk in re.findall(r'(\w+): "([^"]+)"', block.group(2)):
            assert tiers[tier] == kvk, (fam, tier)


def test_modernize_translates_ids_and_old_names_but_not_common_words():
    assert names.modernize("Jogue a Grade Intermediário e depois o Fio.") == \
        "Jogue a VT 1w3ts Intermediate S5 e depois o VT PGT."
    assert names.modernize("faisca-adaptativo subiu; a Órbita parou") == "VT Pasu Adaptive subiu; a VT Raw Control parou"
    assert names.modernize("a grade da parede") == "a grade da parede"  # lowercase is the common word
    assert names.scenario_name("flick") is None


def _session(store: Store, sid: str, scenario: str, old_name: str):
    d = store.sessions_dir / sid
    d.mkdir(parents=True)
    a = {"scenario": scenario, "scenario_name": old_name, "category": "clicking", "score": {"abates": 3},
         "summary": {}, "spec": {"name": old_name, "family": scenario.split("-")[0]},
         "settings": {"dpi": 800, "game": "valorant", "sens": 0.4, "cm_per_360": 40, "fov_h": 103}}
    (d / "analysis.json").write_text(json.dumps(a, ensure_ascii=False), encoding="utf-8")


def test_tools_never_hand_old_names_to_the_coach(tmp_path):
    store = Store(tmp_path)
    _session(store, "20261120-100000-aaaaaa", "orbita-intermediario", "Órbita Intermediário")
    store.add_note("Prescrevi Grade e Fio; a Órbita ficou parada.")
    out = json.dumps([
        tools.list_sessions(store), tools.get_session(store, "20261120-100000-aaaaaa"), tools.read_memory(store),
        knowledge.search(kind="cenario", limit=6),
    ], ensure_ascii=False)
    for old in ("Órbita", "Grade", "Fio", "Faísca"):
        assert re.search(rf"\b{old}\b", out) is None, old
    assert "VT Raw Control Intermediate S5" in out and "VT PGT" in out


def test_chat_history_reaches_the_model_with_the_new_names(tmp_path):
    store = Store(tmp_path)
    store.add_chat("player", "devo jogar a Grade?")
    store.add_chat("coach", "Sim, a Grade e depois o Fio.")
    seen = {}

    def fake_run(store, messages, client=None, **kw):
        seen["messages"] = json.dumps(messages, ensure_ascii=False)
        return agent.Result(text="ok", turns=1)

    orig = agent.run
    agent.run = fake_run
    try:
        agent.chat(store, "e agora?")
    finally:
        agent.run = orig
    assert "Grade" not in seen["messages"] and "VT 1w4ts" in seen["messages"] and "VT PGT" in seen["messages"]
