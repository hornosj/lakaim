"""A parte dos evals que não chama o Claude: verificações e casos."""

import json

from evals import checks, run
from evals.cases import CASES
from lakaim.coach import knowledge, prompts, tools
from lakaim.coach.store import Store


def _conv(*results):
    """Uma conversa com os tool_result dados (como o laço do agente monta)."""
    return [
        {"role": "user", "content": "tarefa"},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"t{i}", "content": json.dumps(r)}
                                     for i, r in enumerate(results)]},
    ]


def test_primary_family_reads_the_prescription_first():
    text = "O VT Aether foi bem.\n\n**Treine agora:** VT 1w3ts Intermediate S5. Depois, VT PGT."
    assert checks.primary_family(text) == "grade"
    assert checks.primary_family("Jogue o VT DotTS Novice S5.") == "relampago"
    assert checks.primary_family("Isso é um desafio de mira no chão.") is None
    assert checks.primary_family("Treine agora: Pasu Reload, depois PGT.") == "faisca"  # o mapa do KovaaK's também conta


def test_numbers_from_tools_rates_and_derived_are_supported():
    conv = _conv({"medians": {"time_to_kill_ms": 660.0, "reaction_ms": 483.2}, "rates": {"anticipated": 0.69}})
    text = "Caiu de 660 para 483 ms (177 ms a menos); antecipação de 69%; 2 correções."
    assert checks.unsupported_numbers(text, conv, []) == []
    assert checks.unsupported_numbers("sua reação foi 231 ms", conv, []) == [231.0]


def test_decimal_comma_and_tolerance():
    conv = _conv({"overshoot_deg": 0.7234, "lead_deg": -10.38})
    assert checks.unsupported_numbers("overshoot de 0,72° e -10,4° atrás", conv, []) == []
    assert checks.unsupported_numbers("overshoot de 1,9°", conv, []) == [1.9]


def test_retrieved_cards_come_from_search_results():
    conv = _conv(knowledge.search("overflick"), {"sessions": []})
    assert checks.retrieved_cards(conv)[0] == "fraqueza:overshoot"


def test_variant_without_cards_drops_the_roles_and_the_tool():
    system, tl = run.VARIANTS["sem_cartoes"]()
    assert "## Dado e conhecimento" not in system and "## O que prescrever" in system
    assert "## Como um bom coach" in system  # o playbook continua
    assert "search_knowledge" not in {t["name"] for t in tl}
    full, tl2 = run.VARIANTS["com_cartoes"]()
    assert full == prompts.SYSTEM and len(tl2) == len(tools.TOOLS)


def test_every_case_builds_its_player(tmp_path):
    ids = [c.id for c in CASES]
    assert len(ids) == len(set(ids))
    cards = {c["id"] for c in knowledge.load()["data"]["cards"]}
    for c in CASES:
        store = Store(tmp_path / c.id)
        sid = c.setup(store)
        assert store.analysis(sid) is not None, c.id
        assert c.cards <= cards, c.id
        assert c.kind in ("leitura", "chat") and (c.kind == "leitura" or c.message), c.id
