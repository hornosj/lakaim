"""Gives every KovaaK's map a technique profile, from its own .sce (ADR 0016, step 3).

The first classification (build.py) read only the name, the description and the
tags. Now the real parameters exist (kovaaks_sce/, ADR 0015), so:

1. **Code** reads each compacted .sce into features (target count and size,
   speed, dodge profile, lifetime, health and regeneration, weapon, scoring,
   spawn spread and spawn cones) and derives the map's **mechanics** from a
   closed vocabulary (`MECHANICS`). Those are facts, not opinions, and the
   composer borrows them to build phases.
2. **Claude** (Sonnet 5.5, structured output, once, cached) reads the features,
   the mechanics, the name, the author's description and the old classification,
   and gives a weight 0–3 to each technique of `lakaim.techniques` plus the
   map's demand in one sentence.

Output: `techniques`, `mechanics`, `features` and `demand` on each map of
lakaim/coach/kovaaks_maps.json. Cache: fonte/techniques.json (by map name).

    cd backend
    .venv/Scripts/python -m kvk_maps.techniques_build             # what is missing
    .venv/Scripts/python -m kvk_maps.techniques_build --force     # everything again
    .venv/Scripts/python -m kvk_maps.techniques_build --features  # features only, no LLM

By default it runs through the Claude Code subscription (`claude -p`, the owner's
choice: batch jobs do not go through the paid API), with MCP, skills, hooks and
the dynamic prompt sections turned off so each call carries ~3k tokens of context.
`--via api` uses the API key instead.

Calibration (2026-11-29, the owner's 30 blind labels in evals/techniques_labels.json):
"grip" means FLUIDITY (a loose hand on small targets, in switching and in tracking),
small-target clicking is "micro" more than "braking", and "strafe_follow" only when
following a strafing target is the main demand. Five labeled maps are given as
examples (`EXAMPLES`); the agreement eval reports the other 25 apart.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from lakaim import techniques
from lakaim.coach import llm

HERE = Path(__file__).parent
MAPS = HERE.parent / "lakaim" / "coach" / "kovaaks_maps.json"
SCE = HERE.parent / "lakaim" / "coach" / "kovaaks_sce"
CACHE = HERE / "fonte" / "techniques.json"
MODEL = "claude-sonnet-5-5"  # ADR 0010: Sonnet 5.5 for classification and generation
BATCH = 20
LABELS = HERE.parent / "evals" / "techniques_labels.json"
# labeled maps shown to the model as examples; the agreement eval leaves them out
EXAMPLES = ["mapa:cooler-taf", "mapa:e1se-microtrack", "mapa:1wall-2targets-far-smaller-denserer",
            "mapa:pureg-pasu-switch", "mapa:counterstrafing-floating-heads"]

TECH_IDS = [t.id for t in techniques.TECHNIQUES]

# What a map DOES, read from the file. The composer picks phases from these.
MECHANICS = {
    "static": "targets do not move",
    "strafe": "targets strafe left and right (ADAD)",
    "reactive_dodge": "targets react to the crosshair or change direction erratically",
    "vertical_motion": "targets jump, fall or fly (vertical motion)",
    "abilities": "targets dash, blink or launch (sudden jumps in position)",
    "timed_targets": "targets disappear after a short time (≤ 1.5 s)",
    "regen": "targets regenerate health",
    "multi_hit": "a target needs several hits or continuous fire to die",
    "one_shot": "one hit kills",
    "tracking_score": "scored by damage over time (hold on the target)",
    "accuracy_score": "the score is multiplied by accuracy (misses cost)",
    "head_hitbox": "targets have a separate head hitbox (headshots matter)",
    "spawn_near_crosshair": "targets spawn inside a small cone around the crosshair (micro flicks)",
    "spawn_outside_view": "targets spawn outside the field of view (turn to find them)",
    "wide_spread": "targets spawn far apart (≥ 50° between spawns)",
    "tight_cluster": "targets spawn close together (≤ 15°)",
    "vertical_spread": "spawns spread vertically (≥ 15°)",
    "multiple_targets": "two or more targets at once",
    "tiny_target": "target angular radius ≤ 0.5°",
    "large_target": "target angular radius ≥ 2°",
    "fast_target": "target angular speed ≥ 60°/s",
    "player_moves": "the player moves (WASD) — Lakaim keeps the player still",
    "projectile": "the weapon fires projectiles with travel time",
}


def _eye(c: dict) -> list[float]:
    from kvk_maps.sce import eye_height

    ps = c["map"]["playerSpawns"][0]
    return [ps[0], ps[1] + eye_height(c["player"]["char"] or {}), ps[2]]


def _angles(eye: list[float], p: list[float]) -> tuple[float, float, float]:
    dx, dy, dz = p[0] - eye[0], p[1] - eye[1], p[2] - eye[2]
    horiz = math.hypot(dx, dz)
    return math.degrees(math.atan2(dx, dz)), math.degrees(math.atan2(dy, max(horiz, 1e-6))), math.dist(eye, p)


def _spread(values: list[float]) -> float:
    """Span of a set of yaw angles, the smallest arc that holds them all."""
    if len(values) < 2:
        return 0.0
    v = sorted(a % 360 for a in values)
    gaps = [b - a for a, b in zip(v, v[1:])] + [360 - v[-1] + v[0]]
    return 360 - max(gaps)


def features(c: dict, summary: dict) -> dict:
    """The map's facts, from the compacted .sce (kvk_maps/sce.py compact) and its summary."""
    first = [c["profiles"][s["profiles"][0]] for s in c["slots"] if s["profiles"] and s["profiles"][0] in c["profiles"]]
    chars = [p["char"] for p in first]
    w = c["player"]["weapon"]
    eye = _eye(c)
    yaws, pitches, dists = [], [], []
    for p in c["map"]["botSpawns"][:400]:
        box = p[4].get("box") if len(p) > 4 and isinstance(p[4], dict) else None
        xyz = [(box[0][i] + box[1][i]) / 2 for i in range(3)] if box else p[:3]
        h = chars[0]["height"] / 2 if chars else 0
        y, pt, d = _angles(eye, [xyz[0], xyz[1] + h, xyz[2]])
        yaws.append(y), pitches.append(pt), dists.append(d)
    dist = summary.get("distance") or (sum(dists) / len(dists) if dists else 1000)
    # random spawn offsets add spread around each spawn (Unreal axes: [fwd, right, up])
    off_h = max((max(abs(ch["spawnOffMax"][0] - ch["spawnOffMin"][0]), abs(ch["spawnOffMax"][1] - ch["spawnOffMin"][1]))
                 for ch in chars), default=0.0)
    off_v = max((ch["spawnOffMax"][2] - ch["spawnOffMin"][2] for ch in chars), default=0.0)
    yaw_spread = _spread(yaws) + math.degrees(2 * math.atan2(off_h / 2, max(dist, 1)))
    pitch_spread = (max(pitches) - min(pitches) if pitches else 0.0) + math.degrees(2 * math.atan2(off_v / 2, max(dist, 1)))
    # a bot standing still still carries a dodge profile and a default jump: only bots that move count
    movers = [p for p in first if p["char"]["speed"] > 0]
    dodges = [d for p in movers for d in p.get("dodges", [])]
    lives = [ch["life"] for ch in chars if ch.get("life")]
    dmg = w["damage"] * max(1, w["shots"])
    hits = max((ch["health"] / dmg for ch in chars if dmg > 0), default=1.0)
    block = [ch for ch in chars if ch.get("blockFov")]
    sc = c["score"]
    return {
        "targets": summary.get("targets", len(c["slots"])),
        "radius_deg": summary.get("radius_deg"),
        "speed_deg_s": summary.get("speed_deg", 0.0),
        "interaction": summary.get("interaction"),
        "timelimit_s": c.get("timelimit"),
        "weapon_auto": bool(w["auto"]),
        "projectile": w["type"] == "Projectile",
        "hits_to_kill": round(hits, 1),
        "regen": any(ch["regen"] > 0 for ch in chars),
        "lifetime_s": round(min(lives), 2) if lives else None,
        "respawn_s": round(max((ch["respawn"][1] for ch in chars), default=0.0), 2),
        "strafe": any(d["lr"] for d in dodges),
        "reactive": any(d["react"] or d["mimic"] for d in dodges),
        "jumps": any(d["jumpFreq"] > 0 for d in dodges) and any(p["char"]["jump"] > 0 for p in movers),
        "flying": any(p["char"]["gravity"] == 0 for p in movers) and any(d["fb"] for d in dodges),
        "switch_s": round(min((d["lrTime"][0] for d in dodges if d["lr"]), default=0.0), 2) or None,
        "accel": max((p["char"]["accel"] for p in movers), default=0.0),
        "abilities": sum(len(ch.get("moves") or []) for ch in chars),
        "head_hitbox": any(ch["head"] for ch in chars),
        "head_mult": w.get("headMult") if any(ch["head"] for ch in chars) else None,
        "accuracy_score": bool(sc.get("multAccuracy")),
        "score_per_damage": bool(sc.get("perDamage")),
        "score_per_kill": bool(sc.get("perKill")),
        "spawn_cone_deg": round(max(ch["blockFov"] for ch in block), 1) if block else None,
        "spawn_cone_inside": bool(block and all(ch["blockInvert"] for ch in block)),
        "yaw_spread_deg": round(yaw_spread, 1),
        "pitch_spread_deg": round(pitch_spread, 1),
        "player_moves": bool(summary.get("player_moves")),
    }


