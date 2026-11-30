"""In proxy mode (the public Machine), the SPRITE decides who the player is:
the Machine cannot answer /api/access or /api/admin/* on its own."""

import importlib

import lakaim.server as server_mod


def test_proxy_mode_forwards_access_and_admin(monkeypatch):
    monkeypatch.setenv("LAKAIM_UPSTREAM", "https://sprite.invalid")
    try:
        srv = importlib.reload(server_mod)
        local = {getattr(r, "path", "") for r in srv.app.routes}
        assert "/api/access" not in local
        assert "/api/admin/players" not in local
        assert "/api/{path:path}" in local
    finally:
        monkeypatch.delenv("LAKAIM_UPSTREAM")
        importlib.reload(server_mod)


class _Resp:
    def __init__(self, status, ctype, content):
        self.status_code, self.headers, self.content = status, {"content-type": ctype}, content


def _proxy(monkeypatch, replies):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("LAKAIM_UPSTREAM", "https://sprite.invalid")
    srv = importlib.reload(server_mod)
    monkeypatch.setattr(srv, "WAKE_RETRIES_S", (0.01, 0.01, 0.01))
    calls = []

    def request(method, url, **kw):
        calls.append(url)
        r = replies[min(len(calls), len(replies)) - 1]
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(srv._client, "request", request)
    return TestClient(srv.app), calls


def test_the_machine_waits_for_a_hibernating_sprite(monkeypatch):
    """The Sprites gateway answers its own HTML 502 while the Sprite restores: the
    Machine tries again instead of handing that page to the player (a played session
    was lost this way on 2026-11-30)."""
    import httpx

    gateway = _Resp(502, "text/html; charset=utf-8", b"<!DOCTYPE html>Sprites Gateway: it may be starting up")
    ok = _Resp(200, "application/json", b'{"session_id": "x"}')
    try:
        c, calls = _proxy(monkeypatch, [gateway, httpx.ConnectError("refused"), ok])
        r = c.post("/api/sessions", json={"schema": 1})
        assert r.status_code == 200 and r.json() == {"session_id": "x"} and len(calls) == 3
        # Lakaim's own errors are JSON: passed on at once, not retried
        c, calls = _proxy(monkeypatch, [_Resp(422, "application/json", b'{"detail": "invalid session"}')])
        assert c.post("/api/sessions", json={}).status_code == 422 and len(calls) == 1
        # a Sprite that never wakes: a short JSON explanation, never the gateway's HTML
        c, calls = _proxy(monkeypatch, [gateway])
        r = c.post("/api/sessions", json={})
        assert r.status_code == 503 and "waking up" in r.json()["detail"] and len(calls) == 4
    finally:
        monkeypatch.delenv("LAKAIM_UPSTREAM")
        importlib.reload(server_mod)
