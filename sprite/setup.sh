#!/usr/bin/env bash
# Roda DENTRO do Sprite: troca o código, instala as dependências e (re)cria o
# serviço do Lakaim na porta 8080. Os dados do jogador (LAKAIM_DATA) ficam.
#   bash setup.sh <tarball> <id do connector anthropic> [sha256 do código do dono] [nome do dono] [demo 1|0]
# O dono é quem gerencia os códigos dos jogadores; o Sprite recebe só o HASH do código dele.
set -euo pipefail
TARBALL="${1:?tarball}"
CONN="${2:?id do connector}"
OWNER_SHA="${3:-}"
OWNER_NAME="${4:-Dono}"
DEMO="${5:-1}"  # 1 = visitors without a code enter the shared demo account
APP=/home/sprite/lakaim
DATA=/home/sprite/lakaim-data

rm -rf "$APP.new" && mkdir -p "$APP.new" "$DATA"
tar -xzf "$TARBALL" -C "$APP.new"
# o venv sobrevive à troca de código: só o pacote é reinstalado
if [ -d "$APP/backend/.venv" ]; then mv "$APP/backend/.venv" "$APP.new/backend/.venv"; fi
rm -rf "$APP" && mv "$APP.new" "$APP"

cd "$APP/backend"
[ -d .venv ] || uv venv -q .venv
uv pip install -q --python .venv/bin/python -e .
.venv/bin/python -c "import lakaim.server" # falha cedo se faltar algo

sprite-env services delete lakaim >/dev/null 2>&1 || true
sprite-env services create lakaim \
  --cmd "$APP/backend/.venv/bin/python" \
  --args "-m,uvicorn,lakaim.server:app,--host,0.0.0.0,--port,8080" \
  --dir "$APP/backend" \
  --env "LAKAIM_ANTHROPIC_CONNECTION=$CONN,LAKAIM_DATA=$DATA,LAKAIM_WEB=$APP/web/dist,LAKAIM_OWNER_CODE_SHA256=$OWNER_SHA,LAKAIM_OWNER_NAME=$OWNER_NAME,LAKAIM_DEMO=$DEMO" \
  --http-port 8080 \
  --no-stream

for i in $(seq 1 30); do
  if curl -fsS localhost:8080/api/health; then echo; exit 0; fi
  sleep 1
done
echo "o serviço não respondeu; log:" >&2
tail -n 40 /.sprite/logs/services/lakaim.log >&2 || true
exit 1
