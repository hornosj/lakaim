"""The KovaaK's maps from their own files (.sce): parsing, the rules read from
them and the routes that serve them (kvk_maps/sce.py, ADR 0014)."""

import gzip
import json

from fastapi.testclient import TestClient

from kvk_maps import sce
from lakaim import server
from lakaim.coach import knowledge

HEADER = """Name=Test Map
PlayerCharacters=Player
PlayerProfile=Player
AddedBots=target.bot;target.bot
BotMaxLives=0;0
PlayerTeam=1
BotTeams=2;2
MapScale={scale}
Timelimit=60.0
Timescale=1.0
ScorePerKill=1.0
InvincibleBots=false
"""

PROFILES = """
[Bot Profile]
Name=target
DodgeProfileNames=still
DodgeProfileWeights=1.0
CharacterProfile=target
AbilityUseTimer=0.1

[Character Profile]
Name=Player
MaxHealth=100.0
WeaponProfileNames=pistol;;;;;;;
MainBBType=Cylindrical
MainBBHeight=230.0
MainBBRadius=55.0
CameraOffset=X=0.000 Y=0.000 Z=0.000

[Character Profile]
Name=target
MaxHealth={health}
MainBBType=Spheroid
MainBBHeight=32.0
MainBBRadius=15.0
MaxSpeed=0.0
AbilityProfileNames={abilities}
MinRespawnDelay=0.1
MaxRespawnDelay=0.1

[Dodge Profile]
Name=still
ToggleLeftRight=true

[Weapon Profile]
Name=pistol
Type=Hitscan
DamagePerShot=1.0
TimeBetweenShots=0.1
Category=SemiAuto
{extra}"""

REFLEX = """
[Map Data]
reflex map version 8
global
	entity
		type WorldSpawn
	brush
		vertices
			-100.000000 -16.000000 -100.000000
			100.000000 -16.000000 -100.000000
			100.000000 -16.000000 100.000000
			-100.000000 -16.000000 100.000000
			-100.000000 0.000000 -100.000000
			100.000000 0.000000 -100.000000
			100.000000 0.000000 100.000000
			-100.000000 0.000000 100.000000
		faces
			0.0 0.0 1.0 1.0 0.0 0 1 2 3 0xff3f3f3f common/materials/stone/stone
			0.0 0.0 1.0 1.0 0.0 4 5 6 7 0x00000000
			0.0 0.0 1.0 1.0 0.0 0 1 5 4 0x00000000 internal/editor/textures/editor_clip
	entity
		type PlayerSpawn
		Vector3 position 0.000000 0.000000 -50.000000
		Bool8 teamB 0
	entity
		type PlayerSpawn
		Vector3 position 10.000000 0.000000 50.000000
		Vector3 angles 180.000000 0.000000 0.000000
		Bool8 teamA 0
"""


def _sce(scale=2.0, health="1.0", abilities="", extra="", mapdata=REFLEX) -> str:
    return HEADER.format(scale=scale) + PROFILES.format(health=health, abilities=abilities, extra=extra) + mapdata


def test_reflex_map_scaled_with_spawns_by_team_and_hidden_clip_faces():
    c = sce.compact(sce.parse(_sce()), "123")
    assert c["map"]["playerSpawns"] == [[0.0, 0.0, -100.0, 0.0]]  # MapScale 2
    assert c["map"]["botSpawns"] == [[20.0, 0.0, 100.0, 180.0]]
    (b,) = c["map"]["brushes"]
    assert b["v"][0] == [-200.0, -32.0, -200.0]
    colors = [f[-1] for f in b["f"]]
    assert colors == [0x3F3F3F, -1, -2]  # own color, theme color, never drawn (clip)
    assert len(c["slots"]) == 2 and c["slots"][0]["profiles"] == ["target"]
    assert c["player"]["weapon"]["name"] == "pistol" and not c["player"]["weapon"]["auto"]


def test_shared_spawns_give_the_player_the_first_one():
    shared = REFLEX.replace("\t\tBool8 teamB 0\n", "").replace("\t\tBool8 teamA 0\n", "")
    c = sce.compact(sce.parse(_sce(mapdata=shared)), "1")
    assert len(c["map"]["playerSpawns"]) == 1 and c["map"]["playerSpawns"][0][:3] == [0.0, 0.0, -100.0]
    assert [p[:3] for p in c["map"]["botSpawns"]] == [[20.0, 0.0, 100.0]]


SELF_DESTRUCT = """
[Weapon Ability Profile]
Name=Self Destruct
ChargeTimer=0.26
WeaponProfile=explode

[Weapon Profile]
Name=explode
Type=Hitscan
TimeBetweenShots=0.26
DelayBeforeShot=0.25
Explosive=true
DamageAtCenter=1.0
SelfDamageMultiplier=1.0
"""

