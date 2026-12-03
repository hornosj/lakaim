"""Does the MEASURED map profile (coach/map_punish.json: what each defect costs a
simulated player on the map) agree with the owner's blind labels better than the
LLM's reading of the map's rules (kovaaks_maps.json `technique_top3`, 53% hit@3 on
the held-out maps)?

Each technique gets the cost of the defects that stand for it; the top 3 techniques
by cost are compared with the owner's picks with the same hit@3 as
evals/techniques_agreement.py. Techniques no defect stands for (placement,
switching) can never be picked by the measured profile: that is reported.

    python -m evals.humanbot.punish_agreement
"""

from __future__ import annotations

import json
from pathlib import Path

from lakaim import techniques

ROOT = Path(__file__).resolve().parents[2]
MAPS = ROOT / "lakaim" / "coach" / "kovaaks_maps.json"
PUNISH = ROOT / "lakaim" / "coach" / "map_punish.json"
LABELS = ROOT / "evals" / "techniques_labels.json"

TECH_DEFECTS = {
    "reaction": ["slow_reaction"],
    "flick_start": ["flick_noise"],
    "braking": ["overflick", "tension_stop"],
    "commit": ["heavy_underflick"],
    "micro": ["micro_noise", "finger_noise"],
    "shot_timing": ["shoot_through", "over_confirm"],
    "vertical": ["vertical"],
    "strafe_follow": ["no_predict", "over_predict"],
    "grip": ["death_grip", "loose_grip"],
    "smooth_tracking": ["jerky_pursuit", "no_predict"],
    "arm_control": ["arm_noise"],
}


SCALE: dict[str, float] = {}  # per defect: its typical cost over all maps (set in main)


def measured_profile(costs: dict[str, float], relative: bool = True) -> dict[str, float]:
    """Technique score = the cost of its defects on this map; `relative`: divided by
    what that defect costs on a typical map, so a map scores high on what it punishes
    MORE than other maps do (what it trains), not on what hurts everywhere."""
    def c(d: str) -> float:
        v = max(0.0, -costs.get(d, 0.0))
        return v / SCALE.get(d, 1.0) if relative else v
    return {t: max((c(d) for d in ds), default=0.0) for t, ds in TECH_DEFECTS.items()}


def main() -> None:
    maps = {m["id"]: m for m in json.loads(MAPS.read_text(encoding="utf-8"))["maps"]}
    punish = json.loads(PUNISH.read_text(encoding="utf-8"))
    labels = json.loads(LABELS.read_text(encoding="utf-8"))["labels"]
    try:
        from kvk_maps.techniques_build import EXAMPLES  # the maps shown to the LLM as examples

        examples = {e if isinstance(e, str) else e.get("id") for e in EXAMPLES}
    except Exception:  # noqa: BLE001
        examples = set()
    import statistics

    for d in {x for ds in TECH_DEFECTS.values() for x in ds}:
        vals = [max(0.0, -v["costs"].get(d, 0.0)) for v in punish.values() if v.get("playable", True)]
        SCALE[d] = max(1.0, statistics.median(vals)) if vals else 1.0
    import os

    relative = os.environ.get("RAW") != "1"
    rows = []
    for lab in labels:
        picks = [t for t in lab.get("techniques") or [] if t in techniques.BY_ID]
        mid = lab.get("map")
        if lab.get("skip") or not picks or mid not in maps or mid not in punish:
            continue
        prof = measured_profile(punish[mid]["costs"], relative)
        top = [t for t, _ in sorted(prof.items(), key=lambda x: -x[1])[:3]]
        llm = maps[mid].get("technique_top3") or []
        rows.append({
            "map": maps[mid]["name"], "held_out": mid not in examples, "owner": picks,
            "measured": top, "llm": llm,
            "hit_measured": sum(t in top for t in picks) / len(picks),
            "hit_llm": sum(t in llm for t in picks) / len(picks) if llm else None,
            "unreachable": sum(t not in TECH_DEFECTS for t in picks) / len(picks),
        })
    for scope in ("all", "held_out"):
        rs = [r for r in rows if scope == "all" or r["held_out"]]
        if not rs:
            continue
        hm = sum(r["hit_measured"] for r in rs) / len(rs)
        hl = [r["hit_llm"] for r in rs if r["hit_llm"] is not None]
        un = sum(r["unreachable"] for r in rs) / len(rs)
        print(f"{scope:9} maps {len(rs):2}  measured hit@3 {hm:.0%}   LLM hit@3 {sum(hl) / len(hl):.0%}   "
              f"owner picks no defect stands for: {un:.0%}   random {3 / len(techniques.TECHNIQUES):.0%}")
    print()
    for r in rows:
        print(f"  {r['map'][:34]:34} owner {','.join(r['owner']):32} measured {','.join(r['measured']):38} "
              f"llm {','.join(r['llm'])}")


if __name__ == "__main__":
    main()
