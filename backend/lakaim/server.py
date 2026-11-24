"""O backend web do Lakaim. Roda em dois modos:

- motor (padrão): analisa a sessão, guarda no disco e o coach escreve a leitura
  em segundo plano. É o modo do SPRITE (e do desenvolvimento local): o disco do
  Sprite é a memória do jogador e o Claude chega pelo connector do gateway.
- repasse (LAKAIM_UPSTREAM definido): o processo só serve o site e encaminha
  /api/* para o Sprite do jogador, com o token em LAKAIM_UPSTREAM_TOKEN. É o
  modo da Fly Machine pública.
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .analyze import InvalidSession, analyze
from .coach import agent, llm
from .coach.store import Store

logging.basicConfig(level=logging.INFO)

MAX_BODY = 8 * 1024 * 1024
MAX_CHAT = 2000
ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("LAKAIM_DATA", ROOT / "backend" / "data"))
WEB = Path(os.environ.get("LAKAIM_WEB", ROOT / "web" / "dist"))
UPSTREAM = os.environ.get("LAKAIM_UPSTREAM", "").rstrip("/")
UPSTREAM_TOKEN = os.environ.get("LAKAIM_UPSTREAM_TOKEN", "")
# Código de acesso do site público. Sem contas, todo visitante cai no MESMO
# Sprite: sem o código, qualquer um gastaria os créditos do Claude e escreveria
# na memória do coach.
ACCESS_CODE = os.environ.get("LAKAIM_ACCESS_CODE", "")

# nos testes o coach roda na mesma thread, para o resultado ser determinístico
RUN_COACH_INLINE = False

app = FastAPI(title="Lakaim")


def store() -> Store:
    return Store(DATA)


def start_coach(sid: str) -> str:
    if llm.mode() == "off":
        return "off"
    if RUN_COACH_INLINE:
        agent.safe_coach_session(store(), sid)
    else:
        store().set_coach(sid, "pending")
        threading.Thread(target=agent.safe_coach_session, args=(store(), sid), daemon=True).start()
    return "pending"


async def _json_body(request: Request, limit: int) -> object:
    if int(request.headers.get("content-length") or 0) > limit:
        raise HTTPException(413, "corpo grande demais")
    body = await request.body()
    if len(body) > limit:
        raise HTTPException(413, "corpo grande demais")
    try:
        return json.loads(body)
    except json.JSONDecodeError as e:
        raise HTTPException(400, f"JSON inválido: {e}") from e


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "mode": "repasse" if UPSTREAM else "motor", "coach": None if UPSTREAM else llm.mode()}


def _code_ok(request: Request) -> bool:
    if not ACCESS_CODE:
        return True
    return secrets.compare_digest(request.headers.get("x-lakaim-code", ""), ACCESS_CODE)


@app.get("/api/access")
def access(request: Request) -> dict:
    return {"required": bool(ACCESS_CODE), "ok": _code_ok(request)}


@app.middleware("http")
async def require_code(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/") and path not in ("/api/health", "/api/access") and not _code_ok(request):
        return JSONResponse({"detail": "código de acesso"}, status_code=401)
    return await call_next(request)


if UPSTREAM:
    import httpx

    _client = httpx.Client(
        base_url=UPSTREAM,
        headers={"authorization": f"Bearer {UPSTREAM_TOKEN}"} if UPSTREAM_TOKEN else {},
        timeout=httpx.Timeout(180.0, connect=15.0),
    )

    @app.api_route("/api/{path:path}", methods=["GET", "POST"])
    async def proxy(path: str, request: Request) -> Response:
        if path == "health":
            return JSONResponse(health())
        if path == "access":
            return JSONResponse(access(request))
        body = await request.body()
        if len(body) > MAX_BODY:
            raise HTTPException(413, "corpo grande demais")
        try:
            r = _client.request(
                request.method,
                f"/api/{path}",
                params=dict(request.query_params),
                content=body or None,
                headers={"content-type": request.headers.get("content-type", "application/json")},
            )
        except httpx.HTTPError as e:
            raise HTTPException(502, f"o coach não respondeu: {type(e).__name__}") from e
        return Response(r.content, status_code=r.status_code, media_type=r.headers.get("content-type"))

else:

    @app.post("/api/sessions")
    async def create_session(request: Request) -> JSONResponse:
        session = await _json_body(request, MAX_BODY)
        if not isinstance(session, dict):
            raise HTTPException(400, "a sessão precisa ser um objeto")
        try:
            result = analyze(session)
        except (InvalidSession, KeyError, TypeError, ValueError) as e:
            raise HTTPException(422, f"sessão inválida: {e}") from e
        sid = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)
        result["session_id"] = sid
        store().save_session(sid, session, result)
        result["coach"] = {"status": start_coach(sid)}
        return JSONResponse(result)

    @app.get("/api/sessions")
    def list_sessions() -> list[dict]:
        s = store()
        out = []
        for sid in s.session_ids():
            a = s.analysis(sid)
            if a:
                out.append({"session_id": sid, "scenario": a["scenario"], "score": a["score"]})
        return out

    @app.get("/api/sessions/{sid}")
    def get_session(sid: str) -> JSONResponse:
        a = store().analysis(sid)
        if a is None:
            raise HTTPException(404)
        a["coach"] = store().coach(sid) or {"status": "none"}
        return JSONResponse(a)

    @app.get("/api/sessions/{sid}/coach")
    def get_coach(sid: str) -> JSONResponse:
        s = store()
        if s.session_dir(sid) is None:
            raise HTTPException(404)
        return JSONResponse(s.coach(sid) or {"status": "none"})

    @app.post("/api/sessions/{sid}/coach")
    def retry_coach(sid: str) -> JSONResponse:
        if store().session_dir(sid) is None:
            raise HTTPException(404)
        return JSONResponse({"status": start_coach(sid)})

    @app.post("/api/chat")
    async def chat(request: Request) -> JSONResponse:
        body = await _json_body(request, 16 * 1024)
        if not isinstance(body, dict) or not isinstance(body.get("message"), str):
            raise HTTPException(400, "mande {message}")
        text = body["message"].strip()
        if not text or len(text) > MAX_CHAT:
            raise HTTPException(400, f"mensagem vazia ou maior que {MAX_CHAT} caracteres")
        sid = body.get("session_id") if isinstance(body.get("session_id"), str) else None
        try:
            res = agent.chat(store(), text, session_id=sid)
        except agent.CoachUnavailable as e:
            raise HTTPException(503, str(e)) from e
        return JSONResponse({"reply": res.text, "tools": res.tool_calls})

    @app.get("/api/chat")
    def chat_history() -> list[dict]:
        return store().chat_history()[-50:]

    @app.get("/api/memory")
    def memory() -> list[dict]:
        return store().notes()


if WEB.exists():
    app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str) -> FileResponse:
        return FileResponse(WEB / "index.html")
