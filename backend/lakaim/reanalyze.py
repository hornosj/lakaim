"""Reanalisa as sessões guardadas com a análise atual (depois de corrigir uma
medida, o histórico tem de contar a mesma história).

    python -m lakaim.reanalyze [pasta-de-dados]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .analyze import analyze
from .server import DATA


def main(data: Path) -> None:
    for d in sorted((data / "sessions").iterdir()):
        src = d / "session.json"
        if not src.exists():
            continue
        result = analyze(json.loads(src.read_text(encoding="utf-8")))
        result["session_id"] = d.name
        (d / "analysis.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        print(d.name, result["scenario"], result["score"])


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DATA)
