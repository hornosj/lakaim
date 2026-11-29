"""The part of the evals that does not call Claude: checks and cases."""

import json

from evals import checks, run
from evals.cases import CASES
from lakaim.coach import knowledge, prompts, tools
from lakaim.coach.store import Store


def _conv(*results):
    """A conversation with the given tool_results (as the agent loop builds it)."""
    return [
        {"role": "user", "content": "task"},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"t{i}", "content": json.dumps(r)}
                                     for i, r in enumerate(results)]},
    ]


def test_primary_family_reads_the_prescription_first():
    text = "VT Aether went well.\n\n**Train now:** VT 1w3ts Intermediate S5. Then, VT PGT."
    assert checks.primary_family(text) == "grade"
    assert checks.primary_family("Play VT DotTS Novice S5.") == "relampago"
    assert checks.primary_family("That's an aim challenge on the floor.") is None
    assert checks.primary_family("Train now: Pasu Reload, then PGT.") == "faisca"  # the KovaaK's map counts too


def test_numbers_from_tools_rates_and_derived_are_supported():
    conv = _conv({"medians": {"time_to_kill_ms": 660.0, "reaction_ms": 483.2}, "rates": {"anticipated": 0.69}})
    text = "Dropped from 660 to 483 ms (177 ms less); 69% anticipation; 2 corrections."
    assert checks.unsupported_numbers(text, conv, []) == []
    assert checks.unsupported_numbers("your reaction was 231 ms", conv, []) == [231.0]


def test_decimals_thousands_and_tolerance():
    conv = _conv({"overshoot_deg": 0.7234, "lead_deg": -10.38, "energy": 1200})
    assert checks.unsupported_numbers("0.72° overshoot and -10.4° behind", conv, []) == []
    assert checks.unsupported_numbers("overshoot of 1.9°", conv, []) == [1.9]
    # English thousands separator; the decimal comma of old Portuguese answers still reads as a decimal
    assert checks.unsupported_numbers("1,200 energy, 0,72° overshoot", conv, []) == []
    assert checks.numbers("1,200 and 0,72") == [1200.0, 0.72]


def test_retrieved_cards_come_from_search_results():
    conv = _conv(knowledge.search("overflick"), {"sessions": []})
    assert checks.retrieved_cards(conv)[0] == "fraqueza:overshoot"


def test_variant_without_cards_drops_the_roles_and_the_tool():
    system, tl = run.VARIANTS["sem_cartoes"]()
    assert "## Data and knowledge" not in system and "## What to prescribe" in system
    assert "## How a good aim coach talks" in system  # the playbook stays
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
