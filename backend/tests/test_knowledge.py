"""The coach's knowledge cards and the search over them."""

import json

import pytest

from lakaim import game
from lakaim.coach import knowledge, prompts, tools
from lakaim.coach.store import Store

DATA = json.loads(knowledge.CARDS_PATH.read_text(encoding="utf-8"))
CARDS = DATA["cards"]

FAMILIES = set(game.FAMILY_LABEL) | {"flick", "tracking", "gerado"}
FOCUSES = {"todos", "lentos", "primeiro_tiro", "overshoot"}  # the generate_scenario focuses
SCENARIOS = FAMILIES | {"faisca-adaptativo"} | {f"gerado:{f}" for f in FOCUSES}
# every measure cited on a card has to exist in some analysis, duel or progress output
MEASURES = set(tools.FLICK_KEYS) | set(tools.TRACKING_KEYS) | {
    "anticipated", "wrong_direction", "overshoot_past_edge", "undershoot",  # rates
    "tempo_na_mira", "aproveitamento", "realinhamentos_perdidos", "switch_ms",  # catalog scores
    "equilibrium",  # adaptive and generated
    "reach_ms", "first_shot_on_body", "head_offset_pitch", "flick_deg",  # duels
    "energy", "fatigue", "cm_per_360",  # progress and settings
}


def test_cards_are_well_formed():
    ids = [c["id"] for c in CARDS]
    assert len(ids) == len(set(ids)), "duplicate id"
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
        ("overflick on far targets", "fraqueza:overshoot"),
        ("lots of corrections, I fall short", "fraqueza:correcoes"),
        ("guessing before seeing the target", "fraqueza:antecipacao"),
        ("realign delay", "fraqueza:realinhar"),
        ("shaky tracking", "fraqueza:suavidade"),
        ("I fall behind the target", "fraqueza:tracking-atras"),
        ("slow target switching", "fraqueza:troca-lenta"),
        ("low crosshair in valorant", "fraqueza:mira-baixa"),
        ("I'm stuck, getting nowhere", "metodo:plato"),
        ("is my sens wrong?", "metodo:sensibilidade"),
        ("wrist pain", "metodo:descanso"),
        ("when to move up a tier", "metodo:subir-de-nivel"),
        ("VT DotTS", "cenario:relampago"),
        ("PGT equivalent", "cenario:fio"),
        # the research cards (2026-12-01)
        ("my grip gets tense, death grip", "metodo:tensao"),
        ("which muscle group, arm or wrist aiming", "metodo:parte-do-corpo"),
        ("what is a normal reaction time in seconds", "metodo:tempo-de-reacao"),
        ("reactive or predictive when they strafe", "metodo:ler-o-alvo"),
        ("I hesitate before I click", "metodo:clicar"),
        ("glass pad or a heavier mouse", "metodo:equipamento"),
    ],
)
def test_search_puts_the_right_card_first(query, expected):
    got = [c["id"] for c in knowledge.search(query)["cards"]]
    assert got and got[0] == expected, got


def test_accents_and_plurals_do_not_matter():
    # the stem is the first 6 folded letters: "corrections" and the Portuguese "Correção" both become "correc"
    a = [c["id"] for c in knowledge.search("corrections")["cards"]]
    b = [c["id"] for c in knowledge.search("Correção")["cards"]]
    assert a[0] == b[0] == "fraqueza:correcoes"


def test_filters_and_no_match():
    r = knowledge.search(measure="switch_ms")
    assert r["cards"][0]["id"] == "fraqueza:troca-lenta"  # filter only: the remedy first
    assert all("switch_ms" in c["measures"] for c in r["cards"])
    assert all(c["kind"] == "cenario" for c in knowledge.search("overshoot", kind="cenario")["cards"])
    # the id goes along with the KovaaK's name ("vespa = VT Aether")
    assert all(any(f.startswith("vespa") for f in c.get("families", []))
               for c in knowledge.search("", family="Vespa")["cards"])
    none = knowledge.search("pepperoni pizza")
    assert none["cards"] == [] and "No card matched" in none["note"]
    assert len(knowledge.search("tracking", limit=50)["cards"]) <= 6


def test_tool_returns_cards_with_resolved_sources(tmp_path):
    out, is_error = tools.run_tool(Store(tmp_path), "search_knowledge", {"query": "overshoot"})
    assert not is_error
    card = json.loads(out)["cards"][0]
    assert card["sources"] and all("title" in s for s in card["sources"])
    assert "search_knowledge" in tools.HANDLERS
    assert {t["name"] for t in tools.TOOLS} == set(tools.HANDLERS) - {"create_scenario", "compose_scenario", "find_maps", "drill_ideas", "propose_layouts", "preview_scene", "save_routine"} - tools.CONTROL_NAMES


def test_prompt_states_the_roles():
    assert "search_knowledge" in prompts.SYSTEM
    assert "WHAT is wrong" in prompts.SYSTEM and "HOW to train" in prompts.SYSTEM


# ------------------------------------------------------------ KovaaK's maps

MAPS = json.loads(knowledge.MAPS_PATH.read_text(encoding="utf-8")) if knowledge.MAPS_PATH.exists() else None
needs_maps = pytest.mark.skipif(MAPS is None, reason="kovaaks_maps.json not generated yet")


@needs_maps
def test_maps_follow_the_schema():
    sch = MAPS["schema"]
    weak_cards = {c["id"].split(":", 1)[1] for c in CARDS if c["kind"] == "fraqueza"}
    assert set(sch["weaknesses"]) <= weak_cards  # every weakness in the schema has a card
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
    only = knowledge.search("smooth tracking small target", kind="mapa", limit=6)["cards"]
    assert only and all(c["kind"] == "mapa" and c["kovaaks_name"] for c in only)
    r = knowledge.search(weakness="overshoot", limit=6)["cards"]
    assert r[0]["id"] == "fraqueza:overshoot"
    assert r[1:] and all("overshoot" in c["weaknesses"] for c in r[1:])
    assert any(c["kind"] == "mapa" for c in knowledge.search(family="fio", kind="mapa")["cards"])
