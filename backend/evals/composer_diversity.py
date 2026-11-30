"""Do different hands get different drills? Runs the generator agent (the real model)
on one recording under several technique-gap profiles and compares what comes out.

Each profile replaces the recording's technique diagnosis (`technique` in duels.json);
the numbers the blocks use (head size, strafe, duel angles) stay those of the
recording, so any difference in the drills comes from the gaps alone.

    python -m evals.composer_diversity <recording folder> [--profiles a,b,...]

Reports, per profile, the blocks and techniques of the drill and whether it followed
the profile's drill targets; then the share of drill pairs that share their opening
block and the mean overlap (Jaccard) of the block sets. Costs one generator run per
profile (~US$ 0.03 each through the API).
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from itertools import combinations
from pathlib import Path

from lakaim import composer, recording
from lakaim.coach import agent, llm
from lakaim.coach.store import Store

NAMES = {
    "reaction": "Reaction", "flick_start": "Flick start", "braking": "Braking", "commit": "Committing to the flick",
    "micro": "Micro-adjustment", "shot_timing": "Shot timing", "vertical": "Vertical control",
    "placement": "Crosshair placement", "strafe_follow": "Following a strafing head", "grip": "Light grip (fluidity)",
}

# gap profiles of imaginary players (technique, gap): the shape of each hand
PROFILES = {
    "her": [("braking", 0.79), ("grip", 0.69), ("commit", 0.65), ("shot_timing", 0.61), ("vertical", 0.3)],
    "tracker": [("strafe_follow", 0.85), ("grip", 0.7), ("reaction", 0.45), ("braking", 0.2)],
    "slow": [("reaction", 0.9), ("commit", 0.7), ("flick_start", 0.55), ("micro", 0.2)],
    "low_crosshair": [("vertical", 0.9), ("placement", 0.75), ("micro", 0.4), ("reaction", 0.1)],
    "fisher": [("micro", 0.85), ("shot_timing", 0.6), ("braking", 0.45), ("grip", 0.3)],
}


def diagnosis(profile: list[tuple[str, float]]) -> dict:
    rows = []
    for tech, gap in profile:
        rows.append({"technique": tech, "name": NAMES.get(tech, tech), "gap": gap, "confidence": "high",
                     "evidence": [{"measure": tech, "label": f"{NAMES.get(tech, tech)} score", "value": round(gap * 100),
                                   "unit": "%", "n": 40, "good": 20, "poor": 80, "gap": gap}]})
    return {"techniques": sorted(rows, key=lambda r: -r["gap"]), "notes": [], "bounds": "synthetic profile"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("recording")
    ap.add_argument("--profiles", default="real," + ",".join(PROFILES))
    args = ap.parse_args(argv)
    client = llm.make_client()
    if client is None:
        print("no credentials: set CLAUDE_API_KEY")
        return 2
    src = Path(args.recording)
    base = recording.extract(recording.load(src)).to_dict()
    results, cost = {}, 0.0
    with tempfile.TemporaryDirectory() as tmp:
        for name in args.profiles.split(","):
            store = Store(Path(tmp) / name)
            rid = store.new_recording({"name": f"{src.name} as {name}"})
            folder = store.recording_dir(rid)
            for f in ("manifest.json",):
                shutil.copy(src / f, folder / f)
            rep = dict(base)
            if name != "real":
                rep["technique"] = diagnosis(PROFILES[name])
            (folder / "duels.json").write_text(json.dumps(rep), encoding="utf-8")
            res = agent.generate_map(store, rid, client=client)
            cost += res.usd
            spec = next((g for g in store.generated() if g.get("id") == (res.spec or {}).get("id")), None)
            want = composer.targets(rep["technique"]["techniques"])
            if spec is None or not spec.get("phases"):
                results[name] = {"blocks": [], "techs": [], "want": want, "ok": False}
                print(f"{name:14s} no composed drill ({res.tool_calls})")
                continue
            blocks = [p["block"] for p in spec["phases"]]
            techs = [p["technique"] for p in spec["phases"]]
            ok = techs[0] == want[0] and all(t in want for t in techs)
            results[name] = {"blocks": blocks, "techs": techs, "want": want, "ok": ok}
            print(f"{name:14s} targets {want}\n{'':14s} drill   {list(zip(techs, blocks))}  {'follows' if ok else 'DRIFTS'}"
                  f"  US$ {res.usd:.3f}")
    made = {k: v for k, v in results.items() if v["blocks"]}
    pairs = list(combinations(made.values(), 2))
    if pairs:
        same_open = sum(a["blocks"][0] == b["blocks"][0] for a, b in pairs) / len(pairs)
        jac = sum(len(set(a["blocks"]) & set(b["blocks"])) / len(set(a["blocks"]) | set(b["blocks"])) for a, b in pairs) / len(pairs)
        distinct = len({tuple(v["blocks"]) for v in made.values()})
        print(f"\n{len(made)} drills · {distinct} distinct · same opening block in {same_open:.0%} of pairs · "
              f"mean block overlap {jac:.0%} · followed the gaps: {sum(v['ok'] for v in made.values())}/{len(made)} · US$ {cost:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
