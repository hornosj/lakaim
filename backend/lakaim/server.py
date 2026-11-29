"""O backend web do Lakaim. Roda em dois modos:

- motor (padrão): analisa a sessão, guarda no disco e o coach escreve a leitura
  em segundo plano. É o modo do SPRITE (e do desenvolvimento local): o disco do
  Sprite é a memória do jogador e o Claude chega pelo connector do gateway.
- repasse (LAKAIM_UPSTREAM definido): o processo só serve o site e encaminha
  /api/* para o Sprite do jogador, com o token em LAKAIM_UPSTREAM_TOKEN. É o
  modo da Fly Machine pública.
"""

from __future__ import annotations

import contextvars
import json
import logging
import os
import re
import secrets
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import bench, game, generator, players, recording
from .analyze import InvalidSession, analyze
from .coach import agent, knowledge, llm
from .coach.store import Store

logging.basicConfig(level=logging.INFO)

MAX_BODY = 8 * 1024 * 1024
MAX_FILE = 96 * 1024 * 1024  # um parquet de gravação (mouse a 1 kHz numa partida inteira)
MAX_CHAT = 2000
ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("LAKAIM_DATA", ROOT / "backend" / "data"))
WEB = Path(os.environ.get("LAKAIM_WEB", ROOT / "web" / "dist"))
UPSTREAM = os.environ.get("LAKAIM_UPSTREAM", "").rstrip("/")
UPSTREAM_TOKEN = os.environ.get("LAKAIM_UPSTREAM_TOKEN", "")
# Jogadores (players.py): cada um entra com um código PESSOAL e tem a própria
# pasta. O dono nasce do sha256 do código dele; sem dono configurado (o
# desenvolvimento local), o site fica aberto e tudo vai para a raiz de DATA.
OWNER_CODE_SHA256 = os.environ.get("LAKAIM_OWNER_CODE_SHA256", "")
OWNER_NAME = os.environ.get("LAKAIM_OWNER_NAME", "Dono")
# Demo account (players.ensure_demo): a request WITHOUT a code enters a shared,
# initially empty guest account, so a judge can try the site with no credentials.
# A wrong code still gets 401. Off with LAKAIM_DEMO=0.
DEMO = os.environ.get("LAKAIM_DEMO", "1") not in ("", "0", "false", "no")
DEMO_NAME = os.environ.get("LAKAIM_DEMO_NAME", "Demo")
# convidados gastam os créditos do Claude do dono: teto de idas ao coach por dia
GUEST_LLM_PER_DAY = int(os.environ.get("LAKAIM_GUEST_LLM_PER_DAY", "30"))

# nos testes o coach roda na mesma thread, para o resultado ser determinístico
RUN_COACH_INLINE = False

app = FastAPI(title="Lakaim")
# a biblioteca de mapas do KovaaK's tem ~500 KB de JSON; comprimida, ~60 KB
app.add_middleware(GZipMiddleware, minimum_size=4096)

# o jogador deste pedido (o middleware define; store() e o teto leem)
_player: contextvars.ContextVar[players.Player | None] = contextvars.ContextVar("player", default=None)


def auth_on() -> bool:
    return bool(OWNER_CODE_SHA256)


def registry() -> players.Registry:
    return players.Registry(DATA)


def store() -> Store:
    p = _player.get()
    return Store(registry().folder(p.id)) if p else Store(DATA)


def llm_budget_ok() -> bool:
    """Convidado: conta uma ida ao coach e diz se ainda cabe no teto do dia."""
    p = _player.get()
    if p is None or p.owner:
        return True
    f = registry().folder(p.id) / "usage" / f"llm-{time.strftime('%Y-%m-%d')}.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    n = json.loads(f.read_text())["n"] if f.exists() else 0
    if n >= GUEST_LLM_PER_DAY:
        return False
    f.write_text(json.dumps({"n": n + 1}))
    return True


def start_coach(sid: str) -> str:
    if llm.mode() == "off":
        return "off"
    if not llm_budget_ok():
        store().set_coach(sid, "limit", error="o coach atingiu o limite de leituras de hoje para convidados")
        return "limit"
    if RUN_COACH_INLINE:
        agent.safe_coach_session(store(), sid)
    else:
        store().set_coach(sid, "pending")
        threading.Thread(target=agent.safe_coach_session, args=(store(), sid), daemon=True).start()
    return "pending"


