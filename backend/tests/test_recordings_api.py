"""O caminho do site: cria a gravação, sobe os arquivos do gravador, processa,
gera o cenário e o cenário aparece na lista."""

from pathlib import Path

from fastapi.testclient import TestClient

from lakaim import server
from lakaim.synth_recording import SynthDuel, write

DUELS = [
    SynthDuel(appear_ms=500 + 2000 * i, world_yaw=y, world_pitch=p, speed=12.0 * (-1) ** i, reversal_ms=600, visible_ms=1200)
    for i, (y, p) in enumerate([(14, -1), (-6, 0.5), (20, -2), (3, 0), (-12, -1.5)])
]


def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path / "data")
    return TestClient(server.app)


def upload(c, folder: Path) -> str:
    rid = c.post("/api/recordings", json={"name": "partida teste", "game": "valorant"}).json()["id"]
    for f in ("manifest.json", "mouse.parquet", "enemies.parquet", "screen.parquet", "screen_stats.json"):
        r = c.put(f"/api/recordings/{rid}/files/{f}", content=(folder / f).read_bytes())
        assert r.status_code == 200, r.text
    return rid


def test_upload_process_generate_list(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    rid = upload(c, write(tmp_path / "rec", DUELS))
    proc = c.post(f"/api/recordings/{rid}/process").json()
    assert proc["summary"]["duels"] == len(DUELS)
    assert proc["dropped_hud"] >= 1
    spec = c.post(f"/api/recordings/{rid}/generate", json={"focus": "todos"}).json()
    assert spec["family"] == "gerado" and spec["motion"]["kind"] == "strafe"
    assert spec["source"]["recordings"] == [rid]
    assert c.get("/api/scenarios/generated").json()[0]["id"] == spec["id"]
    assert c.get("/api/recordings").json()[0]["summary"]["duels"] == len(DUELS)


def test_unknown_file_names_and_ids_are_refused(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    rid = c.post("/api/recordings", json={}).json()["id"]
    # caminho com ../ codificado nem casa com a rota: recusado, e nada é escrito fora da pasta
    assert c.put(f"/api/recordings/{rid}/files/..%2F..%2Fescapou.py", content=b"x").status_code in (404, 405)
    assert not list(tmp_path.rglob("escapou.py"))
    assert c.put(f"/api/recordings/{rid}/files/evil.exe", content=b"x").status_code == 404
    assert c.put("/api/recordings/rec-nao-existe/files/mouse.parquet", content=b"x").status_code == 404


def test_generate_before_process_is_404_and_garbage_is_422(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    rid = c.post("/api/recordings", json={}).json()["id"]
    assert c.post(f"/api/recordings/{rid}/generate", json={}).status_code == 404
    c.put(f"/api/recordings/{rid}/files/manifest.json", content=b"{}")
    c.put(f"/api/recordings/{rid}/files/mouse.parquet", content=b"isto nao e parquet")
    assert c.post(f"/api/recordings/{rid}/process").status_code == 422


def test_too_few_duels_is_a_clear_422(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    rid = upload(c, write(tmp_path / "rec", DUELS[:2]))
    c.post(f"/api/recordings/{rid}/process")
    r = c.post(f"/api/recordings/{rid}/generate", json={})
    assert r.status_code == 422 and "poucos duelos" in r.text


def test_zero_duels_explains_the_cause_instead_of_counting(tmp_path, monkeypatch):
    # a partida real de 25/11: a tela parou aos 4,7 s e o mouse seguiu até o fim
    c = client(tmp_path, monkeypatch)
    rid = upload(c, write(tmp_path / "rec", DUELS, hud=False, total_ms=40_000, screen_until_ms=4_700,
                          app_version="0.2.0", enemy_color="yellow"))
    proc = c.post(f"/api/recordings/{rid}/process").json()
    assert proc["problems"][0]["code"] == "screen_stopped"
    r = c.post(f"/api/recordings/{rid}/generate", json={})
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert detail.startswith("poucos duelos") and "parou aos 5 s" in detail and "0.3.0" in detail


def test_recorder_download_is_served_without_the_access_code(tmp_path, monkeypatch):
    # o repositório é privado: o .exe sai do próprio site (o Dockerfile o compila)
    c = client(tmp_path, monkeypatch)
    monkeypatch.setattr(server, "DOWNLOADS", tmp_path / "downloads")
    assert c.get("/download/lakaim-recorder.exe").status_code == 404
    (tmp_path / "downloads").mkdir()
    (tmp_path / "downloads" / "lakaim-recorder.exe").write_bytes(b"MZ" + b"\0" * 64)
    monkeypatch.setattr(server, "OWNER_CODE_SHA256", "x" * 64)  # site com código: o download não pede
    r = c.get("/download/lakaim-recorder.exe")
    assert r.status_code == 200 and r.content[:2] == b"MZ"
    assert "attachment" in r.headers["content-disposition"]
