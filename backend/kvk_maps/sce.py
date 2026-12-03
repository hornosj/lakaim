"""KovaaK's scenario files (.sce) -> the compact definition the site's engine runs.

The maps from the owner's playlists are Steam Workshop items (app 824270). Each
one is a .sce: an INI-like header (scenario rules), profile sections (bots,
characters, dodge, weapons, abilities, bot rotations) and the map itself in
Reflex format (convex brushes + entities, the PlayerSpawn points included).

    # 1. ids: names -> Workshop ids, read from the game's scenario cache
    python -I kvk_maps/sce.py ids  "<KovaaK's>/cache/SteamScenarioCache_Public.bin"
    # 2. download (steamcmd logged into an account that owns KovaaK's):
    #    steamcmd +login <user> +runscript <kvk_maps.txt written by step 1>
    # 3. compact every downloaded .sce into lakaim/coach/kovaaks_sce/
    python -I kvk_maps/sce.py build "<steamcmd>/steamapps/workshop/content/824270"

The output keeps what the engine simulates (docs/design-kovaaks-sce.md):
geometry, spawns, hitboxes, bot movement, health, weapon, scoring and time.
"""

from __future__ import annotations

import gzip
import json
import math
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAPS = HERE.parent / "lakaim" / "coach" / "kovaaks_maps.json"
OUT = HERE.parent / "lakaim" / "coach" / "kovaaks_sce"
IDS = HERE / "fonte" / "workshop_ids.json"

FORMAT = 1
# materials that are never drawn: clip brushes and the editor's empty texture
HIDDEN = ("editor_clip", "__TB_empty", "editor_weaponclip", "editor_trigger", "editor_hint", "editor_skip")
# materials that do not stop shots (player clip and the like)
SHOT_THROUGH = ("editor_clip", "__TB_empty", "editor_trigger", "editor_hint", "editor_skip")


# ------------------------------------------------------------------ parsing


def parse(text: str) -> dict:
    """Header, profile sections (by kind, in file order) and the Reflex map."""
    text = text.replace("\r", "").lstrip("﻿")
    head, _, mapdata = text.partition("\n[Map Data]\n")
    header: dict[str, str] = {}
    sections: dict[str, list[dict[str, str]]] = {}
    cur = header
    for line in head.split("\n"):
        if line.startswith("[") and line.rstrip().endswith("]"):
            cur = {}
            sections.setdefault(line.strip()[1:-1], []).append(cur)
        elif "=" in line:
            k, v = line.split("=", 1)
            cur.setdefault(k.strip(), v.strip())
    return {"header": header, "sections": sections, "map": parse_map(mapdata)}


def parse_map(text: str) -> dict:
    if text.lstrip().startswith("{"):
        # some files carry bytes after the JSON object: read the object only
        obj, _ = json.JSONDecoder().raw_decode(text.lstrip())
        return {"kind": "json", **obj}
    brushes: list[dict] = []
    entities: list[dict] = []
    cur: dict | None = None
    mode = ""
    for line in text.split("\n"):
        depth = len(line) - len(line.lstrip("\t"))
        s = line.strip()
        if not s:
            continue
        if depth == 1:
            mode = ""
            if s.startswith("brush"):
                cur = {"v": [], "f": []}
                brushes.append(cur)
            elif s.startswith("entity"):
                cur = {}
                entities.append(cur)
            else:
                cur = None
            continue
        if cur is None:
            continue
        if "v" in cur and depth == 2:
            mode = s
            continue
        if "v" in cur and depth == 3:
            p = s.split()
            if mode == "vertices":
                cur["v"].append([float(x) for x in p[:3]])
            elif mode == "faces":
                idx: list[int] = []
                color = 0
                material = ""
                for tok in p[5:]:
                    if re.fullmatch(r"\d+", tok):
                        idx.append(int(tok))
                    elif tok.startswith("0x"):
                        color = int(tok, 16)
                    else:
                        material = tok
                cur["f"].append({"i": idx, "c": color, "m": material})
            continue
        if "v" not in cur and depth == 2:
            p = s.split()
            if p[0] == "type":
                cur["type"] = p[1]
            elif len(p) >= 3:
                cur[p[1]] = p[2:] if len(p) > 3 else p[2]
    return {"kind": "reflex", "brushes": brushes, "entities": entities}


# --------------------------------------------------------------- helpers


def fnum(v: str | None, default: float = 0.0) -> float:
    try:
        return float(v) if v not in (None, "") else default
    except ValueError:
        return default


def fbool(v: str | None) -> bool:
    return (v or "").strip().lower() == "true"


