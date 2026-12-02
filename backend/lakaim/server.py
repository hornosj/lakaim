"""The Lakaim web backend. Runs in two modes:

- engine (default): analyzes the session, stores it on disk and the coach writes
  its read in the background. This is the SPRITE's mode (and local development's):
  the Sprite's disk is the player's memory and Claude arrives via the gateway connector.
- proxy (LAKAIM_UPSTREAM set): the process only serves the site and forwards
  /api/* to the player's Sprite, with the token in LAKAIM_UPSTREAM_TOKEN. This is
  the public Fly Machine's mode.
"""

from __future__ import annotations

import contextvars
import json
import logging
import os
import re
import secrets
import asyncio
import subprocess
import sys
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import bench, game, generator, players, recording
from .analyze import InvalidSession, analyze
from . import i18n
from .coach import agent, knowledge, llm
from .coach.store import Store

logging.basicConfig(level=logging.INFO)

MAX_BODY = 8 * 1024 * 1024
MAX_FILE = 96 * 1024 * 1024  # a recording parquet (1 kHz mouse over a whole match)
MAX_CHAT = 2000
ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("LAKAIM_DATA", ROOT / "backend" / "data"))
WEB = Path(os.environ.get("LAKAIM_WEB", ROOT / "web" / "dist"))
UPSTREAM = os.environ.get("LAKAIM_UPSTREAM", "").rstrip("/")
UPSTREAM_TOKEN = os.environ.get("LAKAIM_UPSTREAM_TOKEN", "")
# Players (players.py): each one signs in with a PERSONAL code and has their own
# folder. The owner is created from the sha256 of their code; with no owner set
# (local development), the site stays open and everything goes to the DATA root.
OWNER_CODE_SHA256 = os.environ.get("LAKAIM_OWNER_CODE_SHA256", "")
OWNER_NAME = os.environ.get("LAKAIM_OWNER_NAME", "Owner")
# Demo account (players.ensure_demo): a request WITHOUT a code enters a shared,
# initially empty guest account, so a judge can try the site with no credentials.
# A wrong code still gets 401. Off with LAKAIM_DEMO=0.
DEMO = os.environ.get("LAKAIM_DEMO", "1") not in ("", "0", "false", "no")
DEMO_NAME = os.environ.get("LAKAIM_DEMO_NAME", "Demo")
# guests spend the owner's Claude credits: cap on coach calls per day
GUEST_LLM_PER_DAY = int(os.environ.get("LAKAIM_GUEST_LLM_PER_DAY", "30"))
# what the focus picked on the Recorder page asks of the generator agent ("todos" = the agent decides)
GEN_REQUEST = {
    "lentos": "Focus on the duels where the crosshair took the longest to reach the head.",
    "primeiro_tiro": "Focus on the first shot: the duels where it landed off the body.",
    "overshoot": "Focus on the duels where the crosshair went past the head.",
}
# Accounts per browser (ADR 0017): a visitor without a code gets an account of its own.
# Guards for the owner's API budget: accounts per IP per hour, coach calls of ALL guests
# per day, and idle guests removed after some days.
GUESTS = os.environ.get("LAKAIM_GUESTS", "1") not in ("", "0", "false", "no")
GUESTS_PER_IP_HOUR = int(os.environ.get("LAKAIM_GUESTS_PER_IP_HOUR", "5"))
GUESTS_LLM_PER_DAY_TOTAL = int(os.environ.get("LAKAIM_GUESTS_LLM_PER_DAY_TOTAL", "300"))
GUEST_IDLE_DAYS = float(os.environ.get("LAKAIM_GUEST_IDLE_DAYS", "14"))
_guest_ips: dict[str, list[float]] = {}
_last_prune = 0.0

# in tests the coach runs on the same thread, so the result is deterministic
RUN_COACH_INLINE = False
# recording processing jobs, per recording folder: {"status", "stage", "progress", "result"|"detail"}
_process_jobs: dict[str, dict] = {}
# in tests, POST .../process answers with the result directly (200), as before
RUN_JOBS_INLINE = False

app = FastAPI(title="Lakaim")
# the KovaaK's map library is ~500 KB of JSON; ~60 KB compressed
app.add_middleware(GZipMiddleware, minimum_size=4096)

# the player of this request (set by the middleware; read by store() and the cap)
_player: contextvars.ContextVar[players.Player | None] = contextvars.ContextVar("player", default=None)


def auth_on() -> bool:
    return bool(OWNER_CODE_SHA256)


def registry() -> players.Registry:
    return players.Registry(DATA)


