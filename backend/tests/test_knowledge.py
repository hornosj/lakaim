"""Os cartões de conhecimento do coach e a busca sobre eles."""

import json

import pytest

from lakaim import game
from lakaim.coach import knowledge, prompts, tools
from lakaim.coach.store import Store

DATA = json.loads(knowledge.CARDS_PATH.read_text(encoding="utf-8"))
CARDS = DATA["cards"]

FAMILIES = set(game.FAMILY_LABEL) | {"flick", "tracking", "gerado"}
FOCUSES = {"todos", "lentos", "primeiro_tiro", "overshoot"}  # os focos do generate_scenario
SCENARIOS = FAMILIES | {"faisca-adaptativo"} | {f"gerado:{f}" for f in FOCUSES}
# toda medida citada num cartão tem que existir em alguma análise, duelo ou progresso
MEASURES = set(tools.FLICK_KEYS) | set(tools.TRACKING_KEYS) | {
    "anticipated", "wrong_direction", "overshoot_past_edge", "undershoot",  # taxas
    "tempo_na_mira", "aproveitamento", "realinhamentos_perdidos", "switch_ms",  # placares do catálogo
    "equilibrium",  # adaptativo e gerado
    "reach_ms", "first_shot_on_body", "head_offset_pitch", "flick_deg",  # duelos
    "energy", "fatigue", "cm_per_360",  # progresso e ajustes
}


def test_cards_are_well_formed():
    ids = [c["id"] for c in CARDS]
    assert len(ids) == len(set(ids)), "id repetido"
    for c in CARDS:
        assert c["kind"] in knowledge.KINDS, c["id"]
        assert c["id"].startswith(c["kind"] + ":"), c["id"]
        assert c["title"] and len(c["body"]) > 60, c["id"]
        assert c["sources"] and all(s in DATA["sources"] for s in c["sources"]), c["id"]
        assert c["updated"] and c["confidence"] in ("alta", "media", "baixa"), c["id"]
        assert set(c.get("families", [])) <= FAMILIES, c["id"]
        assert set(c.get("measures", [])) <= MEASURES, (c["id"], set(c["measures"]) - MEASURES)
        for r in c.get("recommend", []):
            assert r["scenario"] in SCENARIOS and r["why"], (c["id"], r)


def test_every_family_has_a_scenario_card_and_every_weakness_says_what_to_check():
    have = {c["id"].split(":", 1)[1] for c in CARDS if c["kind"] == "cenario"}
    assert set(game.FAMILY_LABEL) <= have
    for c in CARDS:
        if c["kind"] == "fraqueza":
            assert c["recommend"] and c["check"], c["id"]


@pytest.mark.parametrize(
    "query, expected",
    [
        ("overflick nos alvos longos", "fraqueza:overshoot"),
        ("muitas correções, fico curto", "fraqueza:correcoes"),
        ("chutar antes de ver o alvo", "fraqueza:antecipacao"),
        ("atraso ao realinhar", "fraqueza:realinhar"),
        ("tracking tremido", "fraqueza:suavidade"),
        ("fico atrás do alvo", "fraqueza:tracking-atras"),
        ("troca de alvo lenta", "fraqueza:troca-lenta"),
        ("mira baixa no valorant", "fraqueza:mira-baixa"),
        ("tô estagnado, não saio do lugar", "metodo:plato"),
        ("minha sens tá errada?", "metodo:sensibilidade"),
        ("dor no pulso", "metodo:descanso"),
        ("quando subir de nível", "metodo:subir-de-nivel"),
        ("Relâmpago", "cenario:relampago"),
        ("equivalente do PGT", "cenario:fio"),
    ],
)
def test_search_puts_the_right_card_first(query, expected):
    got = [c["id"] for c in knowledge.search(query)["cards"]]
    assert got and got[0] == expected, got


def test_accents_and_plurals_do_not_matter():
    a = [c["id"] for c in knowledge.search("correcoes")["cards"]]
    b = [c["id"] for c in knowledge.search("Correção")["cards"]]
    assert a[0] == b[0] == "fraqueza:correcoes"


def test_filters_and_no_match():
    r = knowledge.search(measure="switch_ms")
    assert r["cards"][0]["id"] == "fraqueza:troca-lenta"  # só filtro: o remédio primeiro
    assert all("switch_ms" in c["measures"] for c in r["cards"])
    assert all(c["kind"] == "cenario" for c in knowledge.search("overshoot", kind="cenario")["cards"])
    assert all("vespa" in c.get("families", []) for c in knowledge.search("", family="Vespa")["cards"])
    none = knowledge.search("pizza de calabresa")
    assert none["cards"] == [] and "Nenhum" in none["note"]
    assert len(knowledge.search("tracking", limit=50)["cards"]) <= 6


def test_tool_returns_cards_with_resolved_sources(tmp_path):
    out, is_error = tools.run_tool(Store(tmp_path), "search_knowledge", {"query": "overshoot"})
    assert not is_error
    card = json.loads(out)["cards"][0]
    assert card["sources"] and all("title" in s for s in card["sources"])
    assert "search_knowledge" in tools.HANDLERS
    assert {t["name"] for t in tools.TOOLS} == set(tools.HANDLERS)


def test_prompt_states_the_roles():
    assert "search_knowledge" in prompts.SYSTEM
    assert "O QUE está errado" in prompts.SYSTEM and "COMO treinar" in prompts.SYSTEM