def mechanics(f: dict) -> list[str]:
    m = []
    moving = (f["speed_deg_s"] or 0) > 0
    if not moving and not f["abilities"]:
        m.append("static")
    if moving and f["strafe"]:
        m.append("strafe")
    if f["reactive"]:
        m.append("reactive_dodge")
    if f["jumps"] or f["flying"]:
        m.append("vertical_motion")
    if f["abilities"]:
        m.append("abilities")
    if f["lifetime_s"] is not None and f["lifetime_s"] <= 1.5:
        m.append("timed_targets")
    if f["regen"]:
        m.append("regen")
    if f["interaction"] == "track":
        m.append("tracking_score")
    elif f["hits_to_kill"] > 1.01 or f["interaction"] == "hold-kill":
        m.append("multi_hit")
    else:
        m.append("one_shot")
    if f["accuracy_score"]:
        m.append("accuracy_score")
    if f["head_hitbox"]:
        m.append("head_hitbox")
    if f["spawn_cone_deg"]:
        m.append("spawn_near_crosshair" if f["spawn_cone_inside"] else "spawn_outside_view")
    if f["yaw_spread_deg"] >= 50:
        m.append("wide_spread")
    elif f["yaw_spread_deg"] <= 15 and (f["targets"] >= 2 or not moving):
        m.append("tight_cluster")
    if f["pitch_spread_deg"] >= 15:
        m.append("vertical_spread")
    if f["targets"] >= 2:
        m.append("multiple_targets")
    r = f["radius_deg"] or 1.0
    if r <= 0.5:
        m.append("tiny_target")
    elif r >= 2.0:
        m.append("large_target")
    if (f["speed_deg_s"] or 0) >= 60:
        m.append("fast_target")
    if f["player_moves"]:
        m.append("player_moves")
    if f["projectile"]:
        m.append("projectile")
    return m


