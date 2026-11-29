#!/usr/bin/env bash
# Runs INSIDE the Sprite: sends a session to the service and waits for the coach's read.
#   bash smoke.sh <session.json>
set -euo pipefail
SESSION="${1:?session.json}"
SID=$(curl -fsS -X POST localhost:8080/api/sessions -H 'content-type: application/json' --data-binary "@$SESSION" \
  | python3 -c 'import json,sys; r=json.load(sys.stdin); print(r["session_id"]); print("score:", r["score"], "coach:", r["coach"], file=sys.stderr)')
echo "session $SID"
for i in $(seq 1 90); do
  STATUS=$(curl -fsS "localhost:8080/api/sessions/$SID/coach" | python3 -c 'import json,sys; print(json.load(sys.stdin)["status"])')
  if [ "$STATUS" != "pending" ]; then break; fi
  sleep 2
done
curl -fsS "localhost:8080/api/sessions/$SID/coach" | python3 -c 'import json,sys; c=json.load(sys.stdin); print("status:", c["status"]); print(c.get("text") or c.get("error"))'
echo "--- memory"
curl -fsS localhost:8080/api/memory
echo
