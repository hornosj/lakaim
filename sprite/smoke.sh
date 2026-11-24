#!/usr/bin/env bash
# Roda DENTRO do Sprite: manda uma sessão ao serviço e espera a leitura do coach.
#   bash smoke.sh <session.json>
set -euo pipefail
SESSION="${1:?session.json}"
SID=$(curl -fsS -X POST localhost:8080/api/sessions -H 'content-type: application/json' --data-binary "@$SESSION" \
  | python3 -c 'import json,sys; r=json.load(sys.stdin); print(r["session_id"]); print("placar:", r["score"], "coach:", r["coach"], file=sys.stderr)')
echo "sessão $SID"
for i in $(seq 1 90); do
  STATUS=$(curl -fsS "localhost:8080/api/sessions/$SID/coach" | python3 -c 'import json,sys; print(json.load(sys.stdin)["status"])')
  if [ "$STATUS" != "pending" ]; then break; fi
  sleep 2
done
curl -fsS "localhost:8080/api/sessions/$SID/coach" | python3 -c 'import json,sys; c=json.load(sys.stdin); print("status:", c["status"]); print(c.get("text") or c.get("error"))'
echo "--- memória"
curl -fsS localhost:8080/api/memory
echo