def vec(v: str | None) -> list[float]:
    m = re.findall(r"[XYZ]=(-?[\d.]+)", v or "")
    return [float(x) for x in m] if len(m) == 3 else [0.0, 0.0, 0.0]


def strip_ext(name: str) -> str:
    return re.sub(r"\.(bot|rot|abil\w*|sce)$", "", name.strip(), flags=re.I)


def norm(name: str) -> str:
    return (name or "").strip().lower()


class NameMap(dict):
    """Profiles by name, looked up the way KovaaK's does: ignoring case and edge spaces
    ("target.bot" finds "Target"; "EXCLUSIVE NAME .rot" finds "EXCLUSIVE NAME ")."""

    def __getitem__(self, k):
        return super().__getitem__(norm(k))

    def __contains__(self, k):
        return super().__contains__(norm(k))

    def get(self, k, default=None):
        return super().get(norm(k), default)


def by_name(sections: dict, kind: str) -> NameMap:
    out = NameMap()
    for s in sections.get(kind, []):
        out.setdefault(norm(s.get("Name", "")), s)
    return out


def r3(x: float) -> float:
    return round(x, 3)


# --------------------------------------------------------------- compacting


def weapon(w: dict | None) -> dict | None:
    if not w:
        return None
    mv = vec(w.get("MuzzleVelocityMax"))
    return {
        "name": w.get("Name", ""),
        "type": w.get("Type", "Hitscan"),  # Hitscan | Projectile
        "auto": w.get("Category", "SemiAuto") != "SemiAuto",
        "category": w.get("Category", "SemiAuto"),
        "shots": max(1, int(fnum(w.get("ShotsPerClick"), 1))),
        "damage": fnum(w.get("DamagePerShot"), 1),
        "between": fnum(w.get("TimeBetweenShots"), 0.1),
        "delay": fnum(w.get("DelayBeforeShot")),
        "pierces": fbool(w.get("Pierces")),
        "headshot": fbool(w.get("HeadshotCapable")),
        "headMult": fnum(w.get("HeadshotMultiplier"), 1),
        "speed": r3(abs(mv[0])),  # projectile speed (units/s)
        "gravity": fnum(w.get("GravityScale"), 1),
        "projRadius": fnum(w.get("ProjectileEnemyHitRadius"), 1),
        "explosive": fbool(w.get("Explosive")),
        "selfDamage": fnum(w.get("SelfDamageMultiplier")),
        "range": fnum(w.get("MaxHitscanRange"), 1e6),
    }


def character(c: dict) -> dict:
    head = fbool(c.get("MainBBHasHead"))
    return {
        "name": c.get("Name", ""),
        "health": fnum(c.get("MaxHealth"), 100),
        "regen": fnum(c.get("HealthRegenPerSec")),
        "regenDelay": fnum(c.get("HealthRegenDelay")),
        "shape": c.get("MainBBType", "Cylindrical"),  # Cylindrical | Spheroid | Cuboid
        "radius": fnum(c.get("MainBBRadius"), 55),
        "height": fnum(c.get("MainBBHeight"), 230),
        "head": head,
        "headRadius": fnum(c.get("MainBBHeadRadius"), 45) if head else 0,
        "headOffset": fnum(c.get("MainBBHeadOffset")) if head else 0,
        "speed": fnum(c.get("MaxSpeed")),
        "accel": fnum(c.get("Acceleration")),
        "airAccel": fnum(c.get("AirAcceleration")),
        "airControl": fnum(c.get("AirControl")),
        "friction": fnum(c.get("Friction")),
        "braking": fnum(c.get("BrakingDeceleration"), 2048),
        "gravity": fnum(c.get("Gravity")),
        "jump": fnum(c.get("JumpVelocity")),
        "strafeMult": fnum(c.get("StrafeSpeedMult"), 1),
        "backMult": fnum(c.get("BackSpeedMult"), 1),
        "respawn": [fnum(c.get("MinRespawnDelay")), fnum(c.get("MaxRespawnDelay"))],
        "spawnOffset": fnum(c.get("VerticalSpawnOffset")),
        "camera": vec(c.get("CameraOffset")),
        "invincible": fbool(c.get("InvincibleBots")),
        # where it may spawn: a random offset (Unreal axes, local to the spawn point:
        # X forward, Y right, Z up) and the blocking rules (radius around other bots,
        # cone of the player's view; inverted = required instead of forbidden)
        "spawnOffMin": vec(c.get("SpawnOffsetMin")),
        "spawnOffMax": vec(c.get("SpawnOffsetMax")),
        "blockRadius": fnum(c.get("BlockedSpawnRadius")),
        "blockFov": fnum(c.get("BlockSpawnFOV")),
        "blockDist": fnum(c.get("BlockSpawnDistance")),
        "blockInvert": fbool(c.get("InvertBlockedSpawn")),
        # a flyer that flies up on "jump" and down on "crouch" (its dodge alternates them)
        "flyUD": fbool(c.get("IsFlyer")) and fbool(c.get("IsFlyUpOnJumpAndCrouch")),
        "flyUp": fnum(c.get("FlightVelocityUp"), 800),
        "flyDown": fnum(c.get("FlightVelocityDown"), 800),
        "bodyColor": vec(c.get("EnemyBodyColor")),
        "headColor": vec(c.get("EnemyHeadColor")),
    }


