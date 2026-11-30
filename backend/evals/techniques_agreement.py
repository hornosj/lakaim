"""How well the maps' technique profiles (kvk_maps/techniques_build.py) agree with
the owner's blind labels (the labeling artifact, collection `labels`).

Per labeled map:
- `hit@3`: share of the owner's picks (up to 3) that are among the model's top 3
  techniques (ties at the third weight count as top 3);
- `first`: the owner's FIRST pick got weight ≥ 2 from the model;
- `weight`: mean model weight (0–3) of the owner's picks.
Baseline: the same hit@3 if the model's top 3 were 3 random techniques (3/13 ≈ 23%).

When a map has an ordered `technique_top3` (classification v2) it is used as is: no
ties. The maps shown to the model as examples (techniques_build.EXAMPLES) are
reported apart ("held out" = the others).

    python -m evals.techniques_agreement                  # the labels saved in evals/techniques_labels.json
    python -m evals.techniques_agreement <folder>         # labels/*.json from an ArtifactData out_dir
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from lakaim import techniques

MAPS = Path(__file__).parent.parent / "lakaim" / "coach" / "kovaaks_maps.json"


def top3(profile: dict[str, int]) -> set[str]:
    ranked = sorted(profile.values(), reverse=True)
    cut = ranked[2] if len(ranked) >= 3 else 0
    return {t for t, w in profile.items() if w >= max(cut, 1)}


def agreement(labels: list[dict], maps: dict[str, dict], skip: set[str] | None = None) -> dict:
    rows = []
    for lab in labels:
        picks = [t for t in lab.get("techniques") or [] if t in techniques.BY_ID]
        m = maps.get(lab.get("map"))
        if lab.get("skip") or not picks or not m or not m.get("techniques") or lab.get("map") in (skip or set()):
            continue
        prof = m["techniques"]
        top = set(m["technique_top3"]) if m.get("technique_top3") else top3(prof)
        rows.append({
            "map": m["name"],
            "owner": picks,
            "model_top": m.get("technique_top3") or sorted(top, key=lambda t: -prof[t]),
            "hit3": sum(t in top for t in picks) / len(picks),
            "first": prof.get(picks[0], 0) >= 2,
            "weight": sum(prof.get(t, 0) for t in picks) / len(picks),
            "note": lab.get("note") or "",
        })
    n = len(rows)
    return {
        "labeled": n,
        "hit3": sum(r["hit3"] for r in rows) / n if n else None,
        "first": sum(r["first"] for r in rows) / n if n else None,
        "weight": sum(r["weight"] for r in rows) / n if n else None,
        "baseline_hit3": 3 / len(techniques.TECHNIQUES),
        "rows": rows,
    }


def main(argv: list[str]) -> int:
    if argv:
        labels = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(argv[0]).rglob("*.json"))]
        labels = [lab.get("data", lab) for lab in labels]
    else:
        labels = json.loads((Path(__file__).parent / "techniques_labels.json").read_text(encoding="utf-8"))["labels"]
    maps = {m["id"]: m for m in json.loads(MAPS.read_text(encoding="utf-8"))["maps"]}
    from kvk_maps.techniques_build import EXAMPLES

    held = agreement(labels, maps, skip=set(EXAMPLES))
    res = agreement(labels, maps)
    for r in sorted(res["rows"], key=lambda r: r["hit3"]):
        print(f"{r['hit3']:.2f} {'✓' if r['first'] else '✗'} {r['map'][:40]:40s} owner {r['owner']}  model {r['model_top']}"
              + (f"  ({r['note']})" if r["note"] else ""))
    if res["labeled"]:
        print(f"\n{res['labeled']} maps · hit@3 {res['hit3']:.0%} (random {res['baseline_hit3']:.0%}) · "
              f"owner's first pick weighted ≥ 2: {res['first']:.0%} · mean weight of owner's picks {res['weight']:.2f}/3")
        if held["labeled"] != res["labeled"]:
            print(f"held out ({held['labeled']} maps, not shown as examples): hit@3 {held['hit3']:.0%} · "
                  f"first pick ≥ 2: {held['first']:.0%} · mean weight {held['weight']:.2f}/3")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
