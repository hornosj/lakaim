"""Shared loading for the human-motor-model experiments (web/scripts/humanbot)."""
from __future__ import annotations

import gzip
import json
from pathlib import Path

import numpy as np


def results(folder: str | Path) -> list[dict]:
    return [json.loads(l) for l in open(Path(folder) / "results.jsonl", encoding="utf-8")]


def sessions(folder: str | Path):
    for f in sorted((Path(folder) / "sessions").glob("*.json.gz")):
        yield f.name, json.loads(gzip.open(f).read())


def perf(r: dict) -> float:
    """Task performance independent of the map's score rules: kills per minute × √accuracy
    when the map kills (Voltaic S5 clicking), else the fraction of visible time on target."""
    if r["kills"] >= 3:
        acc = r.get("accuracy")
        # Voltaic S5 scores clicking as kills × √accuracy: misses must cost
        return r["killsPerMin"] * (np.sqrt(acc) if acc is not None else 1.0)
    return 100.0 * r["onTargetFrac"]


def med(x):
    x = [v for v in x if v is not None and not (isinstance(v, float) and np.isnan(v))]
    return float(np.median(x)) if x else float("nan")
