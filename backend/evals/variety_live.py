"""Live check of the generator's VARIETY: the agent composes a drill for each real match,
one after the other, for the same player (so recent_drills and the rotation rule act),
and the script prints what came out: blocks or scenes, techniques, the bottleneck and
the cost. It runs on a COPY of the data folder (nothing is saved to the player's data).

    cd backend
    .venv/Scripts/python -m evals.variety_live [data folder] [--rounds 1]
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path

from lakaim.coach import agent, tools
from lakaim.coach.store import Store


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("data", nargs="?", default="data")
    ap.add_argument("--rounds", type=int, default=1)
    ap.add_argument("--only", default="", help="substring of the recording ids to use")
    args = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="lakaim-variety-"))
    shutil.copytree(args.data, tmp / "player")
    store = Store(tmp / "player")
    recs = [r["recording_id"] for r in tools.list_recordings(store, limit=20)["recordings"] if r["processed"] and args.only in r["recording_id"]]
    total = 0.0
    for rnd in range(args.rounds):
        for rid in recs:
            gaps = tools.get_technique_gaps(store, rid)
            if "error" in gaps:
                continue
            print(f"\n=== {rid} (round {rnd + 1})  bottleneck={gaps['skill']['bottleneck']} level={gaps['skill']['level']} "
                  f"targets={gaps['drill_targets']}")
            res = agent.generate_map(store, rid)
            total += res.usd
            spec = next((s for s in reversed(store.generated()) if s.get("id") == (res.spec or {}).get("id")), None)
            if spec:
                for p in spec.get("phases") or []:
                    sc = p.get("scene")
                    extra = (f"bots={p['targets']} r={p['radiusDeg']}°" if sc else f"r={p['radiusDeg']}°")
                    print(f"  - {p['block']:<36} {p['technique']:<15} {p['durationMs'] // 1000:>2}s {extra}  | {p['why'][:90]}")
            print(f"  tools: {' > '.join(res.tool_calls)}  ${res.usd:.3f}")
            print("  " + res.text.replace("\n", "\n  ")[:900])
    print(f"\ntotal ${total:.3f}")
    print(json.dumps([s.get("source", {}).get("focus") for s in store.generated()], ensure_ascii=False))


if __name__ == "__main__":
    main()
