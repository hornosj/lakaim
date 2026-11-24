"""Refaz os duelos das gravações guardadas com a extração atual (depois de
corrigir uma medida, os cenários gerados têm de partir dos números certos).

    python -m lakaim.reprocess [pasta-de-dados]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from . import recording
from .coach.store import Store
from .server import DATA


def main(data: Path) -> None:
    store = Store(data)
    for rid in store.recording_ids():
        d = store.recording_dir(rid)
        if not (d / "mouse.parquet").exists():
            continue
        rep = recording.extract(recording.load(d)).to_dict()
        (d / "duels.json").write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
        s = rep["summary"]
        print(rid, s.get("duels"), "duelos · overshoot", s.get("overshoot_deg"))


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DATA)
