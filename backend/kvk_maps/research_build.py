"""Compacts Workshop .sce files that are NOT in the playlist catalog into a
research set the human motor model (web/scripts/humanbot) can play.

    python -I kvk_maps/research_build.py "<Steam>/steamapps/workshop/content/824270" <workshop id> ...

Writes backend/kvk_maps/research/<id>.json.gz and research/index.json
({workshop id: {"name", "summary"}}). The production catalog
(lakaim/coach/kovaaks_sce) is left alone: these maps have no classification.
"""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from kvk_maps.sce import compact, parse, read_sce, summary  # noqa: E402

OUT = Path(__file__).resolve().parent / "research"


def main(argv: list[str]) -> int:
    root = Path(argv[0])
    OUT.mkdir(exist_ok=True)
    idx_path = OUT / "index.json"
    index = json.loads(idx_path.read_text(encoding="utf-8")) if idx_path.exists() else {}
    for wid in argv[1:]:
        files = list((root / wid).glob("*.sce"))
        if not files:
            print("  not downloaded:", wid)
            continue
        c = compact(parse(read_sce(files[0])), wid)
        (OUT / f"{wid}.json.gz").write_bytes(gzip.compress(json.dumps(c, separators=(",", ":")).encode("utf-8"), 9, mtime=0))
        index[wid] = {"name": files[0].stem, "summary": summary(c)}
        print(f"  {wid} {files[0].stem}")
    idx_path.write_text(json.dumps(index, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{len(index)} research maps")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