def dodge(d: dict) -> dict:
    return {
        "name": d.get("Name", ""),
        "minDist": fnum(d.get("MinTargetDistance")),
        "maxDist": fnum(d.get("MaxTargetDistance"), 1e5),
        "lr": fbool(d.get("ToggleLeftRight")),
        "lrTime": [fnum(d.get("MinLRTimeChange"), 0.2), fnum(d.get("MaxLRTimeChange"), 0.5)],
        "fb": fbool(d.get("ToggleForwardBack")),
        "fbTime": [fnum(d.get("MinFBTimeChange"), 0.2), fnum(d.get("MaxFBTimeChange"), 0.5)],
        "jumpFreq": fnum(d.get("JumpFrequency")),
        "pause": [fnum(d.get("StrafeSwapMinPause")), fnum(d.get("StrafeSwapMaxPause"))],
        "leftMult": fnum(d.get("LeftStrafeTimeMult"), 1),
        "rightMult": fnum(d.get("RightStrafeTimeMult"), 1),
        "react": fbool(d.get("DamageReactionChangesDirection")),
        "reactIgnore": fnum(d.get("DamageReactionChanceToIgnore")),
        "reactDelay": [fnum(d.get("DamageReactionMinimumDelay")), fnum(d.get("DamageReactionMaximumDelay"))],
        "reactCooldown": fnum(d.get("DamageReactionCooldown"), 1),
        "reactThreshold": fnum(d.get("DamageReactionThreshold")),
        "mimic": d.get("TargetStrafeOverride", "Ignore") == "Mimic",
        # up/down for flyers: alternate "jump" and "crouch", each held this long, with a pause
        "ud": fbool(d.get("AlterateJumpCrouchInput")),
        "udTime": [fnum(d.get("ToggleUpDownMinTime"), 0.5), fnum(d.get("ToggleUpDownMaxTime"), 0.5)],
        "udPause": [fnum(d.get("UpDownSwapPauseMinTime")), fnum(d.get("UpDownSwapPauseMaxTime"))],
    }


def lifetime(char_raw: dict, abil: dict[str, dict], weapons: dict[str, dict], first_use: float = 0.0) -> float | None:
    """A bot that blows itself up (Self Destruct abilities): its life in seconds.

    The ability fires an explosive weapon that hurts its owner. The first shot
    goes off DelayBeforeShot after spawning, the next ones every
    max(TimeBetweenShots, ChargeTimer); a projectile explodes once armed
    (DelayAfterSpawn). The bot dies when the explosions add up to its health:
    "1wall6targets TE" 250ms = one 1-damage blast at 0.25 s; "Reflex Flick ... 600ms"
    = two 2-damage blasts against 3 health, the second at 0.6 + 0.01 s."""
    health = fnum(char_raw.get("MaxHealth"), 100)
    best = None
    for name in (char_raw.get("AbilityProfileNames") or "").split(";"):
        a = abil.get(strip_ext(name))
        if not a:
            continue
        w = weapons.get(a.get("WeaponProfile", ""))
        if not w or not fbool(w.get("Explosive")):
            continue
        dmg = fnum(w.get("DamageAtCenter")) * fnum(w.get("SelfDamageMultiplier"))
        if dmg <= 0:
            continue
        shots = max(1, math.ceil(health / dmg - 1e-9))
        if shots > 50:
            continue
        gap = max(fnum(w.get("TimeBetweenShots")), fnum(a.get("ChargeTimer")))
        arm = fnum(w.get("DelayAfterSpawn")) if w.get("Type") == "Projectile" else 0.0
        t = fnum(w.get("DelayBeforeShot")) + (shots - 1) * gap + arm
        # the bot only uses the ability after AbilityUseTimer ("Fountain" bots fly 2.45 s first)
        t = max(t, first_use)
        best = t if best is None else min(best, t)
    return round(best, 3) if best is not None else None