# ------------------------------------------------------------- the LLM part

WEIGHT = {"type": "integer", "enum": [0, 1, 2, 3]}
ITEM = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "techniques": {"type": "object", "properties": {t: WEIGHT for t in TECH_IDS},
                       "required": TECH_IDS, "additionalProperties": False},
        "top3": {"type": "array", "items": {"type": "string", "enum": TECH_IDS}, "minItems": 3, "maxItems": 3},
        "demand": {"type": "string"},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
    },
    "required": ["name", "techniques", "top3", "demand", "confidence"],
    "additionalProperties": False,
}
SCHEMA = {"type": "object", "properties": {"maps": {"type": "array", "items": ITEM}},
          "required": ["maps"], "additionalProperties": False}


def _examples() -> str:
    if not LABELS.exists():
        return ""
    labels = {lab["map"]: lab for lab in json.loads(LABELS.read_text(encoding="utf-8"))["labels"]}
    maps = {m["id"]: m for m in json.loads(MAPS.read_text(encoding="utf-8"))["maps"]}
    out = []
    for mid in EXAMPLES:
        lab, m = labels.get(mid), maps.get(mid)
        if lab and m and lab["techniques"]:
            out.append(f"- {m['name']} (mechanics: {', '.join(m.get('mechanics') or [])}) -> top3 {lab['techniques']}")
    return "\n".join(out)


