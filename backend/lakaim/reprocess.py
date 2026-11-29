"""Redoes the duels of the stored recordings with the current extraction (after
fixing a measure, the generated scenarios have to start from the right numbers).

    python -m lakaim.reprocess [data-folder]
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
        print(rid, s.get("duels"), "duels · overshoot", s.get("overshoot_deg"))


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DATA)
