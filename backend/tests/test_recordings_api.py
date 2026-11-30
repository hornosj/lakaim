"""The site's path: create the recording, upload the recorder's files, process,
generate the scenario and the scenario shows up in the list."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lakaim import generator, server
from lakaim.synth_recording import SynthDuel, write

DUELS = [
    SynthDuel(appear_ms=500 + 2000 * i, world_yaw=y, world_pitch=p, speed=12.0 * (-1) ** i, reversal_ms=600, visible_ms=1200)
    for i, (y, p) in enumerate([(14, -1), (-6, 0.5), (20, -2), (3, 0), (-12, -1.5)])
]


def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path / "data")
    return TestClient(server.app)


def not_enough_duels(n: int) -> str:
    """The generator's own message for n duels, so the test doesn't pin its wording."""
    with pytest.raises(generator.NotEnoughDuels) as e:
        generator.generate([{"flick_deg": 1.0}] * n)
    return str(e.value)


def upload(c, folder: Path) -> str:
    rid = c.post("/api/recordings", json={"name": "test match", "game": "valorant"}).json()["id"]
    for f in ("manifest.json", "mouse.parquet", "enemies.parquet", "screen.parquet", "screen_stats.json"):
        r = c.put(f"/api/recordings/{rid}/files/{f}", content=(folder / f).read_bytes())
        assert r.status_code == 200, r.text
    return rid


def test_upload_process_generate_list(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    rid = upload(c, write(tmp_path / "rec", DUELS))
    proc = c.post(f"/api/recordings/{rid}/process").json()
    assert proc["summary"]["duels"] == len(DUELS)
    assert proc["dropped_hud"] + proc["dropped_static"] >= 1
    spec = c.post(f"/api/recordings/{rid}/generate", json={"focus": "todos"}).json()
    assert spec["family"] == "gerado" and spec["motion"]["kind"] == "strafe"
    assert spec["source"]["recordings"] == [rid]
    assert c.get("/api/scenarios/generated").json()[0]["id"] == spec["id"]
    assert c.get("/api/recordings").json()[0]["summary"]["duels"] == len(DUELS)


def test_unknown_file_names_and_ids_are_refused(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    rid = c.post("/api/recordings", json={}).json()["id"]
    # an encoded ../ path doesn't even match the route: refused, and nothing is written outside the folder
    assert c.put(f"/api/recordings/{rid}/files/..%2F..%2Fescaped.py", content=b"x").status_code in (404, 405)
    assert not list(tmp_path.rglob("escaped.py"))
    assert c.put(f"/api/recordings/{rid}/files/evil.exe", content=b"x").status_code == 404
    assert c.put("/api/recordings/rec-does-not-exist/files/mouse.parquet", content=b"x").status_code == 404


def test_generate_before_process_is_404_and_garbage_is_422(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    rid = c.post("/api/recordings", json={}).json()["id"]
    assert c.post(f"/api/recordings/{rid}/generate", json={}).status_code == 404
    c.put(f"/api/recordings/{rid}/files/manifest.json", content=b"{}")
    c.put(f"/api/recordings/{rid}/files/mouse.parquet", content=b"this is not parquet")
    assert c.post(f"/api/recordings/{rid}/process").status_code == 422


def test_too_few_duels_is_a_clear_422(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    rid = upload(c, write(tmp_path / "rec", DUELS[:2]))
    c.post(f"/api/recordings/{rid}/process")
    r = c.post(f"/api/recordings/{rid}/generate", json={})
    assert r.status_code == 422 and r.json()["detail"].startswith(not_enough_duels(2))


def test_zero_duels_explains_the_cause_instead_of_counting(tmp_path, monkeypatch):
    # the real match of 2026-11-25: the screen stopped at 4.7 s and the mouse went on to the end
    c = client(tmp_path, monkeypatch)
    rid = upload(c, write(tmp_path / "rec", DUELS, hud=False, total_ms=40_000, screen_until_ms=4_700,
                          app_version="0.2.0", enemy_color="yellow"))
    proc = c.post(f"/api/recordings/{rid}/process").json()
    assert proc["problems"][0]["code"] == "screen_stopped"
    r = c.post(f"/api/recordings/{rid}/generate", json={})
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert detail.startswith(not_enough_duels(proc["summary"]["duels"]))
    assert "stopped at 5 s" in detail and "0.3.0" in detail


def test_recorder_download_is_served_without_the_access_code(tmp_path, monkeypatch):
    # the repository is private: the .exe is served by the site itself (the Dockerfile builds it)
    c = client(tmp_path, monkeypatch)
    monkeypatch.setattr(server, "DOWNLOADS", tmp_path / "downloads")
    assert c.get("/download/lakaim-recorder.exe").status_code == 404
    (tmp_path / "downloads").mkdir()
    (tmp_path / "downloads" / "lakaim-recorder.exe").write_bytes(b"MZ" + b"\0" * 64)
    monkeypatch.setattr(server, "OWNER_CODE_SHA256", "x" * 64)  # site with a code: the download doesn't ask for it
    r = c.get("/download/lakaim-recorder.exe")
    assert r.status_code == 200 and r.content[:2] == b"MZ"
    assert "attachment" in r.headers["content-disposition"]


def test_processing_runs_in_the_background_and_reports_progress(tmp_path, monkeypatch):
    import time

    c = client(tmp_path, monkeypatch)
    monkeypatch.setattr(server, "RUN_JOBS_INLINE", False)
    rid = upload(c, write(tmp_path / "rec", DUELS))
    assert c.get(f"/api/recordings/{rid}/process").status_code == 404  # not started
    started = c.post(f"/api/recordings/{rid}/process")
    assert started.status_code == 202 and started.json()["status"] == "running"
    for _ in range(200):
        st = c.get(f"/api/recordings/{rid}/process").json()
        assert 0.0 <= st["progress"] <= 1.0 and st["stage"]
        if st["status"] != "running":
            break
        time.sleep(0.05)
    assert st["status"] == "done" and st["summary"]["duels"] == len(DUELS)
    # the generator reads what the job saved
    assert c.post(f"/api/recordings/{rid}/generate", json={"focus": "todos"}).status_code == 200


def test_processing_runs_in_a_child_process_and_reports_progress(tmp_path, monkeypatch):
    """Production: each recording is analyzed in a process of its own (process_job.py),
    with a time limit, and the page polls for the stage."""
    import time

    c = client(tmp_path, monkeypatch)
    monkeypatch.setattr(server, "RUN_JOBS_INLINE", False)
    rid = upload(c, write(tmp_path / "rec", DUELS))
    assert c.post(f"/api/recordings/{rid}/process").status_code == 202
    for _ in range(300):
        st = c.get(f"/api/recordings/{rid}/process").json()
        if st["status"] != "running":
            break
        time.sleep(0.1)
    assert st["status"] == "done" and st["summary"]["duels"] == len(DUELS)


def test_a_child_that_hangs_is_killed_and_reported(tmp_path, monkeypatch):
    import time

    c = client(tmp_path, monkeypatch)
    monkeypatch.setattr(server, "RUN_JOBS_INLINE", False)
    monkeypatch.setattr(server, "PROCESS_TIMEOUT_S", 0.01)
    rid = upload(c, write(tmp_path / "rec", DUELS))
    c.post(f"/api/recordings/{rid}/process")
    for _ in range(300):
        st = c.get(f"/api/recordings/{rid}/process").json()
        if st["status"] != "running":
            break
        time.sleep(0.1)
    assert st["status"] == "error" and "analysis stopped" in st["detail"]


def test_build_scenario_goes_through_the_generator_agent(tmp_path, monkeypatch):
    """The Recorder page's button composes the drill (ADR 0016), not the old single-phase map."""
    from lakaim.coach import agent, llm, tools

    c = client(tmp_path, monkeypatch)
    rid = upload(c, write(tmp_path / "rec", DUELS))
    c.post(f"/api/recordings/{rid}/process")
    monkeypatch.setattr(llm, "mode", lambda: "key")
    seen = {}

    def fake_generate_map(store, recording_id, request="", client=None, model=None):
        seen["request"] = request
        from lakaim import composer

        top = tools.get_technique_gaps(store, recording_id)["drill_targets"][0]
        block = next(b.id for b in composer.BLOCKS if top in b.trains)
        out = tools.compose_scenario(store, recording_id, name="Arrive, then fire", phases=[
            {"block": block, "technique": top, "why": "the biggest gap", "seconds": 60}])
        return agent.MapResult(text="One phase: shot timing.", spec=out["created"], model="fake", turns=1)

    monkeypatch.setattr(agent, "generate_map", fake_generate_map)
    spec = c.post(f"/api/recordings/{rid}/generate", json={"focus": "overshoot"}).json()
    assert spec["id"].startswith("composto-") and len(spec["phases"]) == 1
    assert spec["explanation"] == "One phase: shot timing."
    assert "past the head" in seen["request"]
    # if the agent makes nothing, the old map is the fallback
    monkeypatch.setattr(agent, "generate_map", lambda *a, **k: agent.MapResult(text="", spec=None, model="f", turns=1))
    old = c.post(f"/api/recordings/{rid}/generate", json={}).json()
    assert old["id"].startswith("gerado-")
