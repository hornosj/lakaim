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
