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
        ("VT DotTS", "cenario:relampago"),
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
    # o id vai junto com o nome do KovaaK's ("vespa = VT Aether")
    assert all(any(f.startswith("vespa") for f in c.get("families", []))
               for c in knowledge.search("", family="Vespa")["cards"])
    none = knowledge.search("pizza de calabresa")
    assert none["cards"] == [] and "Nenhum" in none["note"]
    assert len(knowledge.search("tracking", limit=50)["cards"]) <= 6


def test_tool_returns_cards_with_resolved_sources(tmp_path):
    out, is_error = tools.run_tool(Store(tmp_path), "search_knowledge", {"query": "overshoot"})
    assert not is_error
    card = json.loads(out)["cards"][0]
    assert card["sources"] and all("title" in s for s in card["sources"])
    assert "search_knowledge" in tools.HANDLERS
    assert {t["name"] for t in tools.TOOLS} == set(tools.HANDLERS) - {"create_scenario"}


def test_prompt_states_the_roles():
    assert "search_knowledge" in prompts.SYSTEM
    assert "O QUE está errado" in prompts.SYSTEM and "COMO treinar" in prompts.SYSTEM


# ------------------------------------------------------------ mapas do KovaaK's

MAPS = json.loads(knowledge.MAPS_PATH.read_text(encoding="utf-8")) if knowledge.MAPS_PATH.exists() else None
needs_maps = pytest.mark.skipif(MAPS is None, reason="kovaaks_maps.json ainda não gerado")


@needs_maps
def test_maps_follow_the_schema():
    sch = MAPS["schema"]
    weak_cards = {c["id"].split(":", 1)[1] for c in CARDS if c["kind"] == "fraqueza"}
    assert set(sch["weaknesses"]) <= weak_cards  # toda fraqueza do esquema tem cartão
    ids = [m["id"] for m in MAPS["maps"]]
    assert len(ids) == len(set(ids)) and len(ids) > 100
    for m in MAPS["maps"]:
        assert m["subcategory"] in sch["categories"][m["category"]], m["name"]
        assert set(m["skills"]) <= set(sch["skills"]), m["name"]
        assert set(m["weaknesses"]) <= weak_cards, m["name"]
        assert m["lakaim_family"] in (None, *game.FAMILY_LABEL), m["name"]
        assert m["difficulty"] in sch["levels"] and m["summary"], m["name"]


@needs_maps
def test_maps_stay_out_of_the_default_search_and_come_with_kind_or_weakness():
    assert all(c["kind"] != "mapa" for c in knowledge.search("overshoot", limit=6)["cards"])
    only = knowledge.search("tracking suave alvo pequeno", kind="mapa", limit=6)["cards"]
    assert only and all(c["kind"] == "mapa" and c["kovaaks_name"] for c in only)
    r = knowledge.search(weakness="overshoot", limit=6)["cards"]
    assert r[0]["id"] == "fraqueza:overshoot"
    assert r[1:] and all("overshoot" in c["weaknesses"] for c in r[1:])
    assert any(c["kind"] == "mapa" for c in knowledge.search(family="fio", kind="mapa")["cards"])