def _recordings_for_game(s: Store) -> list[dict]:
    out = []
    for rid in s.recording_ids():
        duels = s.duels(rid)
        m = re.match(r"rec-(\d{8})-(\d{6})-", rid)
        at = time.mktime(time.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")) if m else 0.0
        out.append({"id": rid, "at": at, "summary": duels["summary"] if duels else None})
    return sorted(out, key=lambda r: r["at"])


def _progress(s: Store) -> dict:
    return game.progress(game.records_from_store(s), game.load_profile(s.root), generated=s.generated(),
                         recordings=_recordings_for_game(s))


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


def _resolve(request: Request) -> players.Player | None:
    reg = registry()
    reg.ensure_owner(OWNER_CODE_SHA256, OWNER_NAME)  # idempotente; na 1ª vez herda os dados soltos
    code = (request.headers.get("x-lakaim-code") or "").strip()
    if not code and DEMO:
        return reg.ensure_demo(DEMO_NAME)
    return reg.resolve(code)


@app.middleware("http")
async def who_is_playing(request: Request, call_next):
    path = request.url.path
    # na Machine (repasse) quem decide é o Sprite: o código só é encaminhado
    if UPSTREAM or not path.startswith("/api/") or path == "/api/health" or not auth_on():
        return await call_next(request)
    player = _resolve(request)
    if path == "/api/access":
        return JSONResponse({
            "required": True,
            "ok": player is not None,
            "player": {"id": player.id, "name": player.name, "owner": player.owner, "demo": player.demo}
            if player else None,
        })
    if player is None:
        return JSONResponse({"detail": "código de acesso"}, status_code=401)
    if path.startswith("/api/admin/") and not player.owner:
        return JSONResponse({"detail": "só o dono gerencia os jogadores"}, status_code=403)
    token = _player.set(player)
    try:
        return await call_next(request)
    finally:
        _player.reset(token)


# Só no motor (o Sprite): na Machine, /api/access e /api/admin/* são REPASSADOS,
# porque o registro de jogadores mora no Sprite (test_proxy_mode.py).
if not UPSTREAM:

    @app.get("/api/access")
    def access(request: Request) -> dict:
        # sem dono configurado (desenvolvimento local): aberto
        return {"required": False, "ok": True, "player": None}

    @app.get("/api/admin/players")
    def admin_players() -> list[dict]:
        return registry().list()

    @app.post("/api/admin/players")
    async def admin_new_player(request: Request) -> JSONResponse:
        body = await _json_body(request, 4 * 1024)
        name = body.get("name") if isinstance(body, dict) and isinstance(body.get("name"), str) else ""
        player, code = registry().create(name)
        # o código em claro sai UMA vez, aqui; o registro guarda só o hash
        return JSONResponse({"id": player.id, "name": player.name, "code": code})

    @app.post("/api/admin/players/{pid}/revoke")
    def admin_revoke(pid: str) -> JSONResponse:
        try:
            ok = registry().revoke(pid)
        except ValueError:
            ok = False
        if not ok:
            raise HTTPException(404, "jogador não existe (ou é o dono)")
        return JSONResponse({"ok": True})


if UPSTREAM:
    import httpx

    _client = httpx.Client(
        base_url=UPSTREAM,
        headers={"authorization": f"Bearer {UPSTREAM_TOKEN}"} if UPSTREAM_TOKEN else {},
        timeout=httpx.Timeout(180.0, connect=15.0),
    )

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT"])
    async def proxy(path: str, request: Request) -> Response:
        if path == "health":
            return JSONResponse(health())
        body = await request.body()
        limit = MAX_FILE if request.method == "PUT" else MAX_BODY
        if len(body) > limit:
            raise HTTPException(413, "corpo grande demais")
        try:
            r = _client.request(
                request.method,
                f"/api/{path}",
                params=dict(request.query_params),
                content=body or None,
                headers={
                    "content-type": request.headers.get("content-type", "application/json"),
                    # o código PESSOAL vai junto: é o Sprite que sabe de quem ele é
                    "x-lakaim-code": request.headers.get("x-lakaim-code", ""),
                },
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
        result["played_at"] = time.time()
        ctx = session.get("context") if isinstance(session.get("context"), dict) else {}
        result["context"] = {"kind": ctx.get("kind") if ctx.get("kind") in game.KINDS else "livre"}
        s = store()
        before = _progress(s)
        s.save_session(sid, session, result)
        result["rewards"] = game.rewards(before, _progress(s), sid)
        # guarda junto, para a tela de resultado reaberta (?s=) mostrar o mesmo
        (s.session_dir(sid) / "analysis.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                                          encoding="utf-8")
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
        done = store().coach(sid)
        if done and done.get("status") == "done":
            return JSONResponse(done)  # a leitura já está gravada: não paga o modelo de novo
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
        if llm.mode() != "off" and not llm_budget_ok():
            raise HTTPException(429, "o coach atingiu o limite de conversas de hoje para convidados; volte amanhã")
        try:
            res = agent.chat(store(), text, session_id=sid)
        except agent.CoachUnavailable as e:
            raise HTTPException(503, str(e)) from e
        return JSONResponse({"reply": res.text, "tools": res.tool_calls})

    @app.get("/api/chat")
    def chat_history() -> list[dict]:
        return store().chat_history()[-50:]

    # ---------------------------------------- gravações de partida (gravador Rust)

    @app.post("/api/recordings")
    async def create_recording(request: Request) -> JSONResponse:
        body = await _json_body(request, 16 * 1024)
        meta = body if isinstance(body, dict) else {}
        meta = {k: meta.get(k) for k in ("name", "game", "local_session") if isinstance(meta.get(k), (str, type(None)))}
        return JSONResponse({"id": store().new_recording(meta)})

    @app.put("/api/recordings/{rid}/files/{name}")
    async def put_recording_file(rid: str, name: str, request: Request) -> JSONResponse:
        s = store()
        d = s.recording_dir(rid)
        if d is None or name not in s.REC_FILES:
            raise HTTPException(404)
        if int(request.headers.get("content-length") or 0) > MAX_FILE:
            raise HTTPException(413, "arquivo grande demais")
        data = await request.body()
        if len(data) > MAX_FILE:
            raise HTTPException(413, "arquivo grande demais")
        (d / name).write_bytes(data)
        return JSONResponse({"ok": True, "bytes": len(data)})

    @app.post("/api/recordings/{rid}/process")
    def process_recording(rid: str) -> JSONResponse:
        s = store()
        d = s.recording_dir(rid)
        if d is None:
            raise HTTPException(404)
        missing = [f for f in ("manifest.json", "mouse.parquet") if not (d / f).exists()]
        if missing:
            raise HTTPException(422, f"faltam arquivos: {', '.join(missing)}")
        try:
            rep = recording.extract(recording.load(d)).to_dict()
        except Exception as e:  # noqa: BLE001 — parquet corrompido, manifest torto: vira 422
            raise HTTPException(422, f"gravação ilegível: {type(e).__name__}: {e}") from e
        (d / "duels.json").write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
        return JSONResponse({"id": rid, "summary": rep["summary"], "dropped_hud": rep["dropped_hud"],
                             "dropped_short": rep["dropped_short"], "candidates": rep["candidates"],
                             "boxes": rep["boxes"], "dropped_shape": rep["dropped_shape"],
                             "quality": rep["quality"], "problems": rep["problems"]})

    @app.get("/api/recordings")
    def list_recordings() -> list[dict]:
        s = store()
        out = []
        for rid in s.recording_ids():
            d = s.recording_dir(rid)
            meta = json.loads((d / "meta.json").read_text(encoding="utf-8")) if (d / "meta.json").exists() else {}
            duels = s.duels(rid)
            out.append({"id": rid, **meta, "summary": duels["summary"] if duels else None})
        return out

    @app.post("/api/recordings/{rid}/generate")
    async def generate_from_recording(rid: str, request: Request) -> JSONResponse:
        body = await _json_body(request, 4 * 1024)
        body = body if isinstance(body, dict) else {}
        s = store()
        duels = s.duels(rid)
        if duels is None:
            raise HTTPException(404, "processe a gravação antes")
        try:
            spec = generator.generate(
                duels["duels"],
                focus=str(body.get("focus") or "todos"),
                scores={
                    "faisca_equilibrium": s.faisca_equilibrium(),
                    "first_shot_on_body_rate": duels["summary"].get("first_shot_on_body_rate"),
                },
                name=body.get("name") if isinstance(body.get("name"), str) else None,
                recording_ids=[rid],
            )
        except generator.NotEnoughDuels as e:
            # a causa ("a tela parou aos 5 s", "nenhum contorno amarelo visto") vale mais que a contagem
            why = [p["message"] for p in duels.get("problems") or [] if p.get("code") != "few_duels"]
            raise HTTPException(422, " ".join([str(e) + "."] + why)) from e
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        problems = generator.validate(spec)
        if problems:
            raise HTTPException(422, "cenário reprovado na validação: " + "; ".join(problems))
        s.save_generated(spec)
        return JSONResponse(spec)

    @app.get("/api/scenarios/generated")
    def generated_scenarios() -> list[dict]:
        return store().generated()

    @app.get("/api/kovaaks/maps")
    def kovaaks_maps() -> dict:
        """Os mapas das playlists do dono, classificados (a aba Mapas os roda no motor)."""
        return knowledge.maps_payload()

    @app.get("/api/kovaaks/variants")
    def kovaaks_variants() -> list[dict]:
        """As variações de mapas que o coach criou para este jogador."""
        return store().variants()

    @app.get("/api/memory")
    def memory() -> list[dict]:
        return store().notes()

    # ---------------------------------------------------------- progresso (game.py)

    @app.get("/api/progress")
    def get_progress() -> dict:
        return _progress(store())

    @app.get("/api/trail")
    def get_trail() -> dict:
        s = store()
        recs = game.records_from_store(s)
        return game.trail(recs, game.energies(recs, game.load_profile(s.root)))

    @app.post("/api/progress/goal")
    async def set_goal(request: Request) -> dict:
        body = await _json_body(request, 1024)
        minutes = body.get("minutes") if isinstance(body, dict) else None
        if minutes not in game.GOALS:
            raise HTTPException(400, f"meta diária: {list(game.GOALS)} minutos")
        s = store()
        prof = game.load_profile(s.root)
        prof["daily_goal_min"] = minutes
        game.save_profile(s.root, prof)
        return {"daily_goal_min": minutes}

    @app.post("/api/bench")
    async def link_bench(request: Request) -> JSONResponse:
        """Liga a conta da Steam: a energia dos benches da Voltaic vira a âncora."""
        body = await _json_body(request, 1024)
        account = body.get("account") if isinstance(body, dict) else None
        if not isinstance(account, str) or not account.strip():
            raise HTTPException(400, "mande o link do perfil da Steam, o SteamID64 ou o nome personalizado")
        sid64 = bench.resolve_steam_id(account)
        if not sid64:
            raise HTTPException(404, "não achei essa conta da Steam")
        got = bench.fetch_bench(sid64)
        if not got["benches"]:
            raise HTTPException(502, "o KovaaK's não respondeu; tente de novo daqui a pouco")
        if got["played"] == 0:
            raise HTTPException(404, "essa conta ainda não tem pontuação nos benchmarks da Voltaic S5")
        s = store()
        prof = game.load_profile(s.root)
        prof["bench"] = {"steam_id": sid64, "energies": got["energies"], "played": got["played"],
                         "linked_at": time.time()}
        game.save_profile(s.root, prof)
        return JSONResponse({"bench": prof["bench"], "detail": got["benches"]})

    @app.post("/api/bench/unlink")
    def unlink_bench() -> dict:
        s = store()
        prof = game.load_profile(s.root)
        prof["bench"] = None
        game.save_profile(s.root, prof)
        return {"ok": True}

    @app.get("/api/league")
    def get_league(request: Request) -> dict:
        """Liga dos amigos: todos os jogadores ativos deste Sprite, pela evolução
        da semana. Só nome, %, Score e XP da semana saem daqui."""
        me = _player.get()
        reg = registry()
        rows = []
        if me is None:
            s = store()
            rows.append(("voce", "Você", game.records_from_store(s), game.load_profile(s.root)))
        else:
            for p in reg.list():
                if p["revoked"]:
                    continue
                s = Store(reg.folder(p["id"]))
                rows.append((p["id"], p["name"], game.records_from_store(s), game.load_profile(s.root)))
        return game.league(rows, me.id if me else "voce")


# O gravador (lakaim-recorder.exe) para baixar na aba Gravador. Na Machine, o
# Dockerfile compila o .exe a partir do código (estágio `recorder`) e o põe em
# LAKAIM_DOWNLOADS; em dev, vale o recorder/target-win desta máquina. Fora de /api,
# então não pede código de acesso e não é repassado ao Sprite.
DOWNLOADS = Path(os.environ.get("LAKAIM_DOWNLOADS", ROOT / "recorder" / "target-win"))
RECORDER_EXE = "lakaim-recorder.exe"


@app.get(f"/download/{RECORDER_EXE}")
def download_recorder() -> FileResponse:
    f = DOWNLOADS / RECORDER_EXE
    if not f.is_file():
        raise HTTPException(404, "o gravador não está disponível neste servidor")
    return FileResponse(f, media_type="application/vnd.microsoft.portable-executable", filename=RECORDER_EXE)


if WEB.exists():
    app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")
    if (WEB / "kvk").exists():  # o pacote do KovaaK's (temas, miras e sons), de web/public/kvk
        app.mount("/kvk", StaticFiles(directory=WEB / "kvk"), name="kvk")

    @app.get("/{path:path}")
    def spa(path: str) -> FileResponse:
        return FileResponse(WEB / "index.html")
