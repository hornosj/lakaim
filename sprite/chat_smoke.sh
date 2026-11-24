#!/usr/bin/env bash
# Roda DENTRO do Sprite: uma pergunta ao chat do coach.
#   bash chat_smoke.sh "<pergunta>"
set -euo pipefail
python3 - "$1" <<'PY'
import json, sys, urllib.request
body = json.dumps({"message": sys.argv[1]}).encode()
req = urllib.request.Request("http://localhost:8080/api/chat", data=body, headers={"content-type": "application/json"})
r = json.load(urllib.request.urlopen(req, timeout=180))
print("ferramentas:", r["tools"])
print(r["reply"])
PY
