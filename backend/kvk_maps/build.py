"""Classifica os mapas do KovaaK's das playlists do dono no esquema do Lakaim.

Entrada: fonte/scenarios.json (os cenários das playlists inscritas, com o que a
API pública do KovaaK's devolve: descrição, tags, tipo de mira, jogadas).
Saída: lakaim/coach/kovaaks_maps.json (um registro por mapa, que o
search_knowledge lê como cartões kind="mapa").

O Claude classifica em lotes com saída estruturada: os enums abaixo são o
vocabulário fechado do esquema (nada de categoria inventada).

    cd backend
    .venv/Scripts/python -m kvk_maps.build            # classifica o que falta
    .venv/Scripts/python -m kvk_maps.build --force    # reclassifica tudo
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from lakaim.coach import llm

HERE = Path(__file__).parent
SRC = HERE / "fonte" / "scenarios.json"
OUT = HERE.parent / "lakaim" / "coach" / "kovaaks_maps.json"
CACHE = HERE / "fonte" / "classificacao.json"
MODEL = "claude-sonnet-5-5"
BATCH = 25

# ------------------------------------------------------------- o esquema

CATEGORIES = {
    "Clicking": ["Dynamic Clicking", "Static Clicking", "Linear Clicking"],
    "Tracking": ["Precise Tracking", "Reactive Tracking", "Control Tracking"],
    "Switching": ["Speed Switching", "Evasive Switching", "Stability Switching"],
    "Movement": ["Movement Aiming"],
    "Other": ["Other"],
}
SUBCATEGORIES = [s for subs in CATEGORIES.values() for s in subs]
SKILLS = [
    "flick", "micro-ajuste", "velocidade", "precisão", "reação", "leitura de strafe", "suavidade", "reatividade",
    "controle de braço", "troca de alvo", "estabilidade", "vertical", "headshot", "crosshair placement",
    "movimento do jogador", "timing", "percepção",
]
SIZES = ["tiny", "small", "medium", "large", "mixed", "unknown"]
MOTIONS = ["static", "strafe", "linear", "smooth", "erratic", "bounce", "3d", "mixed", "unknown"]
COUNTS = ["1", "2-3", "4+", "unknown"]
LEVELS = ["Novice", "Intermediate", "Advanced", "Expert"]
VALORANT = ["high", "medium", "low"]
WEAKNESSES = [
    "overshoot", "correcoes", "antecipacao", "direcao", "reacao", "tempo-ate-abate", "tracking-atras",
    "tracking-a-frente", "suavidade", "realinhar", "troca-lenta", "aproveitamento", "mira-baixa",
    "chegada-lenta-partida", "overshoot-partida",
]
FAMILIES = ["faisca", "grade", "trilho", "fio", "vespa", "orbita", "relampago", "esquiva", "ricochete"]

ITEM = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "category": {"type": "string", "enum": list(CATEGORIES)},
        "subcategory": {"type": "string", "enum": SUBCATEGORIES},
        "skills": {"type": "array", "items": {"type": "string", "enum": SKILLS}},
        "target_size": {"type": "string", "enum": SIZES},
        "target_motion": {"type": "string", "enum": MOTIONS},
        "target_count": {"type": "string", "enum": COUNTS},
        "difficulty": {"type": "string", "enum": LEVELS},
        "valorant": {"type": "string", "enum": VALORANT},
        "weaknesses": {"type": "array", "items": {"type": "string", "enum": WEAKNESSES}},
        "lakaim_family": {"anyOf": [{"type": "string", "enum": FAMILIES}, {"type": "null"}]},
        "summary": {"type": "string"},
        "confidence": {"type": "string", "enum": ["alta", "media", "baixa"]},
    },
    "required": ["name", "category", "subcategory", "skills", "target_size", "target_motion", "target_count",
                 "difficulty", "valorant", "weaknesses", "lakaim_family", "summary", "confidence"],
    "additionalProperties": False,
}
SCHEMA = {
    "type": "object",
    "properties": {"maps": {"type": "array", "items": ITEM}},
    "required": ["maps"],
    "additionalProperties": False,
}

SYSTEM = """\
Você classifica cenários (mapas) do KovaaK's FPS Aim Trainer no esquema do Lakaim, um coach de mira. Para cada mapa você recebe o nome exato, a descrição do autor, as tags, o tipo de mira da API do KovaaK's e os nomes das playlists em que ele aparece. Use o seu conhecimento da comunidade do KovaaK's (Voltaic, Aimerz, Revosect, criadores como Matty, Pasu, Popcorn, vox, Floating Heads, Air Angelic, PGT, TacFPS etc.) e as pistas do nome (Small, Micro, Reload, Strafe, Bounce, TS = target switch, Static, Smooth, Reactive, Click, Track, 1wXts = 1 wall X targets, Pokeball, Valorant).

