#!/usr/bin/env bash
# Roda DENTRO do Sprite: mostra o que está na pasta de cada jogador (só leitura).
set -euo pipefail
DATA=/home/sprite/lakaim-data
python3 - "$DATA" <<'PY'
import json, sys, os
from pathlib import Path
data = Path(sys.argv[1])
reg = json.loads((data / "players.json").read_text())
for pid, p in reg["players"].items():
    d = data / "players" / pid
    print(f"== {p['name']} ({pid}) dono={p.get('owner')} revogado={p.get('revoked')}")
    for s in sorted((d / "sessions").glob("*")) if (d / "sessions").exists() else []:
        a = json.loads((s / "analysis.json").read_text()) if (s / "analysis.json").exists() else {}
        ua = ""
        if (s / "session.json").exists():
            sess = json.loads((s / "session.json").read_text())
            ua = (sess.get("client") or {}).get("user_agent", "")[:60]
            sens = sess.get("settings", {})
            ua += f" | dpi {sens.get('dpi')} sens {sens.get('sens')}"
        print(f"  sessão {s.name} {a.get('scenario')} {a.get('score')} | {ua}")
    for f in ("memory.jsonl", "chat.jsonl"):
        fp = d / f
        if fp.exists():
            for line in fp.read_text().splitlines():
                j = json.loads(line)
                print(f"  {f}: {j.get('at')} {j.get('role', '')} {j.get('text', '')[:90]!r}")
    for sub in ("recordings", "generated"):
        sp = d / sub
        if sp.exists():
            for x in sorted(sp.iterdir()):
                print(f"  {sub}: {x.name}")
PY