def movement_ability(a: dict) -> dict:
    """A dash, jump, blink or launch (Movement Ability Profile), as the bot AI uses it."""
    mx = fnum(a.get("MaxCharges"), 1)
    return {
        "name": a.get("Name", ""),
        "charges": mx,
        "onSpawn": fnum(a.get("ChargesOnSpawn"), mx) if "ChargesOnSpawn" in a else mx,
        "recharge": fnum(a.get("ChargeTimer"), 1),
        "duration": fnum(a.get("AbilityDuration")),
        "noGravity": fbool(a.get("NegateGravityForDuration")),
        "main": fnum(a.get("MainVelocity")),
        "vertical": fbool(a.get("MainVelocityCanGoVertical")),
        "keys": fbool(a.get("MainVelocitySetToMovementKeys")),
        "up": fnum(a.get("UpVelocity")),
        "endFactor": fnum(a.get("EndVelocityFactor"), 1),
        "reuse": fnum(a.get("AIReuseTimer"), 1) + fnum(a.get("DelayAfterUse")),
        "minDist": fnum(a.get("AIMinTargDist")),
        "maxDist": fnum(a.get("AIMaxTargDist"), 1e6),
        "ground": fbool(a.get("AIUseOnGround")),
        "air": fbool(a.get("AIUseInAir")),
        "react": fbool(a.get("AIDamageReaction")),
        "reactIgnore": fnum(a.get("AIDamageReactionIgnoreChance")),
        "hp": fnum(a.get("HealthRestore")),
    }


def bot_profile(name: str, ctx: dict) -> dict | None:
    b = ctx["bots"].get(name)
    if not b:
        return None
    craw = ctx["chars"].get(b.get("CharacterProfile", ""))
    if not craw:
        return None
    names = [x for x in (b.get("DodgeProfileNames") or "").split(";") if x]
    weights = [fnum(x, 1) for x in (b.get("DodgeProfileWeights") or "").split(";") if x]
    dodges = []
    for i, n in enumerate(names):
        d = ctx["dodges"].get(n)
        if d:
            dodges.append({**dodge(d), "weight": weights[i] if i < len(weights) else 1.0})
    ch = character(craw)
    ch["life"] = lifetime(craw, ctx["abilities"], ctx["weapons"], fnum(b.get("AbilityUseTimer")))
    ch["moves"] = [
        movement_ability(ctx["moves"][strip_ext(n)])
        for n in (craw.get("AbilityProfileNames") or "").split(";")
        if strip_ext(n) in ctx["moves"]
    ]
    out = {
        "name": name,
        "char": ch,
        "dodges": [] if fbool(b.get("NoDodging")) else dodges,
        "dodgeChange": [fnum(b.get("DodgeProfileMinChangeTime"), 1), fnum(b.get("DodgeProfileMaxChangeTime"), 5)],
    }
    # a bot whose aim profiles are all "_" never turns to the player: it strafes along its
    # spawn rotation ("Floating Heads Timing"); one that aims faces the player (strafes orbit)
    aim = b.get("AimingProfileNames")
    if aim is not None and not any(x.strip() not in ("", "_") for x in aim.split(";")):
        out["aims"] = False
    return out


def reflex_geometry(m: dict, scale: float, player_team: int):
    """Reflex map: convex brushes (faces with color and material) and PlayerSpawn entities."""
    pl = "teamB" if player_team == 2 else "teamA"
    bl = "teamA" if pl == "teamB" else "teamB"
    sp_player: list[list[float]] = []
    sp_bot: list[list[float]] = []
    shared = 0
    total = 0
    for e in m["entities"]:
        if e.get("type") != "PlayerSpawn":
            continue
        pos = [r3(float(x) * scale) for x in e.get("position", ["0", "0", "0"])]
        ang = e.get("angles")
        yaw = float(ang[0]) if isinstance(ang, list) else 0.0
        a = e.get("teamA", "1") != "0"
        b = e.get("teamB", "1") != "0"
        on = {"teamA": a, "teamB": b}
        total += 1
        shared += a and b
        if on[pl]:
            sp_player.append(pos + [yaw])
        if on[bl]:
            sp_bot.append(pos + [yaw])
    if total > 1 and shared == total:
        # every spawn serves both teams: the player takes the first one (the only
        # one facing the wall in the "Horizontalish" maps), the bots the rest
        sp_player, sp_bot = sp_player[:1], sp_bot[1:]

    brushes = []
    for br in m["brushes"]:
        if not br["v"] or not br["f"]:
            continue
        faces = []
        solid_shot = False
        for f in br["f"]:
            hidden = any(k in f["m"] for k in HIDDEN)
            if not any(k in f["m"] for k in SHOT_THROUGH):
                solid_shot = True
            if len(f["i"]) < 3:
                continue
            # last item: RGB color, -1 = theme color, -2 = never drawn (clip)
            faces.append(f["i"] + [-2 if hidden else (f["c"] & 0xFFFFFF if f["c"] >> 24 else -1)])
        brushes.append({"v": [[r3(c * scale) for c in v] for v in br["v"]], "f": faces, "s": 1 if solid_shot else 0})
    return brushes, sp_player, sp_bot