## Categorias (as do benchmark Voltaic do KovaaK's)
- Clicking: Dynamic Clicking (alvo se mexendo, clicar no timing: Pasu, Popcorn), Static Clicking (alvos parados: 1wXts, ww5t, Pokeball, Tile Frenzy), Linear Clicking (trajetória previsível/linear: Frogtagon, Floating Heads).
- Tracking (segurar): Precise Tracking (alvo pequeno, suavidade: PGT, Snake Track, Smoothbot), Reactive Tracking (mudanças bruscas de direção: Aether, Ground, Air Angelic, Pasu Track), Control Tracking (alvo grande/movimentos amplos de braço: Raw Control, Controlsphere).
- Switching (trocar de alvo): Speed Switching (alvos parados/rápidos de matar: DotTS, EddieTS, voxTS), Evasive Switching (alvos que fogem: FlyTS, DriftTS, AvasiveTS), Stability Switching (alvos previsíveis exigindo estabilidade: ControlTS, Penta Bounce).
- Movement: Movement Aiming (o JOGADOR se move: counterstrafe, strafe aim, movimentação tipo Valorant/Apex).
- Other: Other (warm-up genérico, testes, cenários que não treinam mira de forma reconhecível).

## Campos
- skills: 1 a 4 do vocabulário. weaknesses: as fraquezas do Lakaim que o mapa ajuda a corrigir (0 a 3): overshoot (passa do alvo), correcoes (micro-ajustes demais/fica curto), antecipacao (chuta antes de ver), direcao (sai torto), reacao (lento para reagir), tempo-ate-abate (demora a matar), tracking-atras, tracking-a-frente, suavidade (tracking tremido), realinhar (viradas de direção), troca-lenta (troca de alvo), aproveitamento (segura fora do alvo), mira-baixa (crosshair placement), chegada-lenta-partida, overshoot-partida.
- lakaim_family: o cenário do Lakaim mais parecido (faisca=VT Pasu dynamic, grade=VT 1w4ts static, trilho=VT Frogtagon linear, fio=VT PGT precise, vespa=VT Aether reactive, orbita=VT Raw Control control, relampago=VT DotTS speed TS, esquiva=VT FlyTS evasive TS, ricochete=VT Penta Bounce stability TS) ou null se nenhum serve (Movement, Other).
- difficulty: pelo nome e pela descrição (Easy/Novice → Novice; Hard/Advanced/Small/Micro/Tiny tendem a subir). valorant: quanto o mapa transfere para o Valorant (headshot, microflick, strafe de inimigo, crosshair placement = high).
- summary: UMA frase em português do Brasil dizendo o que o mapa treina e como (sem copiar a descrição do autor).
- confidence: alta se nome/descrição/tags deixam claro; media se inferido do nome; baixa se é um nome opaco (ex.: "jane test", "vib 3 1of1").
Devolva exatamente um item por mapa recebido, com o mesmo `name`.
"""


def slug(name: str) -> str:
    s = unicodedata.normalize("NFKD", name.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:80] or "mapa"


def classify(client, batch: list[dict]) -> list[dict]:
    items = [
        {
            "name": m["name"],
            "description": (m.get("description") or "")[:300],
            "tags": m.get("tags") or [],
            "aimType": m.get("aimTypeDetail") or m.get("aimType"),
            "playlists": m.get("playlists", [])[:4],
        }
        for m in batch
    ]
    resp = client.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": json.dumps(items, ensure_ascii=False)}],
    )
    if resp.stop_reason not in ("end_turn", "stop_sequence"):
        raise RuntimeError(f"lote parou em {resp.stop_reason}")
    out = json.loads("".join(b.text for b in resp.content if b.type == "text"))["maps"]
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args(argv)

    src = json.loads(SRC.read_text(encoding="utf-8"))
    cache: dict[str, dict] = {} if args.force or not CACHE.exists() else json.loads(CACHE.read_text(encoding="utf-8"))
    todo = [m for m in src if m["name"] not in cache]
    if todo:
        client = llm.make_client()
        if client is None:
            print("sem credencial: defina CLAUDE_API_KEY", file=sys.stderr)
            return 2
        batches = [todo[i:i + BATCH] for i in range(0, len(todo), BATCH)]
        print(f"classificando {len(todo)} mapas em {len(batches)} lotes com {MODEL}", flush=True)

        def run(b):
            try:
                return classify(client, b)
            except Exception as e:  # noqa: BLE001 — o lote volta para a próxima rodada
                print(f"  lote falhou: {e}", flush=True)
                return []

        with ThreadPoolExecutor(args.workers) as pool:
            for got in pool.map(run, batches):
                for c in got:
                    cache[c["name"]] = c
                CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
                print(f"  {len(cache)}/{len(src)}", flush=True)

    maps, missing = [], []
    for m in sorted(src, key=lambda x: (-(len(x.get("playlists", []))), -(x.get("plays") or 0), x["name"])):
        c = cache.get(m["name"])
        if not c:
            missing.append(m["name"])
            continue
        sub = c["subcategory"] if c["subcategory"] in CATEGORIES.get(c["category"], []) else CATEGORIES[c["category"]][0]
        maps.append({
            "id": f"mapa:{slug(m['name'])}",
            "name": m["name"],
            "authors": m.get("authors") or ([m["author"]] if m.get("author") else []),
            "leaderboardId": m.get("leaderboardId"),
            "plays": m.get("plays"),
            "playlists": m.get("playlists", []),
            "kovaaks_tags": m.get("tags") or [],
            "category": c["category"],
            "subcategory": sub,
            "skills": c["skills"],
            "target": {"size": c["target_size"], "motion": c["target_motion"], "count": c["target_count"]},
            "difficulty": c["difficulty"],
            "valorant": c["valorant"],
            "weaknesses": c["weaknesses"],
            "lakaim_family": c["lakaim_family"],
            "summary": c["summary"],
            "confidence": c["confidence"],
        })
    seen: dict[str, int] = {}
    for m in maps:  # ids únicos mesmo com nomes que viram o mesmo slug
        n = seen.get(m["id"], 0)
        seen[m["id"]] = n + 1
        if n:
            m["id"] = f"{m['id']}-{n + 1}"
    OUT.write_text(json.dumps({
        "version": date.today().isoformat(),
        "about": "Mapas do KovaaK's das playlists inscritas do dono, classificados no esquema do Lakaim "
                 "(categorias do benchmark Voltaic + Movement/Other). Gerado por backend/kvk_maps/build.py.",
        "schema": {"categories": CATEGORIES, "skills": SKILLS, "weaknesses": WEAKNESSES, "levels": LEVELS},
        "maps": maps,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"mapas: {len(maps)} -> {OUT}; sem classificação: {len(missing)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
