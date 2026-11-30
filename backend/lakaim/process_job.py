"""Finds the duels of one recording in a process of its own (server._run_process).

History (2026-11-30): the analysis ran in a background thread of the server and, in
production, looked hung (threads waiting, no CPU) or took minutes, while the same
recording took 3.5 s from a shell on the same Sprite. The cause: a Sprite freezes its
processes when no request is active, so background work only moved during the page's
progress polls. The analysis now runs inside the request that asks for it, here in a
child process (isolated from the long-lived server), with no time limit.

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