def ue_rotation(roll: float, pitch: float, yaw: float):
    """Unreal's FRotationMatrix (degrees): the X, Y and Z axes of the rotated frame."""
    sr, cr = math.sin(math.radians(roll)), math.cos(math.radians(roll))
    sp, cp = math.sin(math.radians(pitch)), math.cos(math.radians(pitch))
    sy, cy = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
    return (
        (cp * cy, cp * sy, sp),
        (sr * sp * cy - cr * sy, sr * sp * sy + cr * cy, -sr * cp),
        (-(cr * sp * cy + sr * sy), cy * sr - cr * sp * sy, cr * cp),
    )


# corners of the unit cube indexed a*4 + b*2 + c (a: X, b: Y, c: Z)
CUBE_FACES = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]


def json_geometry(m: dict, scale: float, player_team: int, bot_team: int):
    """KovaaK's newer map format (JSON): Cube/Ramp brushes placed by location,
    rotation (roll, pitch, yaw) and scale, pivot at the corner, 100 units per
    side; SpawnPoint objects with a TeamMask. Unreal is Z-up with X forward:
    the output uses the Reflex frame (x right, y up, z forward)."""

    def vec3(sv) -> list[float]:
        p = [float(x) for x in str(sv).split(",")[:3]]
        return p + [0.0] * (3 - len(p))

    def to_frame(p) -> list[float]:  # Unreal (X fwd, Y right, Z up) -> (x right, y up, z fwd), scaled
        return [r3(p[1] * scale), r3(p[2] * scale), r3(p[0] * scale)]

    brushes = []
    sp_player: list[list[float]] = []
    sp_bot: list[list[float]] = []
    pbit = 1 << max(0, player_team - 1)
    bbit = (1 << max(0, bot_team - 1)) if bot_team else (0xFF & ~pbit)
    for o in m.get("objects", []):
        loc = vec3(o.get("location", "0,0,0"))
        rot = vec3(o.get("rotation", "0,0,0"))
        if o.get("name") in ("SpawnPoint", "SpawnVolume"):
            props = {p.get("name"): p.get("value") for p in o.get("properties", [])}
            mask = int(props.get("TeamMask", 3) or 3)
            spawn = to_frame(loc) + [rot[2]]
            extra: dict = {}
            only = [x.strip() for x in str(props.get("PermittedCharacterProfiles") or "").split(";") if x.strip()]
            if only:
                extra["only"] = [strip_ext(x) for x in only]
            if o["name"] == "SpawnVolume":
                # a box (like a Cube brush: corner pivot, 100 units per side): spawn anywhere inside
                sc = vec3(o.get("scale", "1,1,1"))
                ax = ue_rotation(*rot)
                pts = []
                for a in (0, 1):
                    for b in (0, 1):
                        for c in (0, 1):
                            v = [a * 100 * sc[0], b * 100 * sc[1], c * 100 * sc[2]]
                            w = [ax[0][i] * v[0] + ax[1][i] * v[1] + ax[2][i] * v[2] for i in range(3)]
                            pts.append(to_frame([loc[0] + w[0], loc[1] + w[1], loc[2] + w[2]]))
                extra["box"] = [[min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]]
            if extra:
                spawn = spawn + [extra]
            if mask & pbit and o["name"] == "SpawnPoint":
                sp_player.append(spawn[:4])
            if mask & bbit:
                sp_bot.append(spawn)
            continue
        if o.get("type") != "brush":
            continue
        sc = vec3(o.get("scale", "1,1,1"))
        ax = ue_rotation(*rot)

        def place(v, ax=ax, loc=loc):
            w = [ax[0][i] * v[0] + ax[1][i] * v[1] + ax[2][i] * v[2] for i in range(3)]
            return to_frame([loc[0] + w[0], loc[1] + w[1], loc[2] + w[2]])

        name = o.get("name", "Default")
        hidden = name in ("Clip", "WeaponClip", "Trigger")
        shots = name not in ("Clip", "DefaultNoCollision", "Trigger")
        collide = name not in ("DefaultNoCollision", "WeaponClip", "Trigger")
        color = -2 if hidden else -1
        mesh = o.get("mesh", "Cube")
        if o.get("procedural"):
            # explicit triangles, in a unit where the cube spans [0, k] (k = 100 / MapScale)
            verts = [vec3(v["location"]) for sec in o["procedural"] for v in sec["vertices"]]
            k = max((abs(c) for v in verts for c in v), default=1) or 1
            f = 100.0 / k
            vs = [place([v[0] * f * sc[0], v[1] * f * sc[1], v[2] * f * sc[2]]) for v in verts]
            faces = []
            base = 0
            for sec in o["procedural"]:
                idx = sec["indices"]
                for i in range(0, len(idx) - 2, 3):
                    faces.append([base + idx[i], base + idx[i + 1], base + idx[i + 2], color])
                base += len(sec["vertices"])
            brushes.append({"v": vs, "f": faces, "s": 1 if shots else 0, "nc": 0 if collide else 1, "tri": 1})
            continue
        corners = [[a * 100 * sc[0], b * 100 * sc[1], c * 100 * sc[2]] for a in (0, 1) for b in (0, 1) for c in (0, 1)]
        if mesh == "Ramp":
            # a wedge: the top edge on the far X side (approximation of the editor's ramp)
            corners = [[x, y, z if x > 0 else 0.0] for x, y, z in corners]
        vs = [place(c) for c in corners]
        brushes.append({"v": vs, "f": [fc + [color] for fc in CUBE_FACES], "s": 1 if shots else 0, "nc": 0 if collide else 1})
    # a point that serves both teams is the player's when the bots have other places to spawn
    mine = {tuple(p[:3]) for p in sp_player}
    others = [p for p in sp_bot if tuple(p[:3]) not in mine]
    if others:
        sp_bot = others
    return brushes, sp_player, sp_bot


