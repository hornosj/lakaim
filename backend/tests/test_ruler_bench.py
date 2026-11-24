import json
from pathlib import Path

import pytest

from lakaim import bench, ruler

FIX = Path(__file__).parent / "fixtures"


def _fixture(bid):
    p = FIX / f"kovaaks_{bid}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def fake_fetch(url, params):
    return _fixture(params["benchmarkId"])


# --- régua provisória -------------------------------------------------------

def test_rank_names_and_next():
    assert ruler.rank_of(250)["name"] == "Bronze"
    assert ruler.rank_of(250)["next_at"] == 300
    assert ruler.rank_of(1200)["name"] == "Celeste"
    assert ruler.rank_of(1200)["next_at"] is None
    assert ruler.rank_of(40)["name"] == "Ferro"


def test_ruler_rows_are_monotone_and_cover_catalog():
    table = ruler.load()["table"]
    for fam in ruler.FAMILIES:
        for tier in ("novato", "intermediario", "avancado"):
            pts = table[f"{fam}-{tier}"]["points"]
            assert len(pts) >= 2, (fam, tier)
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            assert xs == sorted(xs) and ys == sorted(ys)


def test_energy_grows_with_metric_and_is_clipped():
    lo = ruler.energy("grade", "intermediario", 50)
    hi = ruler.energy("grade", "intermediario", 180)
    assert lo < hi
    assert ruler.energy("grade", "intermediario", 0) >= ruler.MIN_ENERGY
    assert ruler.energy("grade", "intermediario", 10_000) == ruler.MAX_ENERGY
    assert ruler.energy("grade", "intermediario", None) is None


def test_score_is_harmonic_and_needs_all_nine():
    e = {f: 600.0 for f in ruler.FAMILIES}
    assert ruler.score(e) == pytest.approx(600)
    e["fio"] = 200.0  # uma habilidade fraca puxa o total para baixo
    assert ruler.score(e) < 560
    e["fio"] = None
    assert ruler.score(e) is None


# --- âncora dos benches -----------------------------------------------------

def test_scenario_energy_like_voltaic_sheet():
    th, en = [770, 850, 930, 980], [500, 600, 700, 800]
    assert bench.scenario_energy(890, th, en) == pytest.approx(650)
    assert bench.scenario_energy(770, th, en) == pytest.approx(500)
    assert bench.scenario_energy(700, th, en) == pytest.approx(412.5)
    assert bench.scenario_energy(10, th, en) == 400  # chão: um rank abaixo
    assert bench.scenario_energy(1005, th, en) == pytest.approx(850)
    assert bench.scenario_energy(5000, th, en) == 900  # teto: um rank acima
    assert bench.scenario_energy(0, th, en) is None


@pytest.mark.skipif(_fixture(431) is None, reason="sem fixture da API")
def test_fetch_bench_maps_categories_to_families():
    out = bench.fetch_bench("76561197960287930", fetch=fake_fetch)
    e = out["energies"]
    assert e["faisca"] == pytest.approx(650)  # Pasu 890 vale mais que Popcorn 600
    assert e["fio"] == pytest.approx(431.2, abs=0.1)
    assert e["relampago"] == pytest.approx(840)
    assert e["grade"] is None  # não jogado
    assert out["played"] == 3
    assert set(out["benches"]) == {"novato", "intermediario"}  # o 427 não está na fixture


def test_calibrate_is_bounded():
    off = bench.calibrate({"faisca": 400.0, "fio": 900.0, "grade": 500.0}, {"faisca": 650.0, "fio": 300.0})
    assert off == {"faisca": 250.0, "fio": -300.0}


def test_resolve_steam_id():
    assert bench.resolve_steam_id("76561197960287930") == "76561197960287930"
    assert bench.resolve_steam_id("https://steamcommunity.com/profiles/76561197960287930/") == "76561197960287930"
    xml = "<profile><steamID64>76561197960287930</steamID64></profile>"
    assert bench.resolve_steam_id("https://steamcommunity.com/id/fulano", fetch_text=lambda v: xml) == "76561197960287930"
    assert bench.resolve_steam_id("fulano", fetch_text=lambda v: None) is None
    assert bench.resolve_steam_id("") is None