def _system() -> str:
    lines = []
    for t in techniques.TECHNIQUES:
        lines.append(f"- {t.id} — {t.name}: {t.what} Trained by: {'; '.join(t.trains_with)}.")
    mech = "\n".join(f"- {k}: {v}" for k, v in MECHANICS.items())
    return f"""\
You rate KovaaK's aim-trainer maps by the aim techniques they train, for Lakaim, an aim coach. Each map comes with FACTS read from its scenario file (.sce): the features and the mechanics derived from them. Trust the facts over the name; use the name, the author's description and the earlier classification only to fill in intent (e.g. "Valorant", "micro", "reading").

## Techniques (fixed vocabulary)
{chr(10).join(lines)}

## Mechanics (derived from the file)
{mech}

## Weights
For EVERY technique give 0–3: 0 = not trained; 1 = touched on the side; 2 = a real component; 3 = the map is built around it (it isolates or exaggerates it, the score punishes failing it). Most maps have one or two 3s and several 0s; avoid rating everything 1–2. Reason from the constraint the map imposes, e.g.:
- timed targets or spawn far from the last target → reaction, commit;
- static or small targets, tight clusters, accuracy-weighted score → braking, micro, shot_timing;
- a spawn cone inside the view (micro flicks) → micro, braking;
- head hitbox, vertical spread, vertical motion → vertical;
- strafe with short switches or reactive dodges → strafe_follow (if tracking or clicking a strafer), reactive tracking is strafe_follow + smooth_tracking;
- tracking score on smooth paths, small target → smooth_tracking, grip; large target over the whole wall → arm_control;
- several targets at once or multi-hit kills → switching;
- wide spread (≥ 50°) → arm_control, commit;
- placement (crosshair placement) only when targets appear at fixed, predictable spots at head height.
`player_moves`: Lakaim keeps the player still; rate what remains.

## Calibration from an experienced player's labels (follow it)
- grip means FLUIDITY: the loose, tension-free hand a map demands to perform well. It is NOT only tracking: tiny targets punish a tense hand (it shakes), fast target switching needs loose transitions between targets (a stiff hand switches slowly), smooth tracking needs it too. Rate grip 2-3 whenever the map's targets are small or the switching is fast or the tracking is precise; the player picked it in more than half of the maps.
- Clicking small, still or slow targets is first of all micro (micro-adjustment); keep braking for maps whose point is stopping a LARGE flick exactly (far spawns, overshoot-prone distances).
- strafe_follow only when following a strafing target (ADAD-like) is the map's main demand; a target that merely moves is smooth_tracking or reaction.
- reaction and flick_start go together on maps where targets appear suddenly (timed targets, spawn far from the previous one).

## top3
List the three techniques that matter most for THIS map, most important first, with no ties: the weights may tie, the top3 may not. The top3 must agree with the weights (each of them weighted 2 or 3 when possible).

## Examples (the experienced player's own top3)
""" + _examples() + """

demand: ONE sentence on what the map forces the hand to do (the constraint), in English, not a copy of the description.
confidence: high when the facts make it clear, medium when inferred, low when the file is ambiguous.
Return exactly one item per map, with the same `name`."""


def classify(client, batch: list[dict]) -> list[dict]:
    items = [{"name": m["name"], "description": (m.get("description") or "")[:240],
              "earlier": {"subcategory": m.get("subcategory"), "skills": m.get("skills"), "summary": m.get("summary")},
              "features": m["features"], "mechanics": m["mechanics"]} for m in batch]
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=[{"type": "text", "text": _system(), "cache_control": {"type": "ephemeral"}}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": json.dumps(items, ensure_ascii=False)}],
    )
    if resp.stop_reason not in ("end_turn", "stop_sequence"):
        raise RuntimeError(f"batch stopped with {resp.stop_reason}")
    u = resp.usage
    out = json.loads("".join(b.text for b in resp.content if b.type == "text"))["maps"]
    cost = llm.cost_usd(MODEL, u.input_tokens, u.output_tokens, u.cache_creation_input_tokens or 0,
                        u.cache_read_input_tokens or 0)
    return out, cost