def store() -> Store:
    p = _player.get()
    return Store(registry().folder(p.id)) if p else Store(DATA)


def llm_budget_ok() -> bool:
    """Guest: counts one coach call and says whether it still fits today's cap."""
    p = _player.get()
    if p is None or p.owner:
        return True
    f = registry().folder(p.id) / "usage" / f"llm-{time.strftime('%Y-%m-%d')}.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    n = json.loads(f.read_text())["n"] if f.exists() else 0
    if n >= GUEST_LLM_PER_DAY:
        return False
    if p.guest:
        # every browser has its own account, so the per-account cap alone has no ceiling
        tot = DATA / "usage" / f"guests-llm-{time.strftime('%Y-%m-%d')}.json"
        tot.parent.mkdir(parents=True, exist_ok=True)
        m = json.loads(tot.read_text())["n"] if tot.exists() else 0
        if m >= GUESTS_LLM_PER_DAY_TOTAL:
            return False
        tot.write_text(json.dumps({"n": m + 1}))
    f.write_text(json.dumps({"n": n + 1}))
    return True


def _client_ip(request: Request) -> str:
    # on the Sprite the request comes from the Machine, which forwards the visitor's IP
    return (request.headers.get("x-lakaim-client-ip") or request.headers.get("fly-client-ip")
            or (request.client.host if request.client else "") or "?")


def _new_guest(request: Request) -> JSONResponse:
    """POST /api/guest: an account of its own for this browser (ADR 0017)."""
    global _last_prune
    if not GUESTS:
        return JSONResponse({"detail": "guest accounts are off"}, status_code=404)
    now = time.time()
    ip = _client_ip(request)
    recent = [x for x in _guest_ips.get(ip, []) if now - x < 3600]
    if len(recent) >= GUESTS_PER_IP_HOUR:
        return JSONResponse({"detail": "too many new accounts from this network; try again later"}, status_code=429)
    _guest_ips[ip] = recent + [now]
    reg = registry()
    if now - _last_prune > 3600:
        _last_prune = now
        reg.prune_guests(GUEST_IDLE_DAYS)
    player, code = reg.create_guest()
    return JSONResponse({"code": code, "player": {"id": player.id, "name": player.name, "owner": False, "guest": True}})


def start_coach(sid: str) -> str:
    if llm.mode() == "off":
        return "off"
    if not llm_budget_ok():
        store().set_coach(sid, "limit", error="the coach has hit today's read limit for guests")
        return "limit"
    if RUN_COACH_INLINE:
        agent.safe_coach_session(store(), sid)
    else:
        store().set_coach(sid, "pending")
        # the thread carries this request's context (the player and the language)
        ctx = contextvars.copy_context()
        threading.Thread(target=ctx.run, args=(agent.safe_coach_session, store(), sid), daemon=True).start()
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
        raise HTTPException(413, "body too large")
    body = await request.body()
    if len(body) > limit:
        raise HTTPException(413, "body too large")
    try:
        return json.loads(body)
    except json.JSONDecodeError as e:
        raise HTTPException(400, f"invalid JSON: {e}") from e


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "mode": "proxy" if UPSTREAM else "engine", "coach": None if UPSTREAM else llm.mode()}


def _resolve(request: Request) -> players.Player | None:
    reg = registry()
    reg.ensure_owner(OWNER_CODE_SHA256, OWNER_NAME)  # idempotent; the first time it inherits the loose data
    code = (request.headers.get("x-lakaim-code") or "").strip()
    if not code and DEMO:
        return reg.ensure_demo(DEMO_NAME)
    return reg.resolve(code)


@app.middleware("http")
async def who_is_playing(request: Request, call_next):
    path = request.url.path
    lang = i18n.LANG.set(i18n.from_header(request.headers.get("x-lakaim-lang")))
    try:
        return await _who_is_playing(request, call_next, path)
    finally:
        i18n.LANG.reset(lang)


async def _who_is_playing(request: Request, call_next, path: str):
    # on the Machine (proxy) the Sprite decides: the code is just forwarded
    if UPSTREAM or not path.startswith("/api/") or path == "/api/health" or not auth_on():
        return await call_next(request)
    if path == "/api/guest" and request.method == "POST":
        return _new_guest(request)
    player = _resolve(request)
    if path == "/api/access":
        return JSONResponse({
            "required": True,
            "ok": player is not None,
            "player": {"id": player.id, "name": player.name, "owner": player.owner, "demo": player.demo,
                       "guest": player.guest}
            if player else None,
            "guests": GUESTS,
        })
    if player is None:
        return JSONResponse({"detail": "access code required"}, status_code=401)
    if path.startswith("/api/admin/") and not player.owner:
        return JSONResponse({"detail": "only the owner manages players"}, status_code=403)
    token = _player.set(player)
    try:
        return await call_next(request)
    finally:
        _player.reset(token)


