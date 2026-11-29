"""Classifies the KovaaK's maps from the owner's playlists into Lakaim's schema.

Input: fonte/scenarios.json (the scenarios from the subscribed playlists, with what
the public KovaaK's API returns: description, tags, aim type, plays).
Output: lakaim/coach/kovaaks_maps.json (one record per map, which
search_knowledge reads as kind="mapa" cards).

Claude classifies in batches with structured output: the enums below are the
schema's closed vocabulary (no made-up categories).

    cd backend
    .venv/Scripts/python -m kvk_maps.build            # classifies what is missing
    .venv/Scripts/python -m kvk_maps.build --force    # reclassifies everything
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
# maps the owner removed (not on the Workshop, gone from KovaaK's): never listed again
EXCLUDED = HERE / "fonte" / "excluded.json"
OUT = HERE.parent / "lakaim" / "coach" / "kovaaks_maps.json"
CACHE = HERE / "fonte" / "classificacao.json"
MODEL = "claude-sonnet-5-5"
BATCH = 25

# ------------------------------------------------------------- the schema

CATEGORIES = {
    "Clicking": ["Dynamic Clicking", "Static Clicking", "Linear Clicking"],
    "Tracking": ["Precise Tracking", "Reactive Tracking", "Control Tracking"],
    "Switching": ["Speed Switching", "Evasive Switching", "Stability Switching"],
    "Movement": ["Movement Aiming"],
    "Other": ["Other"],
}
SUBCATEGORIES = [s for subs in CATEGORIES.values() for s in subs]
SKILLS = [
    "flick", "micro-adjustment", "speed", "precision", "reaction", "strafe reading", "smoothness", "reactivity",
    "arm control", "target switching", "stability", "vertical", "headshot", "crosshair placement",
    "player movement", "timing", "perception",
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
You classify scenarios (maps) from KovaaK's FPS Aim Trainer into the schema of Lakaim, an aim coach. For each map you get the exact name, the author's description, the tags, the aim type from the KovaaK's API and the names of the playlists it appears in. Use your knowledge of the KovaaK's community (Voltaic, Aimerz, Revosect, creators like Matty, Pasu, Popcorn, vox, Floating Heads, Air Angelic, PGT, TacFPS etc.) and the clues in the name (Small, Micro, Reload, Strafe, Bounce, TS = target switch, Static, Smooth, Reactive, Click, Track, 1wXts = 1 wall X targets, Pokeball, Valorant).

## Categories (those of the Voltaic KovaaK's benchmark)
- Clicking: Dynamic Clicking (moving target, click on timing: Pasu, Popcorn), Static Clicking (static targets: 1wXts, ww5t, Pokeball, Tile Frenzy), Linear Clicking (predictable/linear path: Frogtagon, Floating Heads).
- Tracking (holding): Precise Tracking (small target, smoothness: PGT, Snake Track, Smoothbot), Reactive Tracking (abrupt direction changes: Aether, Ground, Air Angelic, Pasu Track), Control Tracking (large target/wide arm movements: Raw Control, Controlsphere).
- Switching (switching targets): Speed Switching (static/quick-to-kill targets: DotTS, EddieTS, voxTS), Evasive Switching (targets that run away: FlyTS, DriftTS, AvasiveTS), Stability Switching (predictable targets demanding stability: ControlTS, Penta Bounce).
- Movement: Movement Aiming (the PLAYER moves: counterstrafe, strafe aim, Valorant/Apex-style movement).
- Other: Other (generic warm-up, tests, scenarios that do not train aim in a recognizable way).

## Fields
- skills: 1 to 4 from the vocabulary. weaknesses: the Lakaim weaknesses the map helps fix (0 to 3): overshoot (goes past the target), correcoes (too many micro-adjustments/falls short), antecipacao (guesses before seeing), direcao (starts off in the wrong direction), reacao (slow to react), tempo-ate-abate (slow to kill), tracking-atras, tracking-a-frente, suavidade (shaky tracking), realinhar (direction reversals), troca-lenta (target switching), aproveitamento (holds fire off the target), mira-baixa (crosshair placement), chegada-lenta-partida, overshoot-partida.
- lakaim_family: the most similar Lakaim scenario (faisca=VT Pasu dynamic, grade=VT 1w4ts static, trilho=VT Frogtagon linear, fio=VT PGT precise, vespa=VT Aether reactive, orbita=VT Raw Control control, relampago=VT DotTS speed TS, esquiva=VT FlyTS evasive TS, ricochete=VT Penta Bounce stability TS) or null if none fits (Movement, Other).
- difficulty: from the name and the description (Easy/Novice → Novice; Hard/Advanced/Small/Micro/Tiny tend to go up). valorant: how much the map transfers to Valorant (headshot, microflick, enemy strafe, crosshair placement = high).
- summary: ONE sentence in English saying what the map trains and how (without copying the author's description).
- confidence: alta if the name/description/tags make it clear; media if inferred from the name; baixa if the name is opaque (e.g. "jane test", "vib 3 1of1").
Return exactly one item per map received, with the same `name`.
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
        raise RuntimeError(f"batch stopped with {resp.stop_reason}")
    out = json.loads("".join(b.text for b in resp.content if b.type == "text"))["maps"]
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args(argv)

    src = json.loads(SRC.read_text(encoding="utf-8"))
    if EXCLUDED.exists():
        gone = set(json.loads(EXCLUDED.read_text(encoding="utf-8"))["names"])
        src = [m for m in src if m["name"] not in gone]
    cache: dict[str, dict] = {} if args.force or not CACHE.exists() else json.loads(CACHE.read_text(encoding="utf-8"))
    todo = [m for m in src if m["name"] not in cache]
    if todo:
        client = llm.make_client()
        if client is None:
            print("no credentials: set CLAUDE_API_KEY", file=sys.stderr)
            return 2
        batches = [todo[i:i + BATCH] for i in range(0, len(todo), BATCH)]
        print(f"classifying {len(todo)} maps in {len(batches)} batches with {MODEL}", flush=True)

        def run(b):
            try:
                return classify(client, b)
            except Exception as e:  # noqa: BLE001 — the batch is retried on the next run
                print(f"  batch failed: {e}", flush=True)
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
    for m in maps:  # unique ids even when names collapse to the same slug
        n = seen.get(m["id"], 0)
        seen[m["id"]] = n + 1
        if n:
            m["id"] = f"{m['id']}-{n + 1}"
    OUT.write_text(json.dumps({
        "version": date.today().isoformat(),
        "about": "KovaaK's maps from the owner's subscribed playlists, classified into Lakaim's schema "
                 "(Voltaic benchmark categories + Movement/Other). Generated by backend/kvk_maps/build.py.",
        "schema": {"categories": CATEGORIES, "skills": SKILLS, "weaknesses": WEAKNESSES, "levels": LEVELS},
        "maps": maps,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"maps: {len(maps)} -> {OUT}; unclassified: {len(missing)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
