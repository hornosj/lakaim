"""Finds the duels of one recording in a process of its own (server._run_process).

The server used to run recording.extract in a thread of its long-lived process. On
2026-11-30 one such thread hung for good in production (31 threads waiting on locks,
no CPU), while the same recording took 2.7 s in a fresh process on the same Sprite.
A child process per recording isolates whatever state the server accumulated, and
the parent can kill it after a time limit and report an error instead of polling
forever.

    python -m lakaim.process_job <recording folder>

Prints one JSON line per progress step ({"stage", "frac"}) and writes duels.json;
exits 1 with {"error": ...} on stdout if the recording cannot be read.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    from . import recording

    d = Path(argv[0])

    def say(stage: str, frac: float) -> None:
        print(json.dumps({"stage": stage, "frac": frac}), flush=True)

    try:
        rep = recording.extract(recording.load(d), say).to_dict()
        (d / "duels.json").write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
    except Exception as e:  # noqa: BLE001 — corrupt parquet, malformed manifest: reported to the player
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}), flush=True)
        return 1
    print(json.dumps({"done": True}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
