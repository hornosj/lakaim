"""Scenes: drills with humanoid bots, walls and scenery, built for the player.

A block (composer.py) puts spheres on a flat wall. A SCENE puts Valorant-like agents
(head, torso, legs) in a small 3D layout: an opening between two walls they wide-swing
across, a wall edge they jiggle-peek from, windows at several heights, crates they hide
behind, pillars that cut the line of sight, platforms at different heights, a deathmatch
arena. It compiles to the compact `.sce` format the browser already simulates for the
KovaaK's maps (web/src/trainer/sce.ts, ADR 0014): convex brushes, bot profiles with
dodge (strafe) patterns, slots with respawn, the player's weapon and the scoring.

Division of labour (as in the composer, ADR 0016):
- the generator agent DESCRIBES the scene in a closed vocabulary (`layout`, `model`,
  `behavior`, `bots`, `scoring`, ...), so it can invent combinations nobody wrote;
- this module COMPUTES the geometry and the numbers from the player's match (the duel
  distance from the head's angular size, the enemies' strafe speed and rhythm, the
  reaction) and the player's level, and VALIDATES the description: an impossible or
  unplayable scene is refused with the reason, so the agent can fix it.

Units are centimetres (Unreal units, like Valorant and the .sce maps); y is up and the
player stands at the origin looking along +z, with +x to their right.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field

# ---------------------------------------------------------------- the reference agent
# Valorant-like proportions (docs/research/valorant-reference.md). The hitbox is what the
# engine traces: a head sphere on top of a body cylinder whose lower part is the legs.

AGENT_BODY_H = 152.0  # feet to the base of the neck
AGENT_RADIUS = 24.0  # torso half-width (ValTrainer's hitbox cylinder is wider: 34)
AGENT_HEAD_R = 13.0  # a 26 cm head (estimates: 25-28 cm)
AGENT_HEAD_OFF = 0.0
AGENT_CROUCH_H = 102.0  # the head drops ~50 cm (ValTrainer: eye 1.65 m -> 1.15 m)
AGENT_HEAD_Y = AGENT_BODY_H + AGENT_HEAD_R + AGENT_HEAD_OFF  # head centre above the feet: 165 cm
PLAYER_H = 180.0  # the player's capsule: eye = 180/2 + 64 + 11 = 165 cm, an agent's head height
PLAYER_CAMERA_Z = 11.0
EYE_Y = PLAYER_H / 2 + min(64.0, PLAYER_H * 0.4) + PLAYER_CAMERA_Z

HEAD_BOX_RATIO = 0.6  # the outline box's head vs the hitbox's (see SceneCtx.distance)
RUN = 540.0  # cm/s, running with a rifle (6.75 m/s with the knife)
WALK = 300.0  # not published by Riot: an estimate
ACCEL = 5000.0  # cm/s²: full speed in ~0.11 s (not published)
BRAKE = 7000.0  # counter-strafe: accurate (≤ 27.5% speed) in ~0.055 s, as a Riot dev said

# Valorant-like rifle: 40 body, ×4 head (one tap through full armour), ×0.85 legs
RIFLE = {"damage": 40.0, "head": 4.0, "legs": 0.85, "between": 0.1}
AGENT_HP = 150.0  # 100 health + 50 armour

# ---------------------------------------------------------------- vocabulary

LAYOUTS: dict[str, str] = {
    "open": "flat ground and a backdrop: the bots stand or move in the open at the duel distance",
    "doorway": "two walls with an opening between them: the bots are behind the walls and only seen through the gap",
    "cover_edge": "one wall covering the left or right half: the bots come out from its edge",
    "windows": "a tall wall with 3-5 windows at different heights: heads show up in the windows",
    "boxes": "crates about waist-to-shoulder high: the bots hide behind them, the head shows above, they strafe out",
    "pillars": "a row of pillars in front of the bots' lane: the line of sight is cut every few metres",
    "heights": "platforms at 0, 1.5, 3 and 4.5 m: the bots stand at different heights",
    "arena": "a deathmatch-like yard with a few crates: bots spread over near and far",
    "corridor": "a long hallway: the bots stand at different depths, so the head size changes a lot (a distance ladder)",
}
MODELS: dict[str, str] = {
    "agent": "a Valorant-like humanoid (head, torso, legs); headshots one-tap, body takes 4 hits",
    "head": "a floating head at head height, nothing else to hit",
    "ball": "a sphere (Pokeball-style), big and easy to hit: the challenge is speed",
}
BEHAVIORS: dict[str, str] = {
    "still": "holds still",
    "adad": "strafes left and right (A-D-A-D) at the enemies' speed and rhythm",
    "wide_swing": "runs out from cover across the gap, stops for a moment, goes back",
    "run_through": "runs across the whole gap without stopping",
    "jiggle": "short, fast peeks out of cover and back (jiggle peek)",
    "crouch_spam": "strafes and crouches at random: the head drops",
    "strafe_jump": "strafes and jumps: the head goes up and down",
    "bounce": "hops around fast and changes direction (Pokeball Frenzy)",
    "approach": "walks toward and away from you while strafing",
}
LAYOUTS_PT = {
    "open": "chão aberto e um fundo", "doorway": "duas paredes com uma abertura: só dá para ver pelo vão",
    "cover_edge": "uma parede cobrindo um lado: eles saem pela quina", "windows": "uma parede alta com janelas em alturas diferentes",
    "boxes": "caixas na altura do peito: a cabeça aparece por cima", "pillars": "uma fileira de pilastras cortando a visão",
    "heights": "plataformas de 0 a 4,5 m", "arena": "um pátio de deathmatch com caixas, perto e longe",
    "corridor": "um corredor comprido: cabeças de perto a longe",
}
MODELS_PT = {"agent": "agente", "head": "cabeça", "ball": "bola"}
BEHAVIORS_PT = {
    "still": "parado", "adad": "em ADAD na velocidade dos seus inimigos", "wide_swing": "faz wide swing: sai, para e volta",
    "run_through": "atravessa o vão correndo", "jiggle": "faz jiggle peek", "crouch_spam": "faz strafe e agacha",
    "strafe_jump": "faz strafe e pula", "bounce": "quica rápido e muda de direção", "approach": "vem e vai fazendo strafe",
}
# which behaviors make sense in which layouts (the rest is refused with the reason)
NEEDS_COVER = {"wide_swing", "run_through", "jiggle"}
COVER_LAYOUTS = {"doorway", "cover_edge", "pillars", "boxes"}

# what a scene trains: union over its parts (in lakaim.techniques ids)
TRAINS_BEHAVIOR = {
    "still": ("braking", "micro", "placement"),
    "adad": ("strafe_follow", "shot_timing"),
    "wide_swing": ("reaction", "strafe_follow", "commit", "shot_timing"),
    "run_through": ("reaction", "strafe_follow", "smooth_tracking"),
    "jiggle": ("reaction", "shot_timing", "placement"),
    "crouch_spam": ("vertical", "strafe_follow", "shot_timing"),
    "strafe_jump": ("vertical", "strafe_follow"),
    "bounce": ("reaction", "commit", "switching", "flick_start"),
    "approach": ("strafe_follow", "placement", "vertical"),
}
TRAINS_LAYOUT = {
    "open": (),
    "doorway": ("placement", "reaction"),
    "cover_edge": ("placement", "reaction"),
    "windows": ("vertical", "placement", "flick_start"),
    "boxes": ("placement", "vertical", "micro"),
    "pillars": ("smooth_tracking", "reaction"),
    "heights": ("vertical", "flick_start", "arm_control"),
    "arena": ("switching", "placement", "arm_control"),
    "corridor": ("micro", "braking", "placement"),
}
TRAINS_MODEL = {"agent": (), "head": ("micro", "vertical"), "ball": ("switching", "commit", "arm_control")}


class SceneError(ValueError):
    pass


@dataclass(frozen=True)
class SceneCtx:
    """What a scene needs from the match and the player (composer.Ctx + the level)."""

    head_r: float = 0.3  # median head angular radius (°)
    strafe_speed: float = 10.0  # median enemy angular speed (°/s)
    switch_ms: float = 900.0  # enemies' side switches
    reaction_ms: float = 250.0
    flick_deg: float = 5.0
    offsets: list = field(default_factory=list)
    level: float = 0.5  # 0 = beginner, 1 = elite (lakaim.skill)

    @property
    def distance(self) -> float:
        """The typical duel distance (cm), from the head's angular size in the match.

        The recorder's head comes from the outline box and reads about half of the
        hitbox (median 0.18° on 2026-11-29, where a 26 cm head at 20 m is 0.36°), hence
        HEAD_BOX_RATIO; and a deathmatch duel rarely goes past 25 m. Provisional."""
        d = HEAD_BOX_RATIO * AGENT_HEAD_R / math.tan(math.radians(max(self.head_r, 0.05)))
        return float(min(2500.0, max(600.0, d)))


def trains(scene: dict) -> tuple[str, ...]:
    out: list[str] = []
    parts = [TRAINS_BEHAVIOR.get(scene.get("behavior", ""), ()), TRAINS_LAYOUT.get(scene.get("layout", ""), ()),
             TRAINS_MODEL.get(scene.get("model", ""), ())]
    if int(scene.get("bots") or 1) >= 3:
        parts.append(("switching",))
    if scene.get("lifetime_ms"):
        parts.append(("reaction", "commit"))
    if scene.get("scoring") == "accuracy":
        parts.append(("shot_timing", "braking"))
    if scene.get("headshot_only"):
        parts.append(("micro", "vertical"))
    if scene.get("interaction") == "track":
        parts.append(("smooth_tracking", "strafe_follow", "grip"))
    for p in parts:
        for t in p:
            if t not in out:
                out.append(t)
    return tuple(out)


def is_transfer(scene: dict) -> bool:
    """A scene with agents brings it back to the game (it may close a drill)."""
    return scene.get("model", "agent") == "agent" and scene.get("interaction", "click") == "click"


def signature(scene: dict) -> str:
    return f"scene:{scene.get('layout')}/{scene.get('behavior')}/{scene.get('model', 'agent')}"


# ---------------------------------------------------------------- brushes


def box(x0, x1, y0, y1, z0, z1, *, color: int = -1, shots: bool = True, collide: bool = True, hidden_bottom=True,
        top_only: bool = False) -> dict:
    """An axis-aligned box brush (vertex i = x-bit·4 + y-bit·2 + z-bit)."""
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    z0, z1 = sorted((z0, z1))
    v = [[round(x, 1), round(y, 1), round(z, 1)] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    side = -2 if top_only else color  # a floor tile: only its top is ever seen
    faces = [[0, 1, 3, 2, side], [4, 5, 7, 6, side], [0, 1, 5, 4, -2 if hidden_bottom or top_only else color],
             [2, 3, 7, 6, color], [0, 2, 6, 4, side], [1, 3, 7, 5, side]]
    b = {"v": v, "f": faces, "s": 1 if shots else 0}
    if not collide:
        b["nc"] = 1
    return b


def wall(x0, x1, y0, y1, z, thick=30.0, piece=220.0, **kw) -> list[dict]:
    """A wall facing the player, cut into pieces so the painter sorts it well against bots."""
    out = []
    n = max(1, math.ceil(abs(x1 - x0) / piece))
    for i in range(n):
        a = x0 + (x1 - x0) * i / n
        b = x0 + (x1 - x0) * (i + 1) / n
        out.append(box(a, b, y0, y1, z, z + thick, **kw))
    return out


def floor_and_backdrop(depth: float, half_w: float) -> list[dict]:
    out = []
    # the floor in tiles (no tile in front of the player is ever above a bot)
    step = 400.0
    z = -200.0
    while z < depth + 400:
        out.append(box(-half_w, half_w, -20, 0, z, z + step, top_only=True))
        z += step
    out += wall(-half_w, half_w, 0, 900, depth + 400, piece=600)  # backdrop
    out += [box(-half_w - 30, -half_w, 0, 900, -200, depth + 430), box(half_w, half_w + 30, 0, 900, -200, depth + 430)]
    return out


# ---------------------------------------------------------------- profiles


def _char(name: str, *, shape: str, radius: float, height: float, head_r: float, head_off: float, health: float,
          speed: float, gravity: float = 1.0, jump: float = 0.0, respawn=(0.25, 0.7), life: float | None = None,
          crouch: float | None = None) -> dict:
    c = {
        "name": name, "health": health, "regen": 0.0, "regenDelay": 0.0, "shape": shape, "radius": radius,
        "height": height, "head": head_r > 0, "headRadius": head_r, "headOffset": head_off, "speed": speed,
        "accel": ACCEL, "airAccel": 1000.0, "airControl": 0.2, "friction": 8.0, "braking": BRAKE, "gravity": gravity,
        "jump": jump, "strafeMult": 1.0, "backMult": 1.0, "respawn": list(respawn), "spawnOffset": 0.0,
        "camera": [0.0, 0.0, 0.0], "invincible": False, "bodyColor": [255.0, 60.0, 60.0],
        "headColor": [255.0, 255.0, 255.0], "life": life,
    }
    if crouch:
        c["crouchHeight"] = crouch
    return c


def _dodge(*, lr_time=(0.4, 0.9), pause=(0.0, 0.0), jump=0.0, fb=False, fb_time=(0.6, 1.4), first_dir: int = 0,
           crouch=0.0, alternate=True) -> dict:
    d = {"name": "lakaim", "weight": 1.0, "minDist": 0.0, "maxDist": 1e6, "lr": alternate,
         "lrTime": [round(lr_time[0], 3), round(lr_time[1], 3)], "fb": fb, "fbTime": list(fb_time), "jumpFreq": jump,
         "pause": [round(pause[0], 3), round(pause[1], 3)], "leftMult": 1.0, "rightMult": 1.0, "react": False,
         "reactIgnore": 1.0, "reactDelay": [0.2, 0.3], "reactCooldown": 1.0, "reactThreshold": 0.0, "mimic": False}
    if first_dir:
        d["firstDir"] = first_dir
    if crouch:
        d["crouchFreq"] = crouch
    return d


def _profile(name: str, char: dict, dodge: dict | None) -> dict:
    return {"name": name, "char": char, "dodges": [dodge] if dodge else [], "dodgeChange": [9999.0, 9999.0]}


# ---------------------------------------------------------------- compile


@dataclass
class Built:
    sce: dict
    meta: dict  # the PhaseSpec fields the analysis reads (interaction, radiusDeg, targets, motion, box)
    rules: str  # one line for the player


def _num(scene: dict, key: str, lo: float, hi: float, default: float) -> float:
    v = scene.get(key)
    if v is None:
        return default
    try:
        v = float(v)
    except (TypeError, ValueError) as e:
        raise SceneError(f"{key} must be a number") from e
    if not (lo <= v <= hi):
        raise SceneError(f"{key} must be between {lo} and {hi} (got {v})")
    return v


def check(scene: dict) -> list[str]:
    """What is wrong with a scene description (empty: it compiles)."""
    problems = []
    lay, mod, beh = scene.get("layout"), scene.get("model", "agent"), scene.get("behavior")
    if lay not in LAYOUTS:
        problems.append(f"layout must be one of {', '.join(LAYOUTS)}")
    if mod not in MODELS:
        problems.append(f"model must be one of {', '.join(MODELS)}")
    if beh not in BEHAVIORS:
        problems.append(f"behavior must be one of {', '.join(BEHAVIORS)}")
    if problems:
        return problems
    if beh in NEEDS_COVER and lay not in COVER_LAYOUTS:
        problems.append(f"{beh} needs cover to come out of: use layout {', '.join(sorted(COVER_LAYOUTS))}")
    if beh == "bounce" and mod != "ball":
        problems.append("bounce is for the ball model")
    if mod == "ball" and beh in ("crouch_spam", "wide_swing", "jiggle"):
        problems.append(f"a ball does not {beh}: use an agent")
    if mod == "head" and beh in ("crouch_spam", "strafe_jump", "bounce"):
        problems.append(f"a floating head does not {beh}: use an agent")
    if mod == "head" and lay in ("boxes", "heights"):
        problems.append(f"floating heads do not stand on {lay}: use an agent")
    if lay == "windows" and beh not in ("still", "adad", "jiggle", "crouch_spam"):
        problems.append("in windows the bots hold still, strafe a little, jiggle or crouch")
    if scene.get("interaction", "click") not in ("click", "track"):
        problems.append("interaction is click or track")
    if scene.get("interaction") == "track" and beh in ("still",):
        problems.append("tracking a bot that holds still trains nothing: give it a behavior that moves")
    if scene.get("scoring", "kills") not in ("kills", "accuracy"):
        problems.append("scoring is kills or accuracy")
    try:
        bots = int(scene.get("bots") or 1)
        if not (1 <= bots <= 6):
            problems.append("bots (at once) is 1 to 6")
        if scene.get("interaction") == "track" and bots > 2:
            problems.append("tracking: at most 2 bots at once")
        _num(scene, "distance_m", 4, 45, 10)
        _num(scene, "lifetime_ms", 400, 4000, 1000)
        _num(scene, "speed_scale", 0.5, 1.5, 1)
        _num(scene, "size_scale", 0.6, 2.5, 1)
    except SceneError as e:
        problems.append(str(e))
    return problems


def compile_scene(scene: dict, ctx: SceneCtx, duration_s: float = 30.0) -> Built:
    """The scene description -> (compact .sce map, phase metadata, a rule line)."""
    problems = check(scene)
    if problems:
        raise SceneError("; ".join(problems))
    lay, mod, beh = scene["layout"], scene.get("model", "agent"), scene["behavior"]
    n_bots = int(scene.get("bots") or 1)
    track = scene.get("interaction") == "track"
    # the distance: the duels' (from the head size), or the one the agent asked for
    d = _num(scene, "distance_m", 4, 45, 0) * 100 or ctx.distance
    lvl = min(1.0, max(0.0, ctx.level))
    # a beginner gets bigger, slower bots; an elite the real size and full speed
    size = _num(scene, "size_scale", 0.6, 2.5, 0) or (1.0 + 0.6 * (1 - lvl))
    sp_scale = _num(scene, "speed_scale", 0.5, 1.5, 0) or (0.75 + 0.35 * lvl)
    # the enemies' lateral speed in the match, at this distance (clamped to Valorant's run)
    enemy = min(RUN, max(200.0, d * math.radians(ctx.strafe_speed)))
    speed = {"wide_swing": RUN, "run_through": RUN, "jiggle": RUN, "bounce": 520.0, "approach": WALK}.get(beh, enemy)
    speed = min(RUN * 1.25, speed * sp_scale)
    if beh == "still":
        speed = 0.0
    switch_s = max(0.18, min(1.6, ctx.switch_ms / 1000.0))
    lifetime = scene.get("lifetime_ms")
    life = float(lifetime) / 1000.0 if lifetime else None

    # ----- the bot model
    if mod == "agent":
        ch = _char("Agent", shape="Humanoid", radius=AGENT_RADIUS * size, height=AGENT_BODY_H * size,
                   head_r=AGENT_HEAD_R * size, head_off=AGENT_HEAD_OFF * size, health=AGENT_HP, speed=speed,
                   jump=420.0 if beh == "strafe_jump" else 0.0, life=life,
                   crouch=AGENT_CROUCH_H * size if beh == "crouch_spam" else None)
        aim_r = AGENT_HEAD_R * size
    elif mod == "head":
        hr = AGENT_HEAD_R * size
        h = 4.0
        ch = _char("Head", shape="Cylindrical", radius=2.0, height=h, head_r=hr,
                   head_off=AGENT_HEAD_Y - h - 0.5 - hr, health=AGENT_HP, speed=speed, gravity=0.0, life=life)
        aim_r = hr
    else:  # ball
        br = 30.0 * size
        ch = _char("Ball", shape="Spheroid", radius=br, height=2 * br, head_r=0.0, head_off=0.0, health=AGENT_HP,
                   speed=speed, gravity=1.0 if beh == "bounce" else 0.0, jump=560.0 if beh == "bounce" else 0.0,
                   life=life, respawn=(0.0, 0.15))
        aim_r = br

    # ----- the movement
    lr = (max(0.15, 0.6 * switch_s), min(2.2, 1.4 * switch_s))
    dodge_for = {
        "still": None,
        "adad": _dodge(lr_time=lr),
        "crouch_spam": _dodge(lr_time=lr, crouch=0.45),
        "strafe_jump": _dodge(lr_time=lr, jump=0.35),
        "bounce": _dodge(lr_time=(0.2, 0.5), jump=0.6, alternate=False),
        "approach": _dodge(lr_time=lr, fb=True),
        "jiggle": _dodge(lr_time=(0.12, 0.26), pause=(0.0, 0.12)),
        "wide_swing": _dodge(lr_time=(0.35, 0.7), pause=(0.18, 0.5)),
        "run_through": _dodge(lr_time=(1.2, 2.0), alternate=False),
    }

    brushes: list[dict] = []
    spawns: list[list] = []  # [x, y, z, yaw, {only: [...]}]
    profiles: dict[str, dict] = {}
    names: list[str] = []
    half_ang = 0.0  # the widest yaw a bot can reach (°), for the analysis box
    # where this model's head is (cm above its feet): an agent grows with `size`, a floating
    # head always sits at the real head height (the windows and platforms follow it)
    head_y = AGENT_HEAD_Y * size if mod == "agent" else AGENT_HEAD_Y
    top_y = head_y  # the highest head (cm), for the box pitch

    def add_profile(name: str, dodge: dict | None, char: dict | None = None):
        profiles[name] = _profile(name, char or ch, dodge)
        names.append(name)

    def arc_point(ang_deg: float, dist: float, y: float = 0.0, only: list[str] | None = None):
        a = math.radians(ang_deg)
        p = [round(dist * math.sin(a), 1), round(y, 1), round(dist * math.cos(a), 1), 180.0]
        if only:
            p.append({"only": only})
        spawns.append(p)

    yaw_spread = max([abs(o[0]) for o in ctx.offsets] or [12.0])
    yaw_spread = min(30.0, max(10.0, yaw_spread))
    depth = d * 1.6

    if lay in ("open", "arena"):
        lo, hi = (0.6, 1.4) if lay == "arena" else (0.9, 1.1)
        spread = 38.0 if lay == "arena" or mod == "ball" else yaw_spread
        for i in range(25):
            arc_point(-spread + 2 * spread * i / 24, d * (lo + (hi - lo) * ((i * 7) % 5) / 4))
        half_ang = spread + 4
        if lay == "arena":
            for k, (ax, az) in enumerate([(-0.45, 0.8), (0.3, 0.95), (-0.15, 1.2), (0.5, 1.3), (0.05, 0.6)]):
                cx, cz = ax * d, az * d
                if k == 4:
                    cx += 0.3 * d  # keep the centre line clear
                brushes.append(box(cx - 60, cx + 60, 0, 110 + 40 * (k % 2), cz - 60, cz + 60))
        depth = d * (hi + 0.3)
        add_profile("Bot", dodge_for.get(beh, _dodge(lr_time=lr)))
    elif lay in ("doorway", "cover_edge", "pillars"):
        # the bots' lane is an arc at distance d (they strafe around the player); the
        # walls stand in front of it, straight, close enough to hide the whole body
        gap_deg = {"doorway": max(8.0, min(22.0, yaw_spread)), "cover_edge": 0.0, "pillars": 0.0}[lay]
        lane_half = max(20.0, gap_deg / 2 + 14.0)
        zw = d * math.cos(math.radians(lane_half)) - AGENT_RADIUS * size - 70
        wall_h = 280.0
        gx = zw * math.tan(math.radians(gap_deg / 2))
        side = 1 if (int(hashlib.sha1(json.dumps(scene, sort_keys=True).encode()).hexdigest(), 16) % 2) else -1
        x_far = zw * math.tan(math.radians(lane_half + 8))
        if lay == "doorway":
            brushes += wall(-x_far, -gx, 0, wall_h, zw) + wall(gx, x_far, 0, wall_h, zw)
            edges = [(-1, -gap_deg / 2), (1, gap_deg / 2)]  # (side, edge angle)
        elif lay == "cover_edge":
            # the wall covers one side up to the centre line; the bots come out from its edge
            if side < 0:
                brushes += wall(-x_far, 0.0, 0, wall_h, zw)
            else:
                brushes += wall(0.0, x_far, 0, wall_h, zw)
            edges = [(side, 0.0)]
        else:  # pillars: 60 cm wide, every ~2.4 m, the lane runs behind them
            n = int(2 * x_far // 240) + 1
            for i in range(n):
                px = -x_far + i * 240 + 90
                brushes.append(box(px - 30, px + 30, 0, wall_h, zw - 30, zw + 30))
            # running behind the pillars: from either end of the lane
            edges = [(-1, -(lane_half - 6)), (1, lane_half - 6)] if beh == "run_through" else []
        bw = math.degrees(math.atan2(AGENT_RADIUS * size + 25, d))  # body half-width in degrees, plus a margin
        if beh in ("wide_swing", "run_through", "jiggle") and edges:
            for s, edge in edges:
                tag = "L" if s < 0 else "R"
                # out of cover means toward the gap: from the left side that is +x
                out_dir = -s  # toward the gap (or away from the wall)
                if beh == "jiggle":
                    angs = [edge + s * (bw + 0.6)]
                    dodge = _dodge(lr_time=(0.12, 0.26), pause=(0.0, 0.12), first_dir=out_dir)
                elif beh == "wide_swing":
                    angs = [edge + s * (bw + k * 1.2) for k in range(1, 4)]
                    # the swing: out for ~0.35-0.7 s (2.4-4.7 m), a stop, then back
                    dodge = _dodge(lr_time=(0.35, 0.7), pause=(0.18, 0.5), first_dir=out_dir)
                else:
                    angs = [edge + s * (bw + k * 1.5) for k in range(1, 4)]
                    dodge = _dodge(lr_time=(6.0, 6.0), first_dir=out_dir, alternate=False)
                for a in angs:
                    arc_point(a, d, only=[f"Bot{tag}"])
                run_char = dict(ch)
                if beh == "run_through" and not life:
                    cross = 2 * d * math.tan(math.radians(lane_half)) / max(speed, 1)
                    run_char["life"] = round(cross, 2)
                elif beh in ("wide_swing", "jiggle") and not life:
                    run_char["life"] = 2.6 if beh == "wide_swing" else 3.2
                add_profile(f"Bot{tag}", dodge, run_char)
            half_ang = lane_half
        else:
            # strafing or standing behind pillars / at the edge: spread along the lane
            for i in range(15):
                a = -lane_half + 2 * lane_half * i / 14
                arc_point(a, d)
            add_profile("Bot", dodge_for.get(beh, _dodge(lr_time=lr)))
            half_ang = lane_half
        depth = d + 300
    elif lay == "windows":
        zw = d - 80
        n_win = 4
        span = zw * math.tan(math.radians(min(26.0, yaw_spread + 6)))
        xs = [-span + 2 * span * (i + 0.5) / n_win for i in range(n_win)]
        win_w, win_h = 110.0 * max(1.0, size * 0.8), 90.0 * max(1.0, size * 0.8)
        # window centres: one at head height, the others up a floor and in between
        cys = [head_y, head_y + 160, head_y + 320, head_y + 90]
        wall_h = max(cys) + win_h + 80
        x_lo, x_hi = -span - 260, span + 260
        cuts = sorted([x_lo, x_hi] + [x - win_w / 2 for x in xs] + [x + win_w / 2 for x in xs])
        for a, b in zip(cuts[:-1], cuts[1:]):
            inside = [i for i, x in enumerate(xs) if abs((a + b) / 2 - x) < win_w / 2]
            if not inside:
                brushes += wall(a, b, 0, wall_h, zw)
            else:
                cy = cys[inside[0]]
                brushes += wall(a, b, 0, cy - win_h / 2, zw) + wall(a, b, cy + win_h / 2, wall_h, zw)
        for i, (x, cy) in enumerate(zip(xs, cys)):
            plat = max(0.0, cy - head_y)
            if plat > 0:
                brushes.append(box(x - 150, x + 150, 0, plat, zw + 40, zw + 260))
            spawns.append([round(x, 1), round(plat, 1), round(zw + 110, 1), 180.0])
        half_ang = math.degrees(math.atan2(span + win_w, zw)) + 2
        top_y = max(cys) + 20
        win_dodge = {"still": None, "adad": _dodge(lr_time=(0.12, 0.3)), "jiggle": _dodge(lr_time=(0.1, 0.2)),
                     "crouch_spam": _dodge(lr_time=(0.12, 0.3), crouch=0.5)}[beh]
        wch = dict(ch)
        if not life:
            wch["life"] = round(max(0.6, min(2.0, 3.2 * ctx.reaction_ms / 1000 * (1.6 - 0.6 * lvl))), 2)
        add_profile("Bot", win_dodge, wch)
        depth = d + 300
    elif lay == "boxes":
        n_box = max(3, min(5, n_bots + 2))
        span = d * math.tan(math.radians(min(26.0, yaw_spread + 6)))
        crate_h = (AGENT_BODY_H - 45) * size  # chest high: the head, the neck and the shoulders show above
        for i in range(n_box):
            x = -span + 2 * span * (i + 0.5) / n_box
            zc = d - 70 - 35 * (i % 2)
            brushes.append(box(x - 70, x + 70, 0, crate_h, zc - 35, zc + 35))
            for dx in (-25.0, 0.0, 25.0):
                spawns.append([round(x + dx, 1), 0.0, round(zc + 35 + AGENT_RADIUS * size + 25, 1), 180.0])
        half_ang = math.degrees(math.atan2(span + 150, d)) + 2
        add_profile("Bot", dodge_for.get(beh, _dodge(lr_time=lr)))
        depth = d + 300
    elif lay == "heights":
        # five columns side by side; the higher a platform, the farther back, so none hides
        # another; invisible rails on the platform edges keep a strafing bot on top
        span = max(700.0, d * math.tan(math.radians(min(28.0, yaw_spread + 8))))
        hs = [0.0, 150.0, 300.0, 450.0, 150.0]
        rot = int(hashlib.sha1(json.dumps(scene, sort_keys=True).encode()).hexdigest(), 16) % 5
        hs = hs[rot:] + hs[:rot]
        for i, h in enumerate(hs):
            x = -span + 2 * span * i / 4
            z = d * (0.88 + 0.06 * h / 150)
            if h > 0:
                brushes.append(box(x - 130, x + 130, 0, h, z - 150, z + 150))
                for ex in (x - 130, x + 130):
                    brushes.append(box(ex - 4, ex + 4, h, h + 80, z - 150, z + 150, color=-2, shots=False))
            for dx in (-50.0, 0.0, 50.0):
                spawns.append([round(x + dx, 1), round(h, 1), round(z, 1), 180.0])
        half_ang = math.degrees(math.atan2(span + 200, d)) + 2
        top_y = max(hs) + head_y
        lr_h = (max(0.12, lr[0] * 0.5), max(0.2, lr[1] * 0.5))
        dodge_for.update(adad=_dodge(lr_time=lr_h), crouch_spam=_dodge(lr_time=lr_h, crouch=0.45),
                         strafe_jump=_dodge(lr_time=lr_h, jump=0.35))
        add_profile("Bot", dodge_for.get(beh, _dodge(lr_time=lr_h)))
        depth = d * 1.2 + 300

    if lay == "corridor":
        # a 4-5 m wide hallway from 0.4 d to 2.6 d; heads from near (big) to far (tiny)
        cw = 220.0 + 40 * n_bots
        for sx in (-1, 1):
            brushes += [box(sx * cw, sx * (cw + 30), 0, 320, z0, z0 + 300) for z0 in
                        [0.35 * d + 300 * i for i in range(int(2.3 * d // 300) + 1)]]
        for i in range(13):
            z = d * (0.6 + 1.8 * i / 12)
            spawns.append([round(((i * 5) % 7 - 3) / 3 * (cw - 60), 1), 0.0, round(z, 1), 180.0])
        add_profile("Bot", dodge_for.get(beh, _dodge(lr_time=lr)))
        half_ang = math.degrees(math.atan2(cw, 0.6 * d)) + 2
        depth = d * 2.8

    half_w = max(1500.0, depth * math.tan(math.radians(min(80.0, half_ang + 20))))
    brushes = floor_and_backdrop(depth, half_w) + brushes

    # ----- the weapon and the scoring
    if track:
        hold_ms = 900.0 + 900.0 * lvl
        for p in profiles.values():
            p["char"]["health"] = hold_ms / 10.0
            p["char"]["regen"] = 25.0
            p["char"]["regenDelay"] = 0.35
        weapon = {"name": "Beam", "type": "Hitscan", "auto": True, "category": "FullyAuto", "shots": 1, "damage": 1.0,
                  "between": 0.01, "delay": 0.0, "pierces": False, "headshot": True, "headMult": 1.5,
                  "speed": 100.0, "gravity": 0.0, "projRadius": 0.01, "explosive": False, "selfDamage": 0.0,
                  "range": 1e6, "bodyMult": 0.0 if scene.get("headshot_only") else 1.0}
    else:
        weapon = {"name": "Rifle", "type": "Hitscan", "auto": False, "category": "SemiAuto", "shots": 1,
                  "damage": RIFLE["damage"], "between": RIFLE["between"], "delay": 0.0, "pierces": False,
                  "headshot": mod != "ball", "headMult": RIFLE["head"], "legMult": RIFLE["legs"],
                  "bodyMult": 0.0 if scene.get("headshot_only") else 1.0, "speed": 100.0, "gravity": 0.0,
                  "projRadius": 0.01, "explosive": False, "selfDamage": 0.0, "range": 1e6}
        if mod == "ball":
            weapon["damage"] = AGENT_HP  # one click pops it: the challenge is getting there
        if mod == "head":
            weapon["headMult"] = 4.0
    scoring = scene.get("scoring", "kills")
    sce = {
        "format": 1,
        "id": "",
        "name": scene.get("name") or f"{lay} · {beh}",
        "description": "",
        "authors": "Lakaim",
        "timelimit": float(duration_s),
        "timescale": 1.0,
        "lakaim": True,
        "score": {"perKill": 0.0 if track else 1.0, "perDamage": 0.01 if track else 0.0, "perTime": 0.0,
                  "multAccuracy": scoring == "accuracy", "multDamageEff": False, "multKillEff": False, "toWin": 1.0},
        "invincibleBots": False,
        "player": {"char": _char("Player", shape="Cylindrical", radius=30.0, height=PLAYER_H, head_r=0.0,
                                 head_off=0.0, health=100.0, speed=0.0) | {"camera": [0.0, 0.0, PLAYER_CAMERA_Z]},
                   "weapon": weapon},
        "profiles": profiles,
        "slots": [{"profiles": names, "random": True, "lives": 0, "team": 2} for _ in range(n_bots)],
        "map": {"scale": 1.0, "brushes": brushes, "playerSpawns": [[0.0, 0.0, 0.0, 0.0]], "botSpawns": spawns},
        "notes": [],
        "outline": scene.get("outline"),
    }
    sce["id"] = "scene-" + hashlib.sha1(json.dumps([scene, round(d), round(size, 2), round(speed)], sort_keys=True)
                                        .encode()).hexdigest()[:10]
    # what the analysis reads: the head (or ball) at the scene's distance
    radius_deg = math.degrees(math.atan2(aim_r, d))
    ang_speed = math.degrees(speed / d) if speed else 0.0
    motion = ({"kind": "static"} if not speed else
              {"kind": "strafe", "speed": round(ang_speed, 1), "minMs": int(lr[0] * 1000), "maxMs": int(lr[1] * 1000),
               "bob": 0})
    pitch = max(6.0, math.degrees(math.atan2(top_y - EYE_Y, d * 0.85)) + 4, math.degrees(math.atan2(EYE_Y, d * 0.6)))
    meta = {"interaction": "track" if track else "click", "targets": n_bots, "radiusDeg": round(radius_deg, 3),
            "hpMs": 0, "box": {"yaw": round(min(85.0, half_ang + 3), 1), "pitch": round(min(60.0, pitch), 1)},
            "minSpawnSepDeg": 0.0, "motion": motion, "accuracyWeighted": scoring == "accuracy" or None,
            "lifetimeMs": int(lifetime) if lifetime else None}
    from .i18n import t

    rule = t(f"{n_bots} × {mod} at ~{d / 100:.0f} m, {BEHAVIORS[beh]}; {LAYOUTS[lay]}"
             + ("; only headshots count" if scene.get("headshot_only") else "")
             + ("; misses cut the score" if scoring == "accuracy" else "")
             + (f"; each one is gone after {int(lifetime)} ms" if lifetime else ""),
             f"{n_bots} × {MODELS_PT[mod]} a ~{d / 100:.0f} m, {BEHAVIORS_PT[beh]}; {LAYOUTS_PT[lay]}"
             + ("; só headshot conta" if scene.get("headshot_only") else "")
             + ("; errar reduz os pontos" if scoring == "accuracy" else "")
             + (f"; cada um some depois de {int(lifetime)} ms" if lifetime else ""))
    return Built(sce=sce, meta={k: v for k, v in meta.items() if v is not None}, rules=rule)


def card() -> dict:
    """What the generator agent sees about scenes."""
    return {"layouts": LAYOUTS, "models": MODELS, "behaviors": BEHAVIORS,
            "cover_behaviors": sorted(NEEDS_COVER), "cover_layouts": sorted(COVER_LAYOUTS),
            "options": {"bots": "1-6 at once (tracking: 1-2)", "interaction": "click (default) or track",
                        "scoring": "kills (default) or accuracy (misses cut the score)",
                        "headshot_only": "true: body hits do nothing", "lifetime_ms": "400-4000: each bot vanishes",
                        "distance_m": "4-45; default = the player's duel distance",
                        "speed_scale": "0.5-1.5; default from the player's level",
                        "size_scale": "0.6-2.5; default from the player's level (beginners bigger)"}}