def compact(raw: dict, workshop_id: str) -> dict:
    h = raw["header"]
    sec = raw["sections"]
    ctx = {
        "bots": by_name(sec, "Bot Profile"),
        "chars": by_name(sec, "Character Profile"),
        "dodges": by_name(sec, "Dodge Profile"),
        "weapons": by_name(sec, "Weapon Profile"),
        "abilities": by_name(sec, "Weapon Ability Profile"),
        "rotations": by_name(sec, "Bot Rotation Profile"),
        "moves": by_name(sec, "Movement Ability Profile"),
    }
    notes: list[str] = []

    # bots: one slot per AddedBots entry; a .rot slot cycles through its profiles
    added = [x for x in (h.get("AddedBots") or "").split(";") if x.strip()]
    lives = [int(fnum(x)) for x in (h.get("BotMaxLives") or "").split(";") if x != ""]
    teams = [int(fnum(x)) for x in (h.get("BotTeams") or "").split(";") if x != ""]
    profiles: dict[str, dict] = {}
    slots = []
    for i, entry in enumerate(added):
        name = strip_ext(entry)
        rot = ctx["rotations"].get(name) if entry.strip().lower().endswith(".rot") else None
        names = [strip_ext(x) for x in (rot.get("ProfileNames") or "").split(";") if x] if rot else [name]
        ok = []
        for n in names:
            if n not in profiles:
                p = bot_profile(n, ctx)
                if p:
                    profiles[n] = p
            if n in profiles:
                ok.append(n)
        if not ok:
            notes.append(f"bot {entry}: profile not found")
            continue
        slots.append({
            "profiles": ok,
            "random": fbool(rot.get("Randomized")) if rot else False,
            "lives": lives[i] if i < len(lives) else 0,
            "team": teams[i] if i < len(teams) else 0,
        })

    player_char_raw = ctx["chars"].get(h.get("PlayerProfile", "")) or ctx["chars"].get(
        (h.get("PlayerCharacters") or "").split(";")[0], {}
    )
    pc = character(player_char_raw) if player_char_raw else None
    pw = None
    if player_char_raw:
        for wn in (player_char_raw.get("WeaponProfileNames") or "").split(";"):
            if wn and wn in ctx["weapons"]:
                pw = weapon(ctx["weapons"][wn])
                break
    if not pw:
        notes.append("player weapon not found: default hitscan")
        pw = {"name": "default", "type": "Hitscan", "auto": False, "category": "SemiAuto", "shots": 1, "damage": 100,
              "between": 0.1, "delay": 0, "pierces": False, "headshot": False, "headMult": 1, "speed": 0,
              "gravity": 1, "projRadius": 1, "explosive": False, "selfDamage": 0, "range": 1e6}

    scale = fnum(h.get("MapScale"), 1) or 1
    player_team = int(fnum(h.get("PlayerTeam"), 1))
    bot_team = next((t for t in teams if t), 0)
    if raw["map"].get("kind") == "json":
        brushes, sp_player, sp_bot = json_geometry(raw["map"], scale, player_team, bot_team)
    else:
        brushes, sp_player, sp_bot = reflex_geometry(raw["map"], scale, player_team)
    if not sp_player:
        notes.append("no player spawn: using the first spawn")
        sp_player = (sp_bot or [[0, 0, 0, 0]])[:1]
    if not sp_bot:
        sp_bot = sp_player

    return {
        "format": FORMAT,
        "id": workshop_id,
        "name": h.get("Name", ""),
        "description": h.get("Description", ""),
        "authors": h.get("AuthorsTag", ""),
        "timelimit": fnum(h.get("Timelimit"), 60),
        "timescale": fnum(h.get("Timescale"), 1) or 1,
        "score": {
            "perKill": fnum(h.get("ScorePerKill")),
            "perDamage": fnum(h.get("ScorePerDamage")),
            "perTime": fnum(h.get("ScorePerTime")),
            "multAccuracy": fbool(h.get("ScoreMultAccuracy")),
            "multDamageEff": fbool(h.get("ScoreMultDamageEfficiency")),
            "multKillEff": fbool(h.get("ScoreMultKillEfficiency")),
            "toWin": fnum(h.get("ScoreToWin")),
            "perHit": fnum(h.get("ScorePerHit")),
            "lossPerMiss": fnum(h.get("ScoreLossPerMiss")),
            "lossPerReload": fnum(h.get("ScoreLossPerReload")),
            "lossPerDamageTaken": fnum(h.get("ScoreLossPerDamageTaken")),
            # the player's own movement (Lakaim has none): distance walked and the strafe bonus (MBS)
            "perDistance": fnum(h.get("ScorePerDistance")),
            "maxDistance": fnum(h.get("MaxDistanceTraveledScore")),
            "mbs": fbool(h.get("MBSEnable")),
            "maxMbs": fnum(h.get("MaxMBSScore")),
        },
        # seconds added to the timer by each kill
        "timeRefill": fnum(h.get("TimeRefilledByKill")),
        "invincibleBots": fbool(h.get("InvincibleBots")),
        "player": {"char": pc, "weapon": pw},
        "profiles": profiles,
        "slots": slots,
        "map": {"scale": scale, "brushes": brushes, "playerSpawns": sp_player, "botSpawns": sp_bot},
        "notes": notes,
    }