# Engine only (the Sprite): on the Machine, /api/access and /api/admin/* are FORWARDED,
# because the player registry lives on the Sprite (test_proxy_mode.py).
if not UPSTREAM:

    @app.get("/api/access")
    def access(request: Request) -> dict:
        # no owner set (local development): open
        return {"required": False, "ok": True, "player": None}

    @app.get("/api/admin/players")
    def admin_players() -> list[dict]:
        return registry().list()

    @app.post("/api/admin/players")
    async def admin_new_player(request: Request) -> JSONResponse:
        body = await _json_body(request, 4 * 1024)
        name = body.get("name") if isinstance(body, dict) and isinstance(body.get("name"), str) else ""
        player, code = registry().create(name)
        # the plain code goes out ONCE, here; the registry keeps only the hash
        return JSONResponse({"id": player.id, "name": player.name, "code": code})

    @app.post("/api/admin/players/{pid}/revoke")
    def admin_revoke(pid: str) -> JSONResponse:
        try:
            ok = registry().revoke(pid)
        except ValueError:
            ok = False
        if not ok:
            raise HTTPException(404, "player does not exist (or is the owner)")
        return JSONResponse({"ok": True})


# seconds between tries while the Sprite wakes up from hibernation (about 30 s in all)
WAKE_RETRIES_S = (1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0)


def _sprite_waking(r) -> bool:
    """The Sprites gateway's page for a Sprite that is starting or restoring (not Lakaim's JSON)."""
    return r.status_code in (502, 503, 504) and "text/html" in (r.headers.get("content-type") or "")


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
            raise HTTPException(413, "body too large")
        headers = {
            "content-type": request.headers.get("content-type", "application/json"),
            # the PERSONAL code goes along: the Sprite is the one that knows whose it is
            "x-lakaim-code": request.headers.get("x-lakaim-code", ""),
            "x-lakaim-lang": request.headers.get("x-lakaim-lang", ""),
            # the visitor's IP (Fly's edge sets it on the Machine): the Sprite limits new guests per IP
            "x-lakaim-client-ip": request.headers.get("fly-client-ip") or (request.client.host if request.client else ""),
        }
        # An idle Sprite hibernates, and the request that finds it restoring gets the Sprites
        # gateway's own 502/503 page (HTML) without ever reaching Lakaim: waiting and sending
        # again is safe, and it wakes up in a few seconds (2026-11-30: a played session was
        # lost this way). Lakaim's own errors are JSON and go straight back.
        r = None
        for wait in (0, *WAKE_RETRIES_S):
            if wait:
                await asyncio.sleep(wait)
            try:
                r = await asyncio.to_thread(_client.request, request.method, f"/api/{path}",
                                            params=dict(request.query_params), content=body or None, headers=headers)
            except httpx.ConnectError:
                continue  # the gateway did not even take the connection: not sent, safe to repeat
            except httpx.HTTPError as e:
                raise HTTPException(502, f"the coach did not respond: {type(e).__name__}") from e
            if not _sprite_waking(r):
                break
            logging.info("sprite waking up (%s on %s %s), waiting %ss", r.status_code, request.method, path, wait)
        if r is None or _sprite_waking(r):
            return JSONResponse({"detail": "The coach's server is waking up and didn't answer in time. Try again in a few seconds."},
                                status_code=503)
        return Response(r.content, status_code=r.status_code, media_type=r.headers.get("content-type"))

