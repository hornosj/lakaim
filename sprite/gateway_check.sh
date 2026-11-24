#!/usr/bin/env bash
# Confere, de DENTRO do Sprite, o ambiente e o connector Anthropic.
# Uso: sprite exec -s <sprite> --file sprite/gateway_check.sh:/tmp/gc.sh -- bash /tmp/gc.sh <connection_id>
set -u
CONN="${1:?passe o id do connector}"
echo "--- ambiente"
. /etc/os-release && echo "$PRETTY_NAME"
python3 --version
command -v uv >/dev/null && uv --version || echo "uv: ausente"
echo "--- connectors visíveis"
curl -s https://api.sprites.dev/v1/gateway/list | head -c 600; echo
echo "--- Messages pelo gateway"
curl -s "https://api.sprites.dev/v1/gateway/anthropic/${CONN}/v1/messages" \
  -H "content-type: application/json" \
  -H "anthropic-version: 2023-06-01" \
  -d '{"model":"claude-haiku-5-5","max_tokens":20,"messages":[{"role":"user","content":"Responda só: ok"}]}' | head -c 600; echo