SELF_DAMAGE_PROJECTILE = """
[Weapon Ability Profile]
Name=selfdamage
ChargesOnSpawn=1.0
ChargeTimer=0.09
WeaponProfile=selfdamage 400 ms

[Weapon Profile]
Name=selfdamage 400 ms
Type=Projectile
TimeBetweenShots=0.6
DelayBeforeShot=0.0
DelayAfterSpawn=0.01
Explosive=true
DamageAtCenter=2.0
SelfDamageMultiplier=1.0
"""


def test_timed_targets_live_as_long_as_their_names_say():
    # "1wall6targets TE" 250ms: one 1-damage blast after 0.25 s
    c = sce.compact(sce.parse(_sce(abilities="Self Destruct.abilwep;;;", extra=SELF_DESTRUCT)), "1")
    assert c["profiles"]["target"]["char"]["life"] == 0.25
    # "Reflex Flick ... 600ms": two 2-damage blasts against 3 health, the second at 0.6 + 0.01 s
    c = sce.compact(sce.parse(_sce(health="3.0", abilities="selfdamage.abilwep", extra=SELF_DAMAGE_PROJECTILE)), "1")
    assert c["profiles"]["target"]["char"]["life"] == 0.61
    # no ability: no timer
    assert sce.compact(sce.parse(_sce()), "1")["profiles"]["target"]["char"]["life"] is None


JSON_MAP = """
[Map Data]
{"materialSets": [], "version": "0.0.7", "objects": [
  {"location": "-512, 512, -208", "mesh": "Cube", "name": "Default", "rotation": "0, 0, -90",
   "scale": "10.24, 10.24, 0.16", "type": "brush"},
  {"location": "0, 0, 0", "mesh": "Cube", "name": "Clip", "rotation": "0, 0, 0", "scale": "1, 1, 1", "type": "brush"},
  {"location": "480, 0, 4", "name": "SpawnPoint", "rotation": "0, 0, -180", "scale": "1, 1, 1", "type": "gameObject",
   "properties": [{"name": "TeamMask", "value": 2}]},
  {"location": "0, 0, 4", "name": "SpawnPoint", "rotation": "0, 0, 0", "scale": "1, 1, 1", "type": "gameObject",
   "properties": [{"name": "TeamMask", "value": 1}]}
]}
"""


def test_json_map_cubes_pivot_at_the_corner_in_the_reflex_frame():
    c = sce.compact(sce.parse(_sce(scale=1.0, mapdata=JSON_MAP)), "1")
    # Unreal (X forward, Y right, Z up) -> (x right, y up, z forward)
    assert c["map"]["playerSpawns"] == [[0.0, 4.0, 0.0, 0.0]]
    assert c["map"]["botSpawns"] == [[0.0, 4.0, 480.0, -180.0]]
    floor, clip = c["map"]["brushes"]
    xs = [v[0] for v in floor["v"]]
    zs = [v[2] for v in floor["v"]]
    ys = [v[1] for v in floor["v"]]
    # 1024 × 1024 slab centered on the player, 16 thick, at Z = -208
    assert round(min(xs)) == -512 and round(max(xs)) == 512
    assert round(min(zs)) == -512 and round(max(zs)) == 512
    assert round(min(ys)) == -208 and round(max(ys)) == -192
    assert all(f[-1] == -2 for f in clip["f"]) and clip["s"] == 0  # clip: never drawn, shots pass


def test_summary_reads_count_size_and_interaction():
    c = sce.compact(sce.parse(_sce()), "1")
    s = sce.summary(c)
    assert s["targets"] == 2 and s["interaction"] == "click" and not s["moving"]
    assert 0 < s["radius_deg"] < 20 and s["workshop_id"] == "1"


def test_routes_serve_the_index_and_each_map(tmp_path, monkeypatch):
    idx = knowledge.sce_index()
    assert idx, "kovaaks_sce/index.json should ship with the backend"
    map_id, summ = next(iter(idx.items()))
    monkeypatch.setattr(server, "DATA", tmp_path)
    c = TestClient(server.app)
    maps = c.get("/api/kovaaks/maps").json()["maps"]
    m = next(x for x in maps if x["id"] == map_id)
    assert m["sce"]["workshop_id"] == summ["workshop_id"]
    res = c.get(f"/api/kovaaks/sce/{summ['workshop_id']}")
    assert res.status_code == 200
    body = res.json()
    assert body["id"] == summ["workshop_id"] and body["map"]["playerSpawns"]
    assert c.get("/api/kovaaks/sce/999999999").status_code == 404
    assert knowledge.sce_bytes("../secret") is None and knowledge.sce_bytes("") is None


def test_every_shipped_map_has_spawns_bots_and_a_weapon():
    for f in sorted(knowledge.SCE_DIR.glob("*.json.gz")):
        c = json.loads(gzip.decompress(f.read_bytes()))
        assert c["map"]["playerSpawns"] and c["map"]["botSpawns"], f.name
        assert c["slots"] and all(p in c["profiles"] for s in c["slots"] for p in s["profiles"]), f.name
        assert c["player"]["weapon"]["between"] >= 0, f.name