def classify_cli(batch: list[dict]) -> tuple[list[dict], float]:
    """The same request through the Claude Code subscription (claude -p). Returns the
    items and the list-price equivalent the CLI reports (not billed to the API)."""
    exe = shutil.which("claude.cmd") or shutil.which("claude")
    items = [{"name": m["name"], "description": (m.get("description") or "")[:240],
              "earlier": {"subcategory": m.get("subcategory"), "skills": m.get("skills"), "summary": m.get("summary")},
              "features": m["features"], "mechanics": m["mechanics"]} for m in batch]
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write(_system())
        sys_path = f.name
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "CLAUDE_API_KEY")}
    try:
        proc = subprocess.run(
            [exe, "-p", "--model", MODEL, "--output-format", "json", "--json-schema", json.dumps(SCHEMA),
             "--system-prompt-file", sys_path, "--tools", "", "--strict-mcp-config", "--disable-slash-commands",
             "--exclude-dynamic-system-prompt-sections", "--no-session-persistence",
             "--settings", json.dumps({"disableAllHooks": True})],
            input="Rate these maps:\n" + json.dumps(items, ensure_ascii=False), capture_output=True, text=True,
            encoding="utf-8", env=env, timeout=600)
    finally:
        os.unlink(sys_path)
    if proc.returncode != 0:
        raise RuntimeError(f"claude -p exited {proc.returncode}: {proc.stderr[-300:] or proc.stdout[-300:]}")
    out = json.loads(proc.stdout)
    data = out.get("structured_output")
    if not data:
        raise RuntimeError(f"no structured output: {str(out.get('result'))[:200]}")
    return data["maps"], float(out.get("total_cost_usd") or 0.0)


def load_sce(wid: str) -> dict | None:
    p = SCE / f"{wid}.json.gz"
    return json.loads(gzip.open(p).read()) if p.exists() else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--features", action="store_true", help="write features and mechanics only (no LLM)")
    ap.add_argument("--limit", type=int, default=0, help="classify at most N maps (a trial run)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--via", choices=["cli", "api"], default="cli", help="cli = Claude Code subscription (default)")
    args = ap.parse_args(argv)

    doc = json.loads(MAPS.read_text(encoding="utf-8"))
    index = json.loads((SCE / "index.json").read_text(encoding="utf-8"))  # map id -> .sce summary
    for m in doc["maps"]:
        summ = index.get(m["id"])
        sce = load_sce(summ["workshop_id"]) if summ else None
        if sce is None:
            m.pop("features", None)
            m["mechanics"] = []
            continue
        m["features"] = features(sce, summ)
        m["mechanics"] = mechanics(m["features"])
        if not m.get("description"):
            m["description"] = sce.get("description") or ""

    cache: dict[str, dict] = {} if args.force or not CACHE.exists() else json.loads(CACHE.read_text(encoding="utf-8"))
    todo = [m for m in doc["maps"] if m.get("features") and m["name"] not in cache]
    if args.limit:
        todo = todo[: args.limit]
    if todo and not args.features:
        client = None
        if args.via == "api":
            client = llm.make_client()
            if client is None:
                print("no credentials: set CLAUDE_API_KEY", file=sys.stderr)
                return 2
        batches = [todo[i:i + BATCH] for i in range(0, len(todo), BATCH)]
        print(f"rating {len(todo)} maps in {len(batches)} batches with {MODEL} via {args.via}", flush=True)
        total = 0.0

        def run(b):
            try:
                return classify(client, b) if args.via == "api" else classify_cli(b)
            except Exception as e:  # noqa: BLE001 — the batch is retried on the next run
                print(f"  batch failed: {e}", flush=True)
                return [], 0.0

        names = {m["name"] for m in todo}
        with ThreadPoolExecutor(args.workers) as pool:
            for got, cost in pool.map(run, batches):
                total += cost
                for c in got:
                    if c["name"] in names:
                        cache[c["name"]] = c
                CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
                print(f"  {len(cache)} rated, US$ {total:.3f} so far" + (" (list-price equivalent, subscription)" if args.via == "cli" else ""), flush=True)

    missing = 0
    for m in doc["maps"]:
        c = cache.get(m["name"])
        if c and m.get("features"):
            m["techniques"] = c["techniques"]
            if c.get("top3"):
                m["technique_top3"] = c["top3"]
            m["demand"] = c["demand"]
            m["technique_confidence"] = c["confidence"]
        else:
            for k in ("techniques", "technique_top3", "demand", "technique_confidence"):
                m.pop(k, None)
            missing += 1
    doc.setdefault("schema", {})["techniques"] = "weight 0–3 per lakaim.techniques id, from the .sce facts (ADR 0016)"
    doc["schema"]["mechanics"] = MECHANICS
    MAPS.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(doc['maps']) - missing} maps with a technique profile, {missing} without", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
