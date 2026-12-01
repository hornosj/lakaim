"""What each catalog map punishes, measured: the human motor model
(web/scripts/humanbot) played every map with and without each motor defect;
the cost of a defect on a map is the drop in performance against the same
player, same seed, without it (kills/min × √accuracy, or time on target).

    python -I kvk_maps/punish_build.py <results folder> [<results folder> ...]

Writes lakaim/coach/map_punish.json:
    {map id: {"costs": {defect: median % change}, "playable": bool, "n": pairs}}
A map the simulated player could not play (no kills and almost no time on target)
is kept with playable=false, so the recommender skips it.
"""

from __future__ import annotations

import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAPS = HERE.parent / "lakaim" / "coach" / "kovaaks_maps.json"
OUT = HERE.parent / "lakaim" / "coach" / "map_punish.json"


def perf(r: dict) -> float:
    if r["kills"] >= 3:
        acc = r.get("accuracy")
        return r["killsPerMin"] * (math.sqrt(acc) if acc is not None else 1.0)
    return 100.0 * r["onTargetFrac"]


def main(folders: list[str]) -> int:
    rows = []
    for f in folders:
        p = Path(f) / "results.jsonl"
        if p.exists():
            rows += [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
    by_name = {m["name"]: m["id"] for m in json.loads(MAPS.read_text(encoding="utf-8"))["maps"]}
    base = {(r["map"], r["player"], r["seed"]): perf(r) for r in rows if r["deficit"] == "none"}
    cost = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if r["deficit"] == "none":
            continue
        b = base.get((r["map"], r["player"], r["seed"]))
        if b and b > 0:
            cost[r["map"]][r["deficit"]].append((perf(r) / b - 1.0) * 100.0)
    out = {}
    for name, ds in cost.items():
        mid = by_name.get(name)
        if not mid:
            continue
        bases = [v for (m, _, _), v in base.items() if m == name]
        playable = bool(bases) and statistics.median(bases) >= 3.0
        out[mid] = {"costs": {d: round(statistics.median(v), 1) for d, v in ds.items()},
                    "playable": playable, "n": min(len(v) for v in ds.values())}
    unplayable = [m for m, v in out.items() if not v["playable"]]
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(out)} maps profiled ({len(unplayable)} not playable by the simulated player) -> {OUT.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
