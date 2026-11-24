"""O backend web: recebe a sessão do trainer, analisa e guarda.

Por enquanto a análise roda aqui mesmo. Na arquitetura da Hacksgiving, este
processo vive numa Fly Machine e a sessão vai para o Sprite do jogador, onde o
agente analisa, lembra e escreve a leitura do coach.
"""

from __future__ import annotations

import json
import os
import secrets
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .analyze import InvalidSession, analyze

MAX_BODY = 8 * 1024 * 1024
ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("LAKAIM_DATA", ROOT / "backend" / "data"))
WEB = Path(os.environ.get("LAKAIM_WEB", ROOT / "web" / "dist"))

app = FastAPI(title="Lakaim")


def _sessions_dir() -> Path:
    d = DATA / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    return d


@app.get("/api/health")
def health() -> dict:
    return {"ok": True}


@app.post("/api/sessions")
async def create_session(request: Request) -> JSONResponse:
    size = int(request.headers.get("content-length") or 0)
    if size > MAX_BODY:
        raise HTTPException(413, "sessão grande demais")
    body = await request.body()
    if len(body) > MAX_BODY:
        raise HTTPException(413, "sessão grande demais")
    try:
        session = json.loads(body)
    except json.JSONDecodeError as e:
        raise HTTPException(400, f"JSON inválido: {e}") from e
    if not isinstance(session, dict):
        raise HTTPException(400, "a sessão precisa ser um objeto")
    try:
        result = analyze(session)
    except (InvalidSession, KeyError, TypeError, ValueError) as e:
        raise HTTPException(422, f"sessão inválida: {e}") from e

    sid = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)
    result["session_id"] = sid
    d = _sessions_dir() / sid
    d.mkdir()
    (d / "session.json").write_text(json.dumps(session), encoding="utf-8")
    (d / "analysis.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return JSONResponse(result)


@app.get("/api/sessions")
def list_sessions() -> list[dict]:
    out = []
    for d in sorted(_sessions_dir().iterdir(), reverse=True):
        a = d / "analysis.json"
        if a.exists():
            r = json.loads(a.read_text(encoding="utf-8"))
            out.append({"session_id": d.name, "scenario": r["scenario"], "score": r["score"]})
    return out


@app.get("/api/sessions/{sid}")
def get_session(sid: str) -> JSONResponse:
    if not sid.replace("-", "").isalnum():
        raise HTTPException(404)
    a = _sessions_dir() / sid / "analysis.json"
    if not a.exists():
        raise HTTPException(404)
    return JSONResponse(json.loads(a.read_text(encoding="utf-8")))


if WEB.exists():
    app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str) -> FileResponse:
        return FileResponse(WEB / "index.html")
