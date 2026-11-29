#!/usr/bin/env bash
# Runs INSIDE the Sprite: swaps the code, installs the dependencies and (re)creates
# the Lakaim service on port 8080. The player data (LAKAIM_DATA) stays.
#   bash setup.sh <tarball> <anthropic connector id> [owner code sha256] [owner name] [demo 1|0]
# The owner manages the players' codes; the Sprite only receives the HASH of their code.
set -euo pipefail
TARBALL="${1:?tarball}"
CONN="${2:?connector id}"
OWNER_SHA="${3:-}"
OWNER_NAME="${4:-Owner}"
DEMO="${5:-1}"  # 1 = visitors without a code enter the shared demo account
APP=/home/sprite/lakaim
DATA=/home/sprite/lakaim-data

rm -rf "$APP.new" && mkdir -p "$APP.new" "$DATA"
tar -xzf "$TARBALL" -C "$APP.new"
# the venv survives the code swap: only the package is reinstalled
if [ -d "$APP/backend/.venv" ]; then mv "$APP/backend/.venv" "$APP.new/backend/.venv"; fi
rm -rf "$APP" && mv "$APP.new" "$APP"

cd "$APP/backend"
[ -d .venv ] || uv venv -q .venv
uv pip install -q --python .venv/bin/python -e .
.venv/bin/python -c "import lakaim.server" # fail early if something is missing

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
echo "the service did not respond; log:" >&2
tail -n 40 /.sprite/logs/services/lakaim.log >&2 || true
exit 1