else:

    def _since_last(s, result: dict) -> dict | None:
        """The previous session of the same scenario (and the same map), for 'since last time'."""
        from . import body

        spec_id = (result.get("spec") or {}).get("id")
        for prev_id in s.session_ids()[:60]:
            a = s.analysis(prev_id)
            if not a or a.get("scenario") != result.get("scenario") or (a.get("spec") or {}).get("id") != spec_id:
                continue
            return body.since_last({**a, "session_id": prev_id}, result)
        return None

    @app.post("/api/sessions")
    async def create_session(request: Request) -> JSONResponse:
        session = await _json_body(request, MAX_BODY)
        if not isinstance(session, dict):
            raise HTTPException(400, "the session must be an object")
        try:
            result = analyze(session)
        except (InvalidSession, KeyError, TypeError, ValueError) as e:
            raise HTTPException(422, f"invalid session: {e}") from e
        sid = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)
        result["session_id"] = sid
        result["since_last"] = _since_last(store(), result)
        from . import handmaps

        result["train_maps"] = handmaps.for_read(result.get("body"))
        result["played_at"] = time.time()
        ks = session.get("kovaaks_score")
        if isinstance(ks, dict) and isinstance(ks.get("score"), (int, float)):
            # what this run would have scored in KovaaK's (sce.ts kovaaks()): comparable with the player's
            # imported KovaaK's runs (ADR 0023)
            result["kovaaks_score"] = {
                **{k: ks[k] for k in ("score", "movementMax", "kills", "hits", "shots", "damage")
                   if isinstance(ks.get(k), (int, float))},
                "exact": bool(ks.get("exact")),
                "notes": [str(n)[:40] for n in ks.get("notes") or []][:8] if isinstance(ks.get("notes"), list) else [],
            }
        ctx = session.get("context") if isinstance(session.get("context"), dict) else {}
        result["context"] = {"kind": ctx.get("kind") if ctx.get("kind") in game.KINDS else "livre"}
        s = store()
        before = _progress(s)
        s.save_session(sid, session, result)
        result["rewards"] = game.rewards(before, _progress(s), sid)
        # stored alongside, so the reopened results screen (?s=) shows the same thing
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
            return JSONResponse(done)  # the read is already saved: don't pay for the model again
        return JSONResponse({"status": start_coach(sid)})

    @app.post("/api/chat")
    async def chat(request: Request) -> JSONResponse:
        body = await _json_body(request, 16 * 1024)
        if not isinstance(body, dict) or not isinstance(body.get("message"), str):
            raise HTTPException(400, "send {message}")
        text = body["message"].strip()
        if not text or len(text) > MAX_CHAT:
            raise HTTPException(400, f"message empty or longer than {MAX_CHAT} characters")
        sid = body.get("session_id") if isinstance(body.get("session_id"), str) else None
        page = str(body.get("page"))[:40] if isinstance(body.get("page"), str) else None
        if llm.mode() != "off" and not llm_budget_ok():
            raise HTTPException(429, "the coach has hit today's chat limit for guests; come back tomorrow")
        from .coach import tools as coach_tools

        actions: list = []
        token = coach_tools.CLIENT_ACTIONS.set(actions)  # ask_browser appends here (to_thread copies the context)
        try:
            res = await asyncio.to_thread(agent.chat, store(), text, session_id=sid, page=page)
        except agent.CoachUnavailable as e:
            raise HTTPException(503, str(e)) from e
        finally:
            coach_tools.CLIENT_ACTIONS.reset(token)
        return JSONResponse({"reply": res.text, "tools": res.tool_calls, "actions": actions})

    @app.get("/api/chat")
    def chat_history() -> list[dict]:
        return store().chat_history()[-50:]

    # ---------------------------------------- match recordings (Rust recorder)

    @app.post("/api/recordings")
    async def create_recording(request: Request) -> JSONResponse:
        body = await _json_body(request, 16 * 1024)
        meta = body if isinstance(body, dict) else {}
        from . import dossier

        mode = meta.get("mode") if meta.get("mode") in dossier.MODES else None
        meta = {k: meta.get(k) for k in ("name", "game", "local_session", "title") if isinstance(meta.get(k), (str, type(None)))}
        if meta.get("title"):
            meta["title"] = meta["title"].strip()[:80]
        if mode:
            meta["mode"] = mode
        return JSONResponse({"id": store().new_recording(meta)})

    @app.post("/api/recordings/{rid}/name")
    async def name_recording(rid: str, request: Request) -> JSONResponse:
        """The player's own name for a recording ("ranked Ascent, bad day"), instead of only its date."""
        from .coach import tools as coach_tools

        body = await _json_body(request, 2048)
        title = (body or {}).get("title") if isinstance(body, dict) else None
        if title is not None and not isinstance(title, str):
            raise HTTPException(422, "title must be text")
        out = coach_tools.rename_recording(store(), rid, title)
        if "error" in out:
            raise HTTPException(404, out["error"])
        return JSONResponse(out)

    @app.post("/api/recordings/{rid}/mode")
    async def set_recording_mode(rid: str, request: Request) -> JSONResponse:
        """What was played in this recording (deathmatch, competitive...): the dossier groups by it."""
        from . import dossier

        body = await _json_body(request, 1024)
        mode = (body or {}).get("mode") if isinstance(body, dict) else None
        d = store().recording_dir(rid)
        if d is None:
            raise HTTPException(404)
        if mode is not None and mode not in dossier.MODES:
            raise HTTPException(422, f"mode must be one of {', '.join(dossier.MODES)}")
        p = d / "meta.json"
        meta = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        meta["mode"] = mode
        p.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        return JSONResponse({"id": rid, "mode": mode})

    # ---------------------------------------- dossier and routine (ADR 0022)

    def _picked(raw) -> list[str] | None:
        """The recordings the player ticked (ids), or None for "the latest matches"."""
        if raw is None:
            return None
        from . import dossier

        items = raw.split(",") if isinstance(raw, str) else raw if isinstance(raw, list) else []
        s = store()
        ids = [str(i).strip() for i in items if isinstance(i, str) and s.recording_dir(str(i).strip()) is not None]
        return list(dict.fromkeys(ids))[: dossier.MAX_SELECTED]

    @app.get("/api/dossier")
    def get_dossier(mode: str | None = None, ids: str | None = None) -> JSONResponse:
        from . import routine
        from .coach import tools as coach_tools

        token = routine.SCOPE.set({"ids": _picked(ids)})  # the same read the planner gets
        try:
            return JSONResponse(coach_tools.get_player_dossier(store(), mode))
        finally:
            routine.SCOPE.reset(token)

    @app.get("/api/routine")
    def get_routine() -> JSONResponse:
        from . import routine

        pair = routine.latest_pair(store())
        return JSONResponse({"routines": pair, "routine": pair["mixed"] or pair["kovaaks"]})

    @app.post("/api/routine")
    async def make_routine(request: Request) -> JSONResponse:
        """Builds TWO routines from the same matches, side by side: one with KovaaK's maps
        only and one that also has drills generated for the player (ADR 0022)."""
        from . import dossier, routine

        body = await _json_body(request, 8 * 1024)
        body = body if isinstance(body, dict) else {}
        req = str(body.get("request") or "")[:500]
        ids = _picked(body.get("recordings")) if "recordings" in body else None
        s = store()
        d = dossier.build(s, ids=ids)
        if not d["ready"]:
            if ids is not None:
                raise HTTPException(422, "pick at least one processed recording")
            m = d["missing"]
            raise HTTPException(422, f"not enough matches yet: record {m['matches']} more match(es) "
                                     f"and {m['duels']} more duels")
        if llm.mode() == "off":
            raise HTTPException(503, "the coach is off")
        if not llm_budget_ok():
            raise HTTPException(429, "today's coach limit was reached")
        pair = "par-" + secrets.token_hex(4)

        async def one(variant: str):
            try:
                return await asyncio.to_thread(agent.build_routine, s, req, variant=variant, ids=ids, pair=pair)
            except Exception as e:  # noqa: BLE001 - one routine failing must not lose the other
                logging.exception("routine %s", variant)
                return e

        results = dict(zip(routine.VARIANTS, await asyncio.gather(*(one(v) for v in routine.VARIANTS))))
        out: dict = {"routines": {}, "errors": {}}
        for v, res in results.items():
            if isinstance(res, Exception) or res.spec is None:
                why = str(res) if isinstance(res, Exception) else (res.text or "")
                out["routines"][v] = None
                out["errors"][v] = "the planner did not save a routine: " + why[:300]
            else:
                out["routines"][v] = routine.set_explanation(s, res.spec["id"], res.text)
        if not any(out["routines"].values()):
            raise HTTPException(502, " / ".join(out["errors"].values()))
        out["routine"] = out["routines"].get("mixed") or out["routines"].get("kovaaks")
        return JSONResponse(out)

    # ---------------------------------------- the routine's life, KovaaK's runs, timeline (ADR 0023)

    def _routine_or_404(rid: str) -> dict:
        from . import routine

        r = routine.get(store(), rid)
        if r is None:
            raise HTTPException(404, "routine not found")
        return r

    def _routine_out(r: dict) -> dict:
        from . import routine

        return {**r, "status": routine.status(r), "after": routine.after_candidates(store(), r)}

    @app.get("/api/routine/{rid}")
    def routine_one(rid: str) -> JSONResponse:
        return JSONResponse(_routine_out(_routine_or_404(rid)))

    @app.post("/api/routine/{rid}/start")
    def routine_start(rid: str) -> JSONResponse:
        from . import routine

        _routine_or_404(rid)
        return JSONResponse(_routine_out(routine.start(store(), rid)))

    @app.post("/api/routine/{rid}/finish")
    def routine_finish(rid: str) -> JSONResponse:
        from . import routine

        _routine_or_404(rid)
        return JSONResponse(_routine_out(routine.finish(store(), rid)))

    @app.post("/api/routine/{rid}/reopen")
    def routine_reopen(rid: str) -> JSONResponse:
        from . import routine

        _routine_or_404(rid)
        return JSONResponse(_routine_out(routine.update(store(), rid, {"finished_ts": None, "evaluation": None})))

    @app.post("/api/routine/{rid}/evaluate")
    async def routine_evaluate(rid: str, request: Request) -> JSONResponse:
        """Reads the matches recorded after the routine against the ones it was built from;
        the verdict is computed, the coach (if on) puts it in words."""
        from . import routine, routine_eval

        body = await _json_body(request, 8 * 1024)
        body = body if isinstance(body, dict) else {}
        s = store()
        r = _routine_or_404(rid)
        if not r.get("finished_ts"):
            r = routine.finish(s, rid)
        ids = _picked(body.get("recordings")) if body.get("recordings") else [c["id"] for c in routine.after_candidates(s, r)]
        if not ids:
            raise HTTPException(422, "record a deathmatch after the routine (and send it) first")
        ev = routine_eval.evaluate(s, r, ids)
        if llm.mode() != "off" and llm_budget_ok():
            try:
                res = await asyncio.to_thread(agent.explain_evaluation, s, r, ev)
                ev["explanation"] = res.text
            except Exception:  # noqa: BLE001 - the numbers stand without the words
                logging.exception("routine evaluation words")
        r = routine.update(s, rid, {"evaluation": ev})
        return JSONResponse(_routine_out(r))

    @app.post("/api/kovaaks/stats")
    async def kovaaks_stats_import(request: Request) -> JSONResponse:
        """KovaaK's Stats.csv files, picked by the player in the browser (a batch at a time)."""
        from . import kvk_stats

        body = await _json_body(request, 6 * 1024 * 1024)
        if not isinstance(body, dict) or not isinstance(body.get("files"), list):
            raise HTTPException(400, "send {files: [{name, text}], tz_offset_min}")
        try:
            tz = int(body.get("tz_offset_min") or 0)
        except (TypeError, ValueError):
            tz = 0
        try:
            out = kvk_stats.import_files(store(), [f for f in body["files"] if isinstance(f, dict)], max(-840, min(840, tz)))
        except kvk_stats.StatsError as e:
            raise HTTPException(422, str(e)) from e
        return JSONResponse(out)

    @app.get("/api/kovaaks/runs")
    def kovaaks_runs() -> JSONResponse:
        from . import kvk_stats

        rs = kvk_stats.runs(store())
        return JSONResponse({"runs": len(rs), "last_ts": rs[-1]["ts"] if rs else None,
                             "scenarios": kvk_stats.by_scenario(rs)})

    @app.get("/api/timeline")
    def get_timeline() -> JSONResponse:
        from . import timeline

        return JSONResponse(timeline.build(store(), kvk_scenarios=12))

    @app.put("/api/recordings/{rid}/files/{name}")
    async def put_recording_file(rid: str, name: str, request: Request) -> JSONResponse:
        s = store()
        d = s.recording_dir(rid)
        if d is None or name not in s.REC_FILES:
            raise HTTPException(404)
        if int(request.headers.get("content-length") or 0) > MAX_FILE:
            raise HTTPException(413, "file too large")
        data = await request.body()
        if len(data) > MAX_FILE:
            raise HTTPException(413, "file too large")
        (d / name).write_bytes(data)
        return JSONResponse({"ok": True, "bytes": len(data)})

    def _process_result(rid: str, rep: dict) -> dict:
        return {"id": rid, "summary": rep["summary"], "dropped_hud": rep["dropped_hud"],
                "dropped_static": rep.get("dropped_static", 0), "dropped_short": rep["dropped_short"],
                "candidates": rep["candidates"], "boxes": rep["boxes"], "dropped_shape": rep["dropped_shape"],
                "quality": rep["quality"], "problems": rep["problems"], "body": rep.get("body"),
                "train_maps": _train_maps(rep)}

    def _train_maps(rep: dict) -> dict | None:
        """The maps that train what the hand did wrong in this match (handmaps.py)."""
        from . import handmaps

        gaps = (rep.get("technique") or {}).get("techniques")
        return handmaps.for_read(rep.get("body"), gaps)

    def _run_process(d: Path, rid: str, job: dict) -> None:
        def say(stage: str, frac: float) -> None:
            job.update(stage=stage, progress=round(0.1 + 0.9 * frac, 3))

        job.update(stage="reading the recording", progress=0.02)
        if RUN_JOBS_INLINE:
            try:
                rep = recording.extract(recording.load(d), say).to_dict()
                (d / "duels.json").write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
                job.update(status="done", stage="done", progress=1.0, result=_process_result(rid, rep))
            except Exception as e:  # noqa: BLE001 — corrupt parquet, malformed manifest: reported to the player
                logging.exception("processing %s", rid)
                job.update(status="error", detail=f"unreadable recording: {type(e).__name__}: {e}")
            return
        # A process of its own per recording (process_job.py), with no time limit: it always
        # runs to the end. It runs INSIDE the request (process_recording) because a Sprite
        # freezes its processes between requests: work left in the background barely moved
        # (2026-11-30: a 3.5 s analysis took minutes or never ended while the page polled).
        proc = subprocess.Popen([sys.executable, "-m", "lakaim.process_job", str(d)], stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
        error = None
        for line in proc.stdout:  # type: ignore[union-attr]
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if "stage" in msg:
                say(msg["stage"], float(msg.get("frac") or 0))
            elif "error" in msg:
                error = msg["error"]
        code = proc.wait()
        if code == 0 and (d / "duels.json").exists():
            rep = json.loads((d / "duels.json").read_text(encoding="utf-8"))
            job.update(status="done", stage="done", progress=1.0, result=_process_result(rid, rep))
        else:
            logging.error("processing %s: exit %s: %s", rid, code, error)
            job.update(status="error", detail=f"unreadable recording: {error or f'the analysis process exited with {code}'}")

    def _public(job: dict) -> dict:
        out = {k: job[k] for k in ("status", "stage", "progress") if k in job}
        if job["status"] == "done":
            out.update(job["result"])
        if job["status"] == "error":
            out["detail"] = job["detail"]
        return out

    @app.post("/api/recordings/{rid}/process")
    def process_recording(rid: str) -> JSONResponse:
        """Finds the duels and answers when done (200), in the request itself: a Sprite
        freezes its processes between requests, so work left in the background crawled.
        The analysis takes a few seconds awake. A second POST while one runs answers 202
        and the page polls GET .../process."""
        s = store()
        d = s.recording_dir(rid)
        if d is None:
            raise HTTPException(404)
        missing = [f for f in ("manifest.json", "mouse.parquet") if not (d / f).exists()]
        if missing:
            raise HTTPException(422, f"missing files: {', '.join(missing)}")
        key = str(d)
        job = _process_jobs.get(key)
        if job and job["status"] == "running":
            return JSONResponse(_public(job), status_code=202)
        job = {"status": "running", "stage": "starting", "progress": 0.0}
        _process_jobs[key] = job
        _run_process(d, rid, job)
        if job["status"] == "error":
            raise HTTPException(422, job["detail"])
        return JSONResponse(job["result"])

    @app.get("/api/recordings/{rid}/process")
    def process_status(rid: str) -> JSONResponse:
        s = store()
        d = s.recording_dir(rid)
        if d is None:
            raise HTTPException(404)
        job = _process_jobs.get(str(d))
        if job:
            return JSONResponse(_public(job))
        duels = s.duels(rid)
        if duels is None:
            raise HTTPException(404, "not processed yet")
        return JSONResponse({"status": "done", "stage": "done", "progress": 1.0, **_process_result(rid, duels)})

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
            raise HTTPException(404, "process the recording first")
        focus = str(body.get("focus") or "todos")
        # The generator agent composes the drill from the technique gaps (ADR 0016). The
        # deterministic single-phase generator below is the fallback: coach off, today's
        # cap reached, or the agent did not create a drill.
        if llm.mode() != "off" and len([d for d in duels["duels"] if d.get("flick_deg") is not None]) >= generator.MIN_DUELS:
            if llm_budget_ok():
                try:
                    res = await asyncio.to_thread(agent.generate_map, s, rid, GEN_REQUEST.get(focus, ""))
                except Exception:  # noqa: BLE001 — the agent failing falls back to the deterministic map
                    logging.exception("generator agent on %s", rid)
                    res = None
                made = (res.spec or {}).get("id") if res is not None else None
                spec = next((g for g in s.generated() if g.get("id") == made), None) if made else None
                if spec is not None:
                    return JSONResponse({**spec, "explanation": res.text})
        try:
            spec = generator.generate(
                duels["duels"],
                focus=focus,
                scores={
                    "faisca_equilibrium": s.faisca_equilibrium(),
                    "first_shot_on_body_rate": duels["summary"].get("first_shot_on_body_rate"),
                },
                name=body.get("name") if isinstance(body.get("name"), str) else None,
                recording_ids=[rid],
            )
        except generator.NotEnoughDuels as e:
            # the cause ("the screen stopped at 5 s", "no yellow outline seen") is worth more than the count
            why = [p["message"] for p in duels.get("problems") or [] if p.get("code") != "few_duels"]
            raise HTTPException(422, " ".join([str(e) + "."] + why)) from e
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        problems = generator.validate(spec)
        if problems:
            raise HTTPException(422, "scenario failed validation: " + "; ".join(problems))
        s.save_generated(spec)
        return JSONResponse(spec)

    @app.get("/api/scenarios/generated")
    def generated_scenarios() -> list[dict]:
        return store().generated()

    @app.get("/api/kovaaks/maps")
    def kovaaks_maps() -> dict:
        """The maps from the owner's playlists, classified (the Maps tab runs them in the engine)."""
        return knowledge.maps_payload()

    @app.get("/api/kovaaks/sce/{workshop_id}")
    def kovaaks_sce(workshop_id: str) -> Response:
        """A map's real definition (its .sce, compacted): the site runs the map itself, not an approximation."""
        data = knowledge.sce_bytes(workshop_id)
        if data is None:
            raise HTTPException(404, "this map's .sce is not on the server")
        return Response(data, media_type="application/json", headers={"cache-control": "public, max-age=86400"})

    @app.get("/api/kovaaks/variants")
    def kovaaks_variants() -> list[dict]:
        """The map variants the coach created for this player."""
        return store().variants()

    @app.get("/api/memory")
    def memory() -> list[dict]:
        return store().notes()

    # ---------------------------------------------------------- progress (game.py)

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
            raise HTTPException(400, f"daily goal: {list(game.GOALS)} minutes")
        s = store()
        prof = game.load_profile(s.root)
        prof["daily_goal_min"] = minutes
        game.save_profile(s.root, prof)
        return {"daily_goal_min": minutes}

    @app.post("/api/bench")
    async def link_bench(request: Request) -> JSONResponse:
        """Links the Steam account: the Voltaic bench energy becomes the anchor."""
        body = await _json_body(request, 1024)
        account = body.get("account") if isinstance(body, dict) else None
        if not isinstance(account, str) or not account.strip():
            raise HTTPException(400, "send the Steam profile link, the SteamID64 or the custom URL name")
        sid64 = bench.resolve_steam_id(account)
        if not sid64:
            raise HTTPException(404, "could not find that Steam account")
        got = bench.fetch_bench(sid64)
        if not got["benches"]:
            raise HTTPException(502, "KovaaK's did not respond; try again in a little while")
        if got["played"] == 0:
            raise HTTPException(404, "this account has no scores on the Voltaic S5 benchmarks yet")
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
        """Friends league: every active player on this Sprite, by their progress
        this week. Only name, %, Score and the week's XP leave here."""
        me = _player.get()
        reg = registry()
        rows = []
        if me is None:
            s = store()
            rows.append(("you", "You", game.records_from_store(s), game.load_profile(s.root)))
        else:
            for p in reg.list():
                if p["revoked"]:
                    continue
                s = Store(reg.folder(p["id"]))
                rows.append((p["id"], p["name"], game.records_from_store(s), game.load_profile(s.root)))
        return game.league(rows, me.id if me else "you")


# The recorder (lakaim-recorder.exe) to download from the Recorder tab. On the Machine,
# the Dockerfile builds the .exe from source (the `recorder` stage) and puts it in
# LAKAIM_DOWNLOADS; in dev, this machine's recorder/target-win is used. Outside /api,
# so it does not ask for an access code and is not forwarded to the Sprite.
DOWNLOADS = Path(os.environ.get("LAKAIM_DOWNLOADS", ROOT / "recorder" / "target-win"))
RECORDER_EXE = "lakaim-recorder.exe"


@app.get(f"/download/{RECORDER_EXE}")
def download_recorder() -> FileResponse:
    f = DOWNLOADS / RECORDER_EXE
    if not f.is_file():
        raise HTTPException(404, "the recorder is not available on this server")
    return FileResponse(f, media_type="application/vnd.microsoft.portable-executable", filename=RECORDER_EXE)


if WEB.exists():
    app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")
    if (WEB / "art").exists():  # the drawn crew and doodles of the home (web/public/art, cut from the design brief)
        app.mount("/art", StaticFiles(directory=WEB / "art"), name="art")
    if (WEB / "kvk").exists():  # the KovaaK's pack (themes, crosshairs and sounds), from web/public/kvk
        app.mount("/kvk", StaticFiles(directory=WEB / "kvk"), name="kvk")

    @app.get("/{path:path}")
    def spa(path: str) -> FileResponse:
        return FileResponse(WEB / "index.html")