# ------------------------------------------------------------------ summary


def summary(c: dict) -> dict:
    """What the Maps tab shows without loading the whole map: count, size, motion, interaction."""
    import math

    ps = c["map"]["playerSpawns"][0]
    pc = c["player"]["char"] or {}
    eye = [ps[0], ps[1] + eye_height(pc), ps[2]]
    first = [c["profiles"][s["profiles"][0]] for s in c["slots"]]
    # what gets shot: the body, or the head when the body is a sliver (head-only bots)
    def hit_radius(p: dict) -> float:
        ch = p["char"]
        return max(ch["radius"], ch["headRadius"]) if ch["head"] else ch["radius"]

    sp = c["map"]["botSpawns"]
    # mean distance from the eye to the bot spawns -> typical angular radius
    def where(p: list) -> list[float]:
        # a spawn volume counts by its center; the bot's center sits half its height up,
        # plus its spawn offset (Unreal Z = up)
        box = p[4].get("box") if len(p) > 4 and isinstance(p[4], dict) else None
        x, y, z = ([(box[0][i] + box[1][i]) / 2 for i in range(3)] if box else p[:3])
        ch = first[0]["char"] if first else {}
        off = [(a + b) / 2 for a, b in zip(ch.get("spawnOffMin", [0, 0, 0]), ch.get("spawnOffMax", [0, 0, 0]))]
        return [x, y + ch.get("height", 0) / 2 + ch.get("spawnOffset", 0) + off[2], z]

    dists = [math.dist(eye, where(p)) for p in sp[:400]]
    dist = sum(dists) / len(dists) if dists else 1000
    # the biggest target among the slots (some maps add an invisible helper bot)
    radius = max((hit_radius(p) for p in first), default=50)
    w = c["player"]["weapon"]
    killable = not c["invincibleBots"] and not all(p["char"]["invincible"] for p in first)
    one_shot = killable and all(p["char"]["health"] <= w["damage"] * w["shots"] for p in first)
    # seconds of continuous fire to kill one bot (a long one is tracking, scored by damage)
    dps = w["damage"] * w["shots"] / max(w["between"], 1e-3)
    ttk = max(p["char"]["health"] for p in first) / dps if first and dps > 0 else 0
    if w["auto"] and w["between"] <= 0.12:
        if one_shot:
            interaction = "click"
        elif killable and ttk <= 4:
            interaction = "hold-kill"
        else:
            interaction = "track"
    else:
        interaction = "click"
    moving = any(p["char"]["speed"] > 0 and p["dodges"] for p in first)
    speed_deg = 0.0
    if moving:
        sp_u = max(p["char"]["speed"] * p["char"]["strafeMult"] for p in first)
        speed_deg = math.degrees(sp_u / max(dist, 1))
    return {
        "workshop_id": c["id"],
        "targets": len(c["slots"]),
        "radius_deg": round(math.degrees(math.atan2(radius, max(dist, 1))), 3),
        "distance": round(dist),
        "interaction": interaction,
        "moving": moving,
        "speed_deg": round(speed_deg, 1),
        "timelimit": c["timelimit"],
        "weapon": w["name"],
        "projectile": w["type"] == "Projectile",
        "player_moves": bool(pc.get("speed")),
        "notes": c["notes"],
    }


