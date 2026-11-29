#!/usr/bin/env bash
# Checks, from INSIDE the Sprite, the environment and the Anthropic connector.
# Usage: sprite exec -s <sprite> --file sprite/gateway_check.sh:/tmp/gc.sh -- bash /tmp/gc.sh <connection_id>
set -u
CONN="${1:?pass the connector id}"
echo "--- environment"
. /etc/os-release && echo "$PRETTY_NAME"
python3 --version
command -v uv >/dev/null && uv --version || echo "uv: missing"
echo "--- visible connectors"
curl -s https://api.sprites.dev/v1/gateway/list | head -c 600; echo
echo "--- Messages via the gateway"
curl -s "https://api.sprites.dev/v1/gateway/anthropic/${CONN}/v1/messages" \
  -H "content-type: application/json" \
  -H "anthropic-version: 2023-06-01" \
  -d '{"model":"claude-haiku-5-5","max_tokens":20,"messages":[{"role":"user","content":"Reply only: ok"}]}' | head -c 600; echo