def eye_height(pc: dict) -> float:
    """Camera height above the spawn point (the floor): capsule center + eye + CameraOffset."""
    h = pc.get("height", 230) if pc else 230
    return h / 2 + min(64.0, h * 0.4) + (pc.get("camera", [0, 0, 0])[2] if pc else 0)


def read_sce(path: Path) -> str:
    """A .sce as text: UTF-8 usually, UTF-16 when it starts with a BOM ("VT Miniphase Valorant")."""
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    return raw.decode("utf-8", errors="replace")


# --------------------------------------------------------------------- ids


def workshop_ids(cache_bin: Path, names: list[str]) -> dict[str, int]:
    """Name -> Workshop id, from the game's public scenario cache (SteamScenarioCache_Public.bin).

    Each record has the id (u64) 18 bytes before the name, which is stored as
    a u32 length (with the NUL) followed by the UTF-8 bytes."""
    data = cache_bin.read_bytes()
    out: dict[str, int] = {}
    for n in names:
        # the KovaaK's name and the Workshop title can differ in their edge spaces
        # ("VT SmallFlicks Valorant " vs "...Valorant"; "Midrange ..." vs " Midrange ...")
        for variant in dict.fromkeys([n, n.strip(), " " + n.strip()]):
            b = variant.encode("utf-8") + b"\0"
            pat = struct.pack("<I", len(b)) + b
            for m in re.finditer(re.escape(pat), data):
                p = m.start()
                i = struct.unpack("<Q", data[p - 18 : p - 10])[0]
                if 10**8 < i < 10**10:
                    out[n] = i
                    break
            if n in out:
                break
    return out


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[0] == "ids":
        maps = json.loads(MAPS.read_text(encoding="utf-8"))["maps"]
        ids = workshop_ids(Path(argv[1]), [m["name"] for m in maps])
        IDS.write_text(json.dumps(ids, ensure_ascii=False, indent=0), encoding="utf-8")
        script = IDS.with_name("steamcmd_download.txt")
        script.write_text("".join(f"workshop_download_item 824270 {i}\n" for i in sorted(set(ids.values()))) + "quit\n")
        print(f"{len(ids)} of {len(maps)} maps have a Workshop id -> {IDS.name}, {script.name}")
        return 0
    if len(argv) >= 2 and argv[0] == "build":
        root = Path(argv[1])
        ids = json.loads(IDS.read_text(encoding="utf-8"))
        maps = json.loads(MAPS.read_text(encoding="utf-8"))["maps"]
        OUT.mkdir(parents=True, exist_ok=True)
        index: dict[str, dict] = {}
        missing = []
        for m in maps:
            wid = ids.get(m["name"])
            files = list((root / str(wid)).glob("*.sce")) if wid else []
            if not files:
                missing.append(m["name"])
                continue
            c = compact(parse(read_sce(files[0])), str(wid))
            raw = json.dumps(c, separators=(",", ":")).encode("utf-8")
            (OUT / f"{wid}.json.gz").write_bytes(gzip.compress(raw, 9, mtime=0))
            index[m["id"]] = summary(c)
        (OUT / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=0), encoding="utf-8")
        print(f"{len(index)} maps compacted, {len(missing)} without a .sce")
        for n in missing[:40]:
            print("  missing:", n.encode("ascii", "backslashreplace").decode())
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
