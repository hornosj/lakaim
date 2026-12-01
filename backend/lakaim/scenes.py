"""Scenes: drills with humanoid bots in a layout the generator agent DESIGNS.

A block (composer.py) puts spheres on a flat wall. A SCENE puts Valorant-like agents
(head, torso, legs), floating heads or balls in a small 3D place, and the place is a
PLAN the agent draws, not a template it picks (ADR 0019):

- `structures`: walls (with openings: doors, windows, gaps, at any position and height),
  side walls, crates, pillars and platforms, placed in metres around the player;
- `groups`: who is there and where they come from — the right edge of wall A
  (wide swing, jiggle), behind crate C (the head over it), window 2 of the facade,
  on top of platform P, an open area — and how they move.

The old `layout` names (doorway, windows, boxes, ...) still work: each one is now a
GENERATOR that draws a different plan every time (random widths, heights, gaps,
window counts and positions, crate clusters), and `propose_layouts` hands the agent
several of them to edit. `preview` validates a plan and shows it to the agent as an
ASCII top view with what each group exposes (distance, head size, speed, exposure)
and how likely simulated players are to hit it — so the agent can iterate on its
drawing before it composes.

It compiles to the compact `.sce` format the browser simulates for the KovaaK's maps
(web/src/trainer/sce.ts, ADR 0015). The difficulty: the phase carries a staircase on
`scale` (the bots' width and head size, their speed and lifetime follow it), started
from the player's level measured in the deathmatch (lakaim.skill) and from how the
player did on the last drills; the engine adapts it bot by bot toward ~70% success.

Units: the plan is in METRES (the agent's), the compiled map in centimetres (Unreal
units). y is up; the player stands at the origin looking along +z, +x to the right.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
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
BALL_R = 30.0

HEAD_BOX_RATIO = 0.6  # the outline box's head vs the hitbox's (see SceneCtx.distance)
RUN = 540.0  # cm/s, running with a rifle (6.75 m/s with the knife)
WALK = 300.0  # not published by Riot: an estimate
ACCEL = 5000.0  # cm/s²: full speed in ~0.11 s (not published)
BRAKE = 7000.0  # counter-strafe: accurate (≤ 27.5% speed) in ~0.055 s, as a Riot dev said

# Valorant-like rifle: 40 body, ×4 head (one tap through full armour), ×0.85 legs
RIFLE = {"damage": 40.0, "head": 4.0, "legs": 0.85, "between": 0.1}
AGENT_HP = 150.0  # 100 health + 50 armour

# the adaptive scale (the phase's staircase): 1 = the real agent; 2 = twice as wide a head,
# slower, longer-lived; 0.8 = overload (smaller and faster than the game)
SCALE_MIN, SCALE_MAX = 0.8, 2.4

# ---------------------------------------------------------------- vocabulary

LAYOUTS: dict[str, str] = {
    "open": "flat ground: the bots in the open at the duel distance",
    "doorway": "walls with one or two gaps (a street, a doorway): the bots cross or peek through the gaps",
    "cover_edge": "a wall covering one side (sometimes a crate at its edge): the bots come out from its edge",
    "windows": "a facade with 3-7 windows of different sizes and heights (sometimes a door): heads show up in them",
    "boxes": "a yard of crates of different sizes and heights, in clusters: the bots hide behind them",
    "pillars": "one or two rows of pillars of different widths in front of the bots' lane",
    "heights": "platforms and steps from 0.8 to 5 m, higher at the back: the bots stand at different heights",
    "arena": "a deathmatch yard: crates, a short wall and a platform; bots near and far",
    "corridor": "a hallway with side walls (sometimes a crate inside): bots at very different depths",
}
STYLES = LAYOUTS  # what propose_layouts can draw
MODELS: dict[str, str] = {
    "agent": "a Valorant-like humanoid (head, torso, legs); headshots one-tap, body takes 4 hits",
    "head": "a floating head at head height, nothing else to hit",
    "ball": "a sphere (Pokeball-style), big and easy to hit: the challenge is speed",
}
BEHAVIORS: dict[str, str] = {
    "still": "holds still",
    "adad": "strafes left and right (A-D-A-D) at the enemies' speed and rhythm",
    "wide_swing": "runs out from cover, stops for a moment, goes back",
    "run_through": "runs across without stopping",
    "jiggle": "short, fast peeks out of cover and back (jiggle peek)",
    "crouch_spam": "strafes and crouches at random: the head drops",
    "strafe_jump": "strafes and jumps: the head goes up and down",
    "bounce": "hops around fast and changes direction (Pokeball Frenzy)",
    "approach": "walks toward and away from you while strafing",
}
STRUCTURE_TYPES: dict[str, str] = {
    "wall": "x = centre (m), z = front face (m), w = width, h = height, d = thickness (0.3); axis 'x' faces you, "
            "axis 'z' is a side wall (then z = where it starts and w = its length); openings (only on axis 'x'): "
            "[{x: centre relative to the wall's centre, y: bottom, w, h}] for doors, windows and gaps",
    "crate": "x, z (front face), w, h, d (= w)",
    "pillar": "x, z, w (= d), h (3)",
    "platform": "x, z (front), w, d (3), h: the bots stand on top",
}
ANCHORS: dict[str, str] = {
    "edge": '{"edge": "<id>", "side": "left"|"right"}: behind the structure, coming out of that edge',
    "behind": '{"behind": "<id>"}: right behind a crate/pillar/wall (over a low crate the head shows)',
    "opening": '{"opening": "<wall id>", "index": i (optional)}: in an opening of that wall, the head at its centre',
    "on": '{"on": "<platform id>"}: standing on top of a platform',
    "area": '{"area": [x0, x1, z0, z1]}: anywhere in that patch of open ground (m)',
}
LAYOUTS_PT = {
    "open": "chão aberto", "doorway": "paredes com vãos", "cover_edge": "uma parede de cobertura",
    "windows": "uma fachada com janelas", "boxes": "um pátio de caixas", "pillars": "pilastras",
    "heights": "plataformas e degraus", "arena": "um pátio de deathmatch", "corridor": "um corredor",
}
MODELS_PT = {"agent": "agente", "head": "cabeça", "ball": "bola"}
MODELS_PT_PL = {"agent": "agentes", "head": "cabeças", "ball": "bolas"}
MODELS_EN_PL = {"agent": "agents", "head": "heads", "ball": "balls"}
BEHAVIORS_PT_PL = {
    "still": "parados", "adad": "em ADAD", "wide_swing": "fazem wide swing", "run_through": "atravessam correndo",
    "jiggle": "fazem jiggle peek", "crouch_spam": "fazem strafe e agacham", "strafe_jump": "fazem strafe e pulam",
    "bounce": "quicam rápido", "approach": "vêm e vão fazendo strafe",
}
# structures in the player's words: "da parede 1", "da caixa 2"
STRUCT_PT = {"wall": ("parede", "da"), "crate": ("caixa", "da"), "pillar": ("pilar", "do"), "platform": ("plataforma", "da")}
STRUCT_EN = {"wall": "wall", "crate": "crate", "pillar": "pillar", "platform": "platform"}
BEHAVIORS_EN_SHORT = {
    "still": ("holds still", "hold still"), "adad": ("strafes A-D", "strafe A-D"),
    "wide_swing": ("wide-swings", "wide-swing"), "run_through": ("runs across", "run across"),
    "jiggle": ("jiggle-peeks", "jiggle-peek"), "crouch_spam": ("strafes and crouches", "strafe and crouch"),
    "strafe_jump": ("strafes and jumps", "strafe and jump"), "bounce": ("bounces around fast", "bounce around fast"),
    "approach": ("comes and goes while strafing", "come and go while strafing"),
}
BEHAVIORS_PT = {
    "still": "parado", "adad": "em ADAD", "wide_swing": "faz wide swing", "run_through": "atravessa correndo",
    "jiggle": "faz jiggle peek", "crouch_spam": "faz strafe e agacha", "strafe_jump": "faz strafe e pula",
    "bounce": "quica rápido", "approach": "vem e vai fazendo strafe",
}
ANCHOR_EN = {"edge": "from the {side} edge of {ref}", "behind": "behind {ref}", "opening": "in the openings of {ref}",
             "on": "on {ref}", "area": "in the open"}
ANCHOR_PT = {"edge": "pela quina {side_pt} {ref}", "behind": "atrás {ref}", "opening": "nas aberturas {ref}",
             "on": "em cima {ref}", "area": "a céu aberto"}
# moving out of cover needs cover to come out of
NEEDS_COVER = {"wide_swing", "run_through", "jiggle"}
COVER_ANCHORS = {"edge", "behind", "opening"}
COVER_LAYOUTS = {"doorway", "cover_edge", "pillars", "boxes", "windows"}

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
TRAINS_ANCHOR = {
    "edge": ("placement", "reaction"),
    "behind": ("placement", "micro"),
    "opening": ("vertical", "placement", "flick_start"),
    "on": ("vertical", "flick_start", "arm_control"),
    "area": (),
}
TRAINS_MODEL = {"agent": (), "head": ("micro", "vertical"), "ball": ("switching", "commit", "arm_control")}

# simulated players for the difficulty estimate (reaction, Fitts a/b, aim scatter at rest)
SIM_PLAYERS = {
    "beginner": {"rt": 300.0, "a": 160.0, "b": 130.0, "sigma": 0.55},
    "average": {"rt": 255.0, "a": 120.0, "b": 105.0, "sigma": 0.38},
    "good": {"rt": 215.0, "a": 95.0, "b": 85.0, "sigma": 0.26},
}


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
    level: float = 0.5  # 0 = beginner, 1 = elite (lakaim.skill, measured in the deathmatch)
    start_shift: float = 0.0  # added to the starting scale (how the player did on recent drills)
    distance_cm: float | None = None  # a distance the agent asked for (legacy distance_m)

    @property
    def distance(self) -> float:
        """The typical duel distance (cm), from the head's angular size in the match.

        The recorder's head comes from the outline box and reads about half of the
        hitbox (median 0.18° on 2026-11-29, where a 26 cm head at 20 m is 0.36°), hence
        HEAD_BOX_RATIO; and a deathmatch duel rarely goes past 25 m. Provisional."""
        if self.distance_cm:
            return float(self.distance_cm)
        d = HEAD_BOX_RATIO * AGENT_HEAD_R / math.tan(math.radians(max(self.head_r, 0.05)))
        return float(min(2500.0, max(600.0, d)))

    @property
    def start_scale(self) -> float:
        """Where the adaptive scale starts: from the deathmatch level (an elite starts at the
        real size, a beginner at twice its width), shifted by the last drills' results."""
        s = 1.0 + 1.0 * (1.0 - min(1.0, max(0.0, self.level))) + self.start_shift
        return round(min(SCALE_MAX, max(SCALE_MIN, s)), 3)


# ---------------------------------------------------------------- brushes


def box(x0, x1, y0, y1, z0, z1, *, color: int = -1, shots: bool = True, collide: bool = True, hidden_bottom=True,
        top_only: bool = False) -> dict:
    """An axis-aligned box brush (vertex i = x-bit·4 + y-bit·2 + z-bit), in cm."""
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


def floor_and_backdrop(depth: float, half_w: float) -> list[dict]:
    out = []
    step = 400.0
    z = -200.0
    while z < depth + 400:
        out.append(box(-half_w, half_w, -20, 0, z, z + step, top_only=True))
        z += step
    n = max(1, math.ceil(2 * half_w / 600))
    for i in range(n):
        a = -half_w + 2 * half_w * i / n
        out.append(box(a, a + 2 * half_w / n, 0, 900, depth + 400, depth + 430))
    out += [box(-half_w - 30, -half_w, 0, 900, -200, depth + 430), box(half_w, half_w + 30, 0, 900, -200, depth + 430)]
    return out


# ---------------------------------------------------------------- the plan


def _f(v, default=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


@dataclass
class Solid:
    """A structure as boxes (cm) for the compile, the ray tests and the top view."""

    id: str
    type: str
    boxes: list  # [(x0, x1, y0, y1, z0, z1)]
    x0: float
    x1: float
    z0: float
    z1: float
    h: float
    openings: list  # [(cx, y0, y1, w)] in cm (walls)


def _solids(structures: list[dict]) -> tuple[list[Solid], list[str]]:
    out, problems = [], []
    ids = set()
    for i, s in enumerate(structures or []):
        sid = str(s.get("id") or f"S{i + 1}")
        if sid in ids:
            problems.append(f"two structures are called {sid!r}")
        ids.add(sid)
        typ = s.get("type")
        if typ not in STRUCTURE_TYPES:
            problems.append(f"{sid}: type must be one of {', '.join(STRUCTURE_TYPES)}")
            continue
        x, z = _f(s.get("x"), 0.0), _f(s.get("z"))
        w = _f(s.get("w"), {"wall": 6.0, "crate": 1.2, "pillar": 0.6, "platform": 3.0}[typ])
        h = _f(s.get("h"), {"wall": 3.0, "crate": 1.1, "pillar": 3.0, "platform": 1.5}[typ])
        d = _f(s.get("d"), {"wall": 0.3, "crate": w, "pillar": w, "platform": 3.0}[typ])
        if z is None:
            problems.append(f"{sid}: z (metres in front of you) is required")
            continue
        if not (0.2 <= w <= 40 and 0.2 <= h <= 8 and 0.1 <= d <= 12):
            problems.append(f"{sid}: w 0.2-40, h 0.2-8, d 0.1-12 m (got w={w}, h={h}, d={d})")
            continue
        if not (-40 <= x <= 40 and 2.0 <= z <= 50):
            problems.append(f"{sid}: x within ±40 m and z 2-50 m (got x={x}, z={z})")
            continue
        X, Z, W, H, D = x * 100, z * 100, w * 100, h * 100, d * 100
        if typ == "wall" and s.get("axis", "x") == "z":
            out.append(Solid(sid, "sidewall", [(X - D / 2, X + D / 2, 0, H, Z, Z + W)], X - D / 2, X + D / 2, Z, Z + W, H, []))
            continue
        x0, x1, z0, z1 = X - W / 2, X + W / 2, Z, Z + D
        if typ != "wall" or not s.get("openings"):
            if typ == "wall" and s.get("openings") == []:
                pass
            out.append(Solid(sid, typ, [(x0, x1, 0, H, z0, z1)], x0, x1, z0, z1, H, []))
            continue
        ops = []
        for j, o in enumerate(s.get("openings") or []):
            ox, oy, ow, oh = (_f(o.get(k)) for k in ("x", "y", "w", "h"))
            if None in (ox, oy, ow, oh) or ow < 0.3 or oh < 0.3:
                problems.append(f"{sid} opening {j}: x, y, w, h in metres (w and h ≥ 0.3)")
                continue
            cx = X + ox * 100
            if cx - ow * 50 < x0 + 5 or cx + ow * 50 > x1 - 5 or oy < 0 or (oy + oh) * 100 > H:
                problems.append(f"{sid} opening {j}: it must fit inside the wall (x ±{w / 2:.1f} m, y 0-{h:.1f} m)")
                continue
            ops.append((cx, oy * 100, (oy + oh) * 100, ow * 100))
        for a in range(len(ops)):
            for b in range(a + 1, len(ops)):
                (ca, ya0, ya1, wa), (cb, yb0, yb1, wb) = ops[a], ops[b]
                if abs(ca - cb) < (wa + wb) / 2 and ya0 < yb1 and yb0 < ya1:
                    problems.append(f"{sid}: openings {a} and {b} overlap")
        # the wall in columns: between the openings' sides; each column minus the openings over it
        cuts = sorted({x0, x1, *[c - w_ / 2 for c, _, _, w_ in ops], *[c + w_ / 2 for c, _, _, w_ in ops]})
        boxes = []
        for a, b in zip(cuts[:-1], cuts[1:]):
            if b - a < 1:
                continue
            mid = (a + b) / 2
            holes = sorted((y0, y1) for c, y0, y1, w_ in ops if abs(mid - c) < w_ / 2)
            y = 0.0
            for y0, y1 in holes:
                if y0 > y + 1:
                    boxes.append((a, b, y, y0, z0, z1))
                y = max(y, y1)
            if H > y + 1:
                boxes.append((a, b, y, H, z0, z1))
        out.append(Solid(sid, typ, boxes, x0, x1, z0, z1, H, ops))
    return out, problems


def _ray_hits(p: tuple, q: tuple, b: tuple) -> bool:
    """Segment p->q against an AABB (x0, x1, y0, y1, z0, z1), the end excluded."""
    t0, t1 = 0.0, 0.985
    for k, (lo, hi) in enumerate(((b[0], b[1]), (b[2], b[3]), (b[4], b[5]))):
        d = q[k] - p[k]
        if abs(d) < 1e-9:
            if p[k] < lo or p[k] > hi:
                return False
            continue
        a, c = (lo - p[k]) / d, (hi - p[k]) / d
        if a > c:
            a, c = c, a
        t0, t1 = max(t0, a), min(t1, c)
        if t0 > t1:
            return False
    return True


def _visible(head: tuple, solids: list[Solid]) -> bool:
    eye = (0.0, EYE_Y, 0.0)
    return not any(_ray_hits(eye, head, b) for s in solids for b in s.boxes)


@dataclass
class Group:
    i: int
    model: str
    behavior: str
    count: int
    anchor: dict
    kind: str  # edge, behind, opening, on, area
    ref: str | None
    spawns: list = field(default_factory=list)  # [(x, y_feet, z)] cm
    first_dir: int = 0
    platforms: list = field(default_factory=list)  # extra boxes (cm): stands behind windows
    heads: list = field(default_factory=list)  # head centres to test (cm)
    visible: float = 0.0
    distance: float = 0.0


def _group_spawns(g: Group, solids: dict[str, Solid], rng: random.Random) -> list[str]:
    """Spawn points and the out-of-cover direction from the anchor."""
    r = AGENT_RADIUS if g.model == "agent" else BALL_R if g.model == "ball" else 15.0
    a = g.anchor
    s = solids.get(g.ref) if g.ref else None
    if g.kind != "area" and s is None:
        return [f"group {g.i + 1}: there is no structure {g.ref!r}"]
    if g.kind == "area":
        try:
            x0, x1, z0, z1 = (float(v) * 100 for v in a["area"])
        except (TypeError, ValueError, KeyError):
            return [f"group {g.i + 1}: area is [x0, x1, z0, z1] in metres"]
        x0, x1 = sorted((x0, x1))
        z0, z1 = sorted((z0, z1))
        if z0 < 300 or z1 > 5000:
            return [f"group {g.i + 1}: the area must be 3-50 m in front of you"]
        for k in range(12):
            g.spawns.append((x0 + (x1 - x0) * ((k * 7) % 12) / 11, 0.0, z0 + (z1 - z0) * ((k * 5) % 12) / 11))
    elif g.kind == "edge":
        side = a.get("side", "right")
        if side not in ("left", "right"):
            return [f"group {g.i + 1}: side is left or right"]
        sgn = 1 if side == "right" else -1
        edge = s.x1 if sgn > 0 else s.x0
        back = s.z1 + r + 40
        if g.behavior in NEEDS_COVER:
            # hidden just behind the edge; the first strafe goes out
            for k in range(3):
                g.spawns.append((edge - sgn * (r + 15 + 25 * k), 0.0, back + 20 * k))
            g.first_dir = sgn
        else:
            # standing at the edge, a shoulder out
            for k in range(3):
                g.spawns.append((edge + sgn * (r * 0.4 + 20 * k), 0.0, back + 20 * k))
            g.first_dir = sgn
    elif g.kind == "behind":
        back = s.z1 + r + 40
        span = max(0.0, (s.x1 - s.x0) / 2 - r)
        cx = (s.x0 + s.x1) / 2
        for k in (-1.0, -0.5, 0.0, 0.5, 1.0):
            g.spawns.append((cx + k * span, 0.0, back))
        g.first_dir = 0  # each one leaves by the nearer edge (set per spawn in the compile)
    elif g.kind == "opening":
        if s.type != "wall" or not s.openings:
            return [f"group {g.i + 1}: {g.ref} has no openings"]
        idx = a.get("index")
        ops = s.openings if idx is None else ([s.openings[int(idx)]] if 0 <= int(idx) < len(s.openings) else [])
        if not ops:
            return [f"group {g.i + 1}: {g.ref} has {len(s.openings)} openings (index 0-{len(s.openings) - 1})"]
        for cx, y0, y1, w in ops:
            cy = (y0 + y1) / 2
            if g.model == "agent":
                if y1 - 10 < AGENT_HEAD_Y and y0 > 40:
                    # a window below head height: the agent's head would be above it
                    if cy < AGENT_HEAD_Y - 40:
                        return [f"group {g.i + 1}: an opening of {g.ref} is centred at {cy / 100:.2f} m: an agent's head "
                                f"(1.65 m) is above it; raise it or use model 'head'"]
                plat = max(0.0, cy - AGENT_HEAD_Y) if y0 > 40 else 0.0
                z = s.z1 + r + 45
                if plat > 0:
                    g.platforms.append((cx - w / 2 - 25, cx + w / 2 + 25, 0, plat, s.z1 + 20, z + 120))
                g.spawns.append((cx, plat, z))
            else:
                # a floating head (or ball) at the opening's centre
                g.spawns.append((cx, cy - AGENT_HEAD_Y, s.z1 + 45))
    elif g.kind == "on":
        if s.type != "platform":
            return [f"group {g.i + 1}: {g.ref} is not a platform"]
        span = max(0.0, (s.x1 - s.x0) / 2 - r - 30)
        cx = (s.x0 + s.x1) / 2
        for k in (-1.0, 0.0, 1.0):
            g.spawns.append((cx + k * span, s.h, (s.z0 + s.z1) / 2))
    return []


def _head_y(model: str, base_y: float) -> float:
    return base_y + (AGENT_HEAD_Y if model in ("agent", "head") else BALL_R + 90)


def _expand_legacy(scene: dict, ctx: SceneCtx) -> dict:
    """{layout, behavior, model, bots} -> a generated plan (different each seed)."""
    rng = random.Random(scene.get("seed", 0))
    if scene.get("distance_m") is not None and _f(scene.get("distance_m")):
        import dataclasses

        ctx = dataclasses.replace(ctx, distance_cm=_f(scene["distance_m"]) * 100)
    plan = generate(scene["layout"], ctx, rng, behavior=scene["behavior"], model=scene.get("model", "agent"),
                    bots=int(scene.get("bots") or 1))
    for k in ("interaction", "scoring", "headshot_only", "lifetime_ms", "name", "size_scale", "speed_scale",
              "distance_m"):
        if k in scene:
            plan[k] = scene[k]
    return plan


def normalize(scene: dict, ctx: SceneCtx) -> dict:
    """A legacy {layout, ...} scene becomes a plan; a plan is returned as is."""
    if "groups" in scene or "structures" in scene:
        return scene
    if scene.get("layout") in LAYOUTS:
        return _expand_legacy(scene, ctx)
    return scene


def _parse_groups(plan: dict) -> tuple[list[Group], list[str]]:
    groups, problems = [], []
    raw = plan.get("groups") or []
    if not (1 <= len(raw) <= 4):
        problems.append("groups: 1 to 4")
    total = 0
    for i, g in enumerate(raw[:4]):
        mod, beh = g.get("model", "agent"), g.get("behavior", "still")
        n = int(_f(g.get("count"), 1) or 1)
        total += n
        a = g.get("from") or g.get("anchor") or {}
        kind = next((k for k in ANCHORS if k in a), None)
        if mod not in MODELS:
            problems.append(f"group {i + 1}: model must be one of {', '.join(MODELS)}")
        if beh not in BEHAVIORS:
            problems.append(f"group {i + 1}: behavior must be one of {', '.join(BEHAVIORS)}")
        if kind is None:
            problems.append(f"group {i + 1}: 'from' must be one of " + "; ".join(ANCHORS.values()))
            continue
        if beh in NEEDS_COVER and kind not in COVER_ANCHORS:
            problems.append(f"group {i + 1}: {beh} needs cover to come out of: anchor it at an edge, behind a "
                            "structure or in an opening")
        if beh == "bounce" and mod != "ball":
            problems.append(f"group {i + 1}: bounce is for the ball model")
        if mod == "ball" and beh in ("crouch_spam", "wide_swing", "jiggle"):
            problems.append(f"group {i + 1}: a ball does not {beh}: use an agent")
        if mod == "head" and beh in ("crouch_spam", "strafe_jump", "bounce"):
            problems.append(f"group {i + 1}: a floating head does not {beh}: use an agent")
        if kind == "on" and mod == "head":
            problems.append(f"group {i + 1}: a floating head does not stand on a platform: use an agent")
        ref = None if kind == "area" else str(a.get(kind))
        groups.append(Group(i, mod, beh, n, a, kind, ref))
    if not (1 <= total <= 6):
        problems.append(f"bots at once (the sum of the groups' counts) is 1 to 6 (got {total})")
    if plan.get("interaction", "click") not in ("click", "track"):
        problems.append("interaction is click or track")
    if plan.get("interaction") == "track":
        if total > 2:
            problems.append("tracking: at most 2 bots at once")
        if all(g.behavior == "still" for g in groups):
            problems.append("tracking a bot that holds still trains nothing: give it a behavior that moves")
    if plan.get("scoring", "kills") not in ("kills", "accuracy"):
        problems.append("scoring is kills or accuracy")
    lt = plan.get("lifetime_ms")
    if lt is not None and not (400 <= (_f(lt, 0) or 0) <= 4000):
        problems.append("lifetime_ms is 400-4000")
    for k, lo, hi in (("size_scale", 0.6, 2.5), ("speed_scale", 0.5, 1.5)):
        v = plan.get(k)
        if v is not None and not (lo <= (_f(v, -1) or -1) <= hi):
            problems.append(f"{k} is {lo}-{hi}")
    return groups, problems


@dataclass
class Layout:
    solids: list
    groups: list
    problems: list
    plan: dict


def layout(scene: dict, ctx: SceneCtx) -> Layout:
    """Parse and check a plan (or a legacy scene): structures, groups, spawns, visibility."""
    if not isinstance(scene, dict):
        return Layout([], [], ["the scene is an object"], {})
    if "groups" not in scene and "structures" not in scene:
        if scene.get("layout") not in LAYOUTS:
            return Layout([], [], [f"layout must be one of {', '.join(LAYOUTS)} (or draw your own: structures + groups)"],
                          scene)
        legacy = [p for p in _legacy_check(scene)]
        if legacy:
            return Layout([], [], legacy, scene)
    plan = normalize(scene, ctx)
    solids, problems = _solids(plan.get("structures") or [])
    if len(plan.get("structures") or []) > 40:
        problems.append("at most 40 structures")
    groups, gp = _parse_groups(plan)
    problems += gp
    by_id = {s.id: s for s in solids}
    rng = random.Random(json.dumps(plan, sort_keys=True, default=str))
    for g in groups:
        problems += _group_spawns(g, by_id, rng)
    if problems:
        return Layout(solids, groups, problems, plan)
    # nothing may stand on the player, and every group must be seen from where the player stands
    for s in solids:
        if s.x0 < 120 and s.x1 > -120 and s.z0 < 150:
            problems.append(f"{s.id} is on top of you: keep structures 1.5 m away")
    stands = [Solid(f"stand{g.i}", "platform", g.platforms, 0, 0, 0, 0, 0, []) for g in groups if g.platforms]
    all_stands = [(g.i, b) for g in groups for b in g.platforms]
    for g in groups:
        for x, y, z in g.spawns:
            for gi, b in all_stands:
                if b[0] - 30 < x < b[1] + 30 and b[4] - 30 < z < b[5] + 30 and y < b[3] - 1:
                    problems.append(f"group {g.i + 1}: a spawn at x {x / 100:.1f} m is inside the stand of another "
                                    "window: move that opening sideways")
                    break
    for g in groups:
        heads, seen = [], 0
        moves = g.behavior not in ("still",)
        for (x, y, z) in g.spawns:
            hy = _head_y(g.model, y)
            pts = [(x, hy, z)]
            if moves or g.kind in ("edge", "behind"):
                step = 1 if g.first_dir == 0 else g.first_dir
                pts += [(x + step * dx, hy, z) for dx in (60, 120, 180)] + [(x - step * dx, hy, z) for dx in (60, 120)]
            if g.behavior == "strafe_jump" or g.model == "ball":
                pts += [(x, hy + 60, z)]
            for p in pts:
                heads.append(p)
                if _visible(p, solids + stands):
                    seen += 1
        g.heads = heads
        g.visible = seen / max(1, len(heads))
        dists = [math.hypot(p[0], p[2]) for p in heads]
        g.distance = sorted(dists)[len(dists) // 2] if dists else 0
        if seen == 0:
            problems.append(f"group {g.i + 1} ({g.model} {g.behavior} {ANCHOR_EN[g.kind].format(side=g.anchor.get('side', ''), ref=g.ref)}): "
                            "its head is never visible from where you stand — move the structure, lower it, or "
                            "anchor the group elsewhere")
        for x, y, z in g.spawns:
            yaw = math.degrees(math.atan2(x, z))
            pitch = math.degrees(math.atan2(_head_y(g.model, y) - EYE_Y, math.hypot(x, z)))
            if abs(yaw) > 75 or not (-35 <= pitch <= 45):
                problems.append(f"group {g.i + 1}: a spawn at yaw {yaw:.0f}°, pitch {pitch:.0f}° is out of view "
                                "(keep within ±75° and -35°..45°)")
                break
        if g.distance and math.degrees(math.atan2(AGENT_HEAD_R, g.distance)) < 0.12 and g.model != "ball":
            problems.append(f"group {g.i + 1}: at {g.distance / 100:.0f} m the head is under 0.12°: bring it closer")
    return Layout(solids, groups, problems, plan)


def _legacy_check(scene: dict) -> list[str]:
    problems = []
    mod, beh, lay = scene.get("model", "agent"), scene.get("behavior"), scene.get("layout")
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
    if scene.get("interaction") == "track" and beh == "still":
        problems.append("tracking a bot that holds still trains nothing: give it a behavior that moves")
    if scene.get("scoring", "kills") not in ("kills", "accuracy"):
        problems.append("scoring is kills or accuracy")
    bots = int(_f(scene.get("bots"), 1) or 1)
    if not (1 <= bots <= 6):
        problems.append("bots (at once) is 1 to 6")
    if scene.get("interaction") == "track" and bots > 2:
        problems.append("tracking: at most 2 bots at once")
    for k, lo, hi in (("distance_m", 4, 45), ("lifetime_ms", 400, 4000), ("speed_scale", 0.5, 1.5),
                      ("size_scale", 0.6, 2.5)):
        v = scene.get(k)
        if v is None:
            continue
        fv = _f(v)
        if fv is None:
            problems.append(f"{k} must be a number")
        elif not (lo <= fv <= hi):
            problems.append(f"{k} must be between {lo} and {hi} (got {fv})")
    return problems


def check(scene: dict, ctx: SceneCtx | None = None) -> list[str]:
    """What is wrong with a scene (empty: it compiles)."""
    return layout(scene, ctx or SceneCtx()).problems


# ---------------------------------------------------------------- what it trains


def trains(scene: dict, ctx: SceneCtx | None = None) -> tuple[str, ...]:
    plan = normalize(scene, ctx or SceneCtx()) if isinstance(scene, dict) else {}
    out: list[str] = []
    parts = []
    total = 0
    for g in plan.get("groups") or []:
        kind = next((k for k in ANCHORS if k in (g.get("from") or {})), "area")
        parts += [TRAINS_BEHAVIOR.get(g.get("behavior", ""), ()), TRAINS_MODEL.get(g.get("model", "agent"), ()),
                  TRAINS_ANCHOR.get(kind, ())]
        total += int(_f(g.get("count"), 1) or 1)
    heights = {round(_f(s.get("h"), 0) or 0, 1) for s in plan.get("structures") or [] if s.get("type") == "platform"}
    if len(heights) >= 2:
        parts.append(("vertical",))
    if total >= 3 or len(plan.get("groups") or []) >= 2:
        parts.append(("switching",))
    if plan.get("lifetime_ms"):
        parts.append(("reaction", "commit"))
    if plan.get("scoring") == "accuracy":
        parts.append(("shot_timing", "braking"))
    if plan.get("headshot_only"):
        parts.append(("micro", "vertical"))
    if plan.get("interaction") == "track":
        parts.append(("smooth_tracking", "strafe_follow", "grip"))
    for p in parts:
        for t in p:
            if t not in out:
                out.append(t)
    return tuple(out)


def is_transfer(scene: dict, ctx: SceneCtx | None = None) -> bool:
    """A scene with agents you click brings it back to the game (it may close a drill)."""
    plan = normalize(scene, ctx or SceneCtx()) if isinstance(scene, dict) else {}
    # agents bring it back to the game (clicked, or held on while they move: grip, smooth tracking)
    return any(g.get("model", "agent") == "agent" for g in plan.get("groups") or [])


def moving_agents(scene: dict, ctx: SceneCtx | None = None) -> bool:
    plan = normalize(scene, ctx or SceneCtx()) if isinstance(scene, dict) else {}
    return any(g.get("model", "agent") == "agent" and g.get("behavior", "still") != "still"
               for g in plan.get("groups") or [])


def geometry_hash(plan: dict) -> str:
    def rnd(s):
        return {k: (round(v, 1) if isinstance(v, float) else v) for k, v in s.items() if k != "id"}
    key = [sorted(json.dumps(rnd(s), sort_keys=True, default=str) for s in plan.get("structures") or []),
           sorted(f"{g.get('model', 'agent')}/{g.get('behavior')}/{json.dumps(g.get('from'), sort_keys=True)}" for g in plan.get("groups") or [])]
    return hashlib.sha1(json.dumps(key).encode()).hexdigest()[:6]


def signature(scene: dict, ctx: SceneCtx | None = None) -> str:
    """scene:<behaviors>/<models>:<geometry hash> — two different drawings never collide."""
    plan = normalize(scene, ctx or SceneCtx()) if isinstance(scene, dict) else {}
    gs = plan.get("groups") or []
    beh = "+".join(sorted({g.get("behavior", "still") for g in gs})) or "?"
    mod = "+".join(sorted({g.get("model", "agent") for g in gs})) or "?"
    return f"scene:{beh}/{mod}:{geometry_hash(plan)}"


# ---------------------------------------------------------------- generators (the old layouts)


def _rr(rng: random.Random, a: float, b: float, nd: int = 1) -> float:
    return round(rng.uniform(a, b), nd)


def generate(style: str, ctx: SceneCtx, rng: random.Random, behavior: str | None = None, model: str = "agent",
             bots: int = 1) -> dict:
    """A plan in `style`, different for every rng: the agent's starting point (or a legacy layout)."""
    d = ctx.distance / 100  # m
    spread = min(30.0, max(10.0, max([abs(o[0]) for o in ctx.offsets] or [12.0])))
    beh = behavior
    S: list[dict] = []
    G: list[dict] = []

    def lateral(ang, dist):
        return round(dist * math.tan(math.radians(ang)), 1)

    if style == "open":
        beh = beh or "adad"
        w = lateral(spread, d)
        z0, z1 = d * _rr(rng, 0.8, 0.95, 2), d * _rr(rng, 1.05, 1.25, 2)
        G.append({"model": model, "behavior": beh, "count": bots, "from": {"area": [-w, w, round(z0, 1), round(z1, 1)]}})
    elif style == "doorway":
        beh = beh or "wide_swing"
        zw = round(d * _rr(rng, 0.8, 0.95, 2), 1)
        gap = _rr(rng, 1.4, 4.5)
        gx = _rr(rng, -lateral(spread * 0.6, zw), lateral(spread * 0.6, zw))
        far = lateral(spread + 16, zw) + 2
        h = _rr(rng, 2.6, 4.2)
        two = rng.random() < 0.35
        left_end, right_start = gx - gap / 2, gx + gap / 2
        S.append({"id": "L", "type": "wall", "x": round((-far + left_end) / 2, 2), "z": zw, "w": round(left_end + far, 2), "h": h})
        if two:
            gap2 = _rr(rng, 1.2, 3.0)
            mid_w = _rr(rng, 2.5, 6.0)
            S.append({"id": "M", "type": "wall", "x": round(right_start + mid_w / 2, 2), "z": zw, "w": mid_w, "h": h})
            r0 = right_start + mid_w + gap2
            far = max(far, r0 + 2.0)
            S.append({"id": "R", "type": "wall", "x": round((r0 + far) / 2, 2), "z": zw, "w": round(far - r0, 2), "h": h})
        else:
            S.append({"id": "R", "type": "wall", "x": round((right_start + far) / 2, 2), "z": zw, "w": round(far - right_start, 2), "h": h})
        per = max(1, bots // 2) if bots > 1 else 1
        G.append({"model": model, "behavior": beh, "count": per, "from": {"edge": "L", "side": "right"}})
        if bots > 1:
            G.append({"model": model, "behavior": beh, "count": bots - per,
                      "from": {"edge": "M" if two else "R", "side": "left" if not two else rng.choice(["left", "right"])}})
    elif style == "cover_edge":
        beh = beh or "jiggle"
        zw = round(d * _rr(rng, 0.8, 0.95, 2), 1)
        side = rng.choice(["left", "right"])
        edge = _rr(rng, -lateral(spread * 0.5, zw), lateral(spread * 0.5, zw))
        w = _rr(rng, 4.0, 10.0)
        cx = edge - w / 2 if side == "right" else edge + w / 2
        S.append({"id": "A", "type": "wall", "x": round(cx, 2), "z": zw, "w": w, "h": _rr(rng, 2.6, 4.5)})
        if rng.random() < 0.4:
            sgn = 1 if side == "right" else -1
            S.append({"id": "C", "type": "crate", "x": round(edge + sgn * _rr(rng, 1.5, 3.0), 2), "z": round(zw - _rr(rng, 0.5, 2.0), 1),
                      "w": _rr(rng, 0.9, 1.5), "h": _rr(rng, 0.9, 1.3)})
        G.append({"model": model, "behavior": beh, "count": bots, "from": {"edge": "A", "side": side}})
    elif style == "windows":
        beh = beh or "still"
        zw = round(d * _rr(rng, 0.85, 1.0, 2), 1)
        span = lateral(min(28.0, spread + 8), zw)
        n = rng.randint(3, 7)
        # columns with jitter, sizes and sill heights that differ; sometimes a door and a double window
        xs = sorted(-span + 2 * span * (k + 0.5) / n + _rr(rng, -0.4, 0.4) for k in range(n))
        ops = []
        levels = [1.65, 1.65, 3.2, 4.6, 2.4, 1.2] if model == "head" else [1.65, 1.65, 3.2, 4.6, 2.4]
        for k, x in enumerate(xs):
            w = _rr(rng, 0.8, 1.6)
            h = _rr(rng, 0.6, 1.2)
            cy = rng.choice(levels)
            y = max(0.3, round(cy - h / 2, 2))
            ops.append({"x": round(x, 2), "y": y, "w": w, "h": h})
            if model == "head" and rng.random() < 0.2 and cy + h + 1.0 < 5.8:
                ops.append({"x": round(x, 2), "y": round(y + h + 0.5, 2), "w": w, "h": h})
        if model == "agent" and rng.random() < 0.4:
            # a door, only in a column with no window above it (their stands would block it)
            for _ in range(8):
                dx = round(_rr(rng, -span * 0.6, span * 0.6), 2)
                if all(abs(dx - o["x"]) >= (o["w"] + 1.3) / 2 + 0.7 for o in ops):
                    ops.append({"x": dx, "y": 0.0, "w": 1.3, "h": 2.4})
                    break
        # keep the ones that do not overlap
        keep = []
        for o in ops:
            # agents stand on a stand behind their window: windows need their own column
            apart = 0.9 if model == "agent" else 0.2
            if all(abs(o["x"] - k["x"]) >= (o["w"] + k["w"]) / 2 + apart
                   or (model != "agent" and (o["y"] >= k["y"] + k["h"] + 0.2 or k["y"] >= o["y"] + o["h"] + 0.2))
                   for k in keep):
                keep.append(o)
        top = max(o["y"] + o["h"] for o in keep) + _rr(rng, 0.6, 1.4)
        S.append({"id": "F", "type": "wall", "x": 0.0, "z": zw, "w": round(2 * span + 5, 1), "h": round(min(8.0, top), 1),
                  "openings": keep})
        G.append({"model": model, "behavior": beh, "count": bots, "from": {"opening": "F"}})
    elif style in ("boxes", "arena"):
        beh = beh or ("adad" if style == "arena" else "still")
        n = rng.randint(3, 7) if style == "boxes" else rng.randint(3, 5)
        span = lateral(min(30.0, spread + 10), d)
        clusters = [(_rr(rng, -span, span), d * _rr(rng, 0.7, 1.3, 2)) for _ in range(max(1, n // 2))]
        for k in range(n):
            cx, cz = clusters[k % len(clusters)]
            w = _rr(rng, 0.8, 2.0)
            h = rng.choice([_rr(rng, 0.9, 1.2), _rr(rng, 0.9, 1.2), _rr(rng, 1.3, 1.6), _rr(rng, 2.0, 2.6)])
            S.append({"id": f"C{k + 1}", "type": "crate", "x": round(cx + _rr(rng, -1.5, 1.5), 2),
                      "z": round(cz + _rr(rng, -1.2, 1.2), 1), "w": w, "h": h})
        if style == "arena":
            S.append({"id": "W", "type": "wall", "x": _rr(rng, -span, span), "z": round(d * _rr(rng, 1.2, 1.5, 2), 1),
                      "w": _rr(rng, 3.0, 6.0), "h": _rr(rng, 2.2, 3.2)})
            if rng.random() < 0.6:
                S.append({"id": "P", "type": "platform", "x": _rr(rng, -span, span), "z": round(d * _rr(rng, 1.1, 1.4, 2), 1),
                          "w": _rr(rng, 2.5, 4.0), "h": _rr(rng, 1.0, 2.2)})
            G.append({"model": model, "behavior": beh, "count": max(1, bots - 1) if bots > 1 else 1,
                      "from": {"area": [-span, span, round(d * 0.6, 1), round(d * 1.4, 1)]}})
            if bots > 1:
                low = [s for s in S if s["type"] == "crate"]
                G.append({"model": model, "behavior": beh if model != "ball" else beh, "count": 1,
                          "from": {"behind": rng.choice(low)["id"]}})
        else:
            low = [s for s in S if s["h"] <= 1.3] or S
            picks = rng.sample(low, min(len(low), max(1, min(3, bots))))
            for k, s in enumerate(picks):
                n_here = bots // len(picks) + (1 if k < bots % len(picks) else 0)
                if n_here:
                    G.append({"model": model, "behavior": beh, "count": n_here, "from": {"behind": s["id"]}})
    elif style == "pillars":
        beh = beh or "run_through"
        zw = round(d * _rr(rng, 0.85, 0.95, 2), 1)
        span = lateral(spread + 10, zw)
        x = -span
        k = 0
        while x < span and k < 12:
            w = _rr(rng, 0.4, 1.0)
            S.append({"id": f"P{k + 1}", "type": "pillar", "x": round(x, 2), "z": zw, "w": w, "h": _rr(rng, 2.4, 4.0)})
            x += _rr(rng, 1.6, 3.4)
            k += 1
        if rng.random() < 0.35:
            for j in range(3):
                S.append({"id": f"Q{j + 1}", "type": "pillar", "x": _rr(rng, -span, span), "z": round(zw * 0.7, 1),
                          "w": _rr(rng, 0.5, 0.9), "h": 3.0})
        first, last = S[0]["id"], S[k - 1]["id"]
        if beh in NEEDS_COVER:
            G.append({"model": model, "behavior": beh, "count": bots, "from": {"edge": rng.choice([first, last]),
                                                                               "side": "right" if rng.random() < 0.5 else "left"}})
        else:
            G.append({"model": model, "behavior": beh, "count": bots,
                      "from": {"area": [-span, span, round(zw + 1.0, 1), round(zw + 2.0, 1)]}})
    elif style == "heights":
        beh = beh or "still"
        span = lateral(min(28.0, spread + 8), d)
        n = rng.randint(3, 6)
        hs = sorted(_rr(rng, 0.8, 5.0) for _ in range(n))
        xs = [-span + 2 * span * (k + 0.5) / n for k in range(n)]
        rng.shuffle(xs)
        for k, (x, h) in enumerate(zip(xs, hs)):
            w = _rr(rng, 2.0, 3.6)
            S.append({"id": f"T{k + 1}", "type": "platform", "x": round(x, 2), "z": round(d * (0.85 + 0.05 * h), 1),
                      "w": w, "d": 3.0, "h": h})
        picks = rng.sample([s["id"] for s in S], min(len(S), max(2, bots)))
        for k, pid in enumerate(picks[:bots] if bots >= 2 else picks[:1]):
            G.append({"model": model, "behavior": beh, "count": 1, "from": {"on": pid}})
        if bots == 1 and len(G) > 1:
            G = G[:1]
    elif style == "corridor":
        beh = beh or "still"
        cw = _rr(rng, 3.0, 5.5)
        z0 = round(d * 0.35, 1)
        L = round(d * 2.2, 1)
        for sx, sid in ((-1, "SL"), (1, "SR")):
            S.append({"id": sid, "type": "wall", "axis": "z", "x": round(sx * cw / 2, 2), "z": z0, "w": L, "h": 3.2})
        if rng.random() < 0.5:
            S.append({"id": "K", "type": "crate", "x": _rr(rng, -cw / 4, cw / 4), "z": round(d * _rr(rng, 0.8, 1.2, 2), 1),
                      "w": 0.9, "h": 1.0})
        G.append({"model": model, "behavior": beh, "count": bots,
                  "from": {"area": [round(-cw / 2 + 0.5, 1), round(cw / 2 - 0.5, 1), round(d * 0.6, 1), round(d * 2.4, 1)]}})
    else:
        raise SceneError(f"style must be one of {', '.join(STYLES)}")
    return {"structures": S, "groups": G}


def propose(style: str, ctx: SceneCtx, n: int = 3, seed: int | None = None) -> list[dict]:
    """n different plans in this style (with their top views): drafts the agent edits."""
    base = seed if seed is not None else random.randrange(1 << 30)
    out = []
    for k in range(max(1, min(n, 5))):
        rng = random.Random(base + 7919 * k)
        plan = generate(style, ctx, rng)
        lay = layout(plan, ctx)
        if lay.problems:
            continue
        out.append({"plan": plan, "top_view": top_view(lay)})
    return out


# ---------------------------------------------------------------- the top view and the difficulty


def top_view(lay: Layout, cols: int = 61, rows: int = 22) -> str:
    """ASCII map seen from above: you (P) at the bottom, far at the top; # wall, o opening,
    | side wall, c crate, I pillar, digit = platform height (m), 1-4 = where each group spawns."""
    zmax = max([s.z1 for s in lay.solids] + [p[2] for g in lay.groups for p in g.spawns] + [800]) + 150
    xs = [abs(v) for s in lay.solids for v in (s.x0, s.x1)] + [abs(p[0]) for g in lay.groups for p in g.spawns]
    xmax = max(xs + [400]) + 100
    grid = [[" "] * cols for _ in range(rows)]

    def cell(x, z):
        c = int(round((x + xmax) / (2 * xmax) * (cols - 1)))
        r = rows - 1 - int(round(z / zmax * (rows - 1)))
        return (r, c) if 0 <= r < rows and 0 <= c < cols else None

    for s in lay.solids:
        ch = {"wall": "#", "sidewall": "|", "crate": "c", "pillar": "I", "platform": str(min(9, int(round(s.h / 100))))}[s.type]
        nx = max(1, int((s.x1 - s.x0) / (2 * xmax) * (cols - 1)) + 1)
        nz = max(1, int((s.z1 - s.z0) / zmax * (rows - 1)) + 1)
        for i in range(nx):
            for j in range(nz):
                rc = cell(s.x0 + (s.x1 - s.x0) * (i + 0.5) / nx, s.z0 + (s.z1 - s.z0) * (j + 0.5) / nz)
                if rc:
                    grid[rc[0]][rc[1]] = ch
        for cx, _, _, w in s.openings:
            rc = cell(cx, s.z0)
            if rc:
                grid[rc[0]][rc[1]] = "o"
    for g in lay.groups:
        for x, _, z in g.spawns:
            rc = cell(x, z)
            if rc:
                grid[rc[0]][rc[1]] = str(g.i + 1)
    rc = cell(0, 0)
    if rc:
        grid[rc[0]][rc[1]] = "P"
    lines = ["".join(r).rstrip() for r in grid]
    return (f"top view: x ±{xmax / 100:.0f} m (left-right), z 0-{zmax / 100:.0f} m (bottom = you, P)\n"
            + "\n".join(f"{zmax * (rows - 1 - i) / (rows - 1) / 100:5.1f}m |{l}" for i, l in enumerate(lines)))


def _speed(g: Group, ctx: SceneCtx, dist: float, sp_scale: float) -> float:
    enemy = min(RUN, max(200.0, dist * math.radians(ctx.strafe_speed)))
    v = {"wide_swing": RUN, "run_through": RUN, "jiggle": RUN, "bounce": 520.0, "approach": WALK}.get(g.behavior, enemy)
    return 0.0 if g.behavior == "still" else min(RUN * 1.25, v * sp_scale)


def _exposure_ms(g: Group, lifetime: float | None) -> float:
    base = {"jiggle": 300.0, "wide_swing": 900.0, "run_through": 1100.0}.get(g.behavior, 2500.0)
    e = base if g.behavior in NEEDS_COVER else 2500.0 * max(0.3, g.visible)
    return min(e, lifetime) if lifetime else e


def estimate(lay: Layout, ctx: SceneCtx, scale: float) -> dict:
    """Expected success per simulated player at this adaptive scale (a heuristic, ADR 0019):
    time = reaction + Fitts movement time vs the exposure; hit = a 2D Gaussian aim error
    (wider on a moving target) inside the head's angular radius."""
    plan = lay.plan
    sp_scale = _f(plan.get("speed_scale"), 1.0) * speed_mult(scale)
    lifetime = _f(plan.get("lifetime_ms"))
    if lifetime:
        lifetime *= life_mult(scale)
    out = {}
    for name, p in SIM_PLAYERS.items():
        rates = []
        for g in lay.groups:
            dist = g.distance or ctx.distance
            r_cm = (AGENT_HEAD_R if g.model != "ball" else BALL_R) * scale * _f(plan.get("size_scale"), 1.0)
            if g.model == "agent" and not plan.get("headshot_only"):
                r_cm *= 1.6  # the body counts too (4 hits): an easier target overall
            r = math.degrees(math.atan2(r_cm, dist))
            w = math.degrees(_speed(g, ctx, dist, sp_scale) / dist)
            # one edge can be pre-aimed: the flick is the last few degrees
            flick = 3.0 if g.kind == "edge" else max(
                2.0, sorted(abs(math.degrees(math.atan2(x, z))) for x, _, z in g.spawns)[len(g.spawns) // 2])
            mt = p["a"] + p["b"] * math.log2(flick / (2 * r) + 1)
            exp_ms = _exposure_ms(g, lifetime)
            if g.behavior in NEEDS_COVER:
                exp_ms /= speed_mult(scale)  # slower peeks stay out longer
            t_ok = 1 / (1 + math.exp(-(exp_ms - p["rt"] - mt) / 90))
            sigma = p["sigma"] * (1 + w / 25)
            hit = 1 - math.exp(-(r * r) / (2 * sigma * sigma))
            # a jiggler peeks several times before it goes away
            tries = {"jiggle": 3, "wide_swing": 1.5}.get(g.behavior, 1)
            rates.append(1 - (1 - t_ok * hit) ** tries)
        out[name] = round(sum(rates) / len(rates), 2) if rates else 0.0
    return out


def speed_mult(scale: float) -> float:
    """The bots' speed at this adaptive scale (the engine applies the same, sce.ts)."""
    return min(1.3, max(0.6, 1.3 - 0.4 * (scale - 0.8)))


def life_mult(scale: float) -> float:
    return 0.7 + 0.3 * scale


# ---------------------------------------------------------------- compile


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


@dataclass
class Built:
    sce: dict
    meta: dict  # the PhaseSpec fields the analysis reads (interaction, radiusDeg, targets, motion, box, adaptive)
    rules: str  # one line for the player
    plan: dict = field(default_factory=dict)
    estimate: dict = field(default_factory=dict)


def _describe(lay: Layout) -> tuple[str, str]:
    """The groups in words, EN and PT."""
    en, pt = [], []
    names = {s.id: s.type for s in lay.solids}
    # the n-th structure of its type, as the player would count them ("wall 2"), or just "the wall"
    nth: dict[str, str] = {}
    for typ in set(names.values()):
        ids = [s.id for s in lay.solids if s.type == typ]
        for i, sid in enumerate(ids):
            nth[sid] = "" if len(ids) == 1 else f" {i + 1}"
    for g in lay.groups:
        typ = names.get(g.ref, "") if g.ref else ""
        word_pt, art = STRUCT_PT.get(typ, (typ, "de"))
        ref_pt = f"{art} {word_pt}{nth.get(g.ref, '')}" if g.ref else ""
        ref_en = f"the {STRUCT_EN.get(typ, typ)}{nth.get(g.ref, '')}" if g.ref else ""
        side = g.anchor.get("side", "")
        many = g.count > 1
        who_en = f"{g.count} {MODELS_EN_PL[g.model]}" if many else f"one {g.model}"
        en.append(f"{who_en} {BEHAVIORS_EN_SHORT[g.behavior][1 if many else 0]} "
                  + ANCHOR_EN[g.kind].format(side=side, ref=ref_en))
        fem = g.model in ("head", "ball")  # "cabeça", "bola": "uma cabeça parada"
        verb_pt = (BEHAVIORS_PT_PL if many else BEHAVIORS_PT)[g.behavior]
        if fem and g.behavior == "still":
            verb_pt = "paradas" if many else "parada"
        who_pt = (f"{g.count} {MODELS_PT_PL[g.model]} {verb_pt}" if many else
                  f"{'uma' if fem else 'um'} {MODELS_PT[g.model]} {verb_pt}")
        pt.append(f"{who_pt} "
                  + ANCHOR_PT[g.kind].format(side_pt={"left": "esquerda", "right": "direita"}.get(side, ""), ref=ref_pt))
    return "; ".join(en), "; ".join(pt)


def compile_scene(scene: dict, ctx: SceneCtx, duration_s: float = 30.0) -> Built:
    """A scene (a plan, or a legacy layout) -> (compact .sce map, phase metadata, a rule line)."""
    lay = layout(scene, ctx)
    if lay.problems:
        raise SceneError("; ".join(lay.problems))
    plan = lay.plan
    track = plan.get("interaction") == "track"
    size = _f(plan.get("size_scale"), 1.0)
    sp_scale = _f(plan.get("speed_scale"), 1.0)
    switch_s = max(0.18, min(1.6, ctx.switch_ms / 1000.0))
    lifetime = _f(plan.get("lifetime_ms"))
    life = lifetime / 1000.0 if lifetime else None
    lr = (max(0.15, 0.6 * switch_s), min(2.2, 1.4 * switch_s))

    brushes: list[dict] = []
    for s in lay.solids:
        for b in s.boxes:
            brushes.append(box(*b))
        if s.type == "platform":
            # invisible rails on the edges keep a strafing bot on top
            for ex in (s.x0, s.x1):
                brushes.append(box(ex - 4, ex + 4, s.h, s.h + 80, s.z0, s.z1, color=-2, shots=False))
    profiles: dict[str, dict] = {}
    spawns: list[list] = []
    slots: list[dict] = []
    max_d, max_yaw, top = 0.0, 0.0, AGENT_HEAD_Y
    speeds = []
    for g in lay.groups:
        dist = g.distance or ctx.distance
        speed = _speed(g, ctx, dist, sp_scale)
        speeds.append(math.degrees(speed / dist) if speed else 0.0)
        if g.model == "agent":
            hr = AGENT_HEAD_R * size
            ch = _char(f"Agent{g.i + 1}", shape="Humanoid", radius=AGENT_RADIUS * size, height=AGENT_BODY_H,
                       head_r=hr, head_off=AGENT_HEAD_OFF - (hr - AGENT_HEAD_R), health=AGENT_HP, speed=speed,
                       jump=420.0 if g.behavior == "strafe_jump" else 0.0, life=life,
                       crouch=AGENT_CROUCH_H if g.behavior == "crouch_spam" else None)
        elif g.model == "head":
            hr = AGENT_HEAD_R * size
            h = 4.0
            ch = _char(f"Head{g.i + 1}", shape="Cylindrical", radius=2.0, height=h, head_r=hr,
                       head_off=AGENT_HEAD_Y - h - 0.5 - hr, health=AGENT_HP, speed=speed, gravity=0.0, life=life)
        else:
            br = BALL_R * size
            ch = _char(f"Ball{g.i + 1}", shape="Spheroid", radius=br, height=2 * br, head_r=0.0, head_off=0.0,
                       health=AGENT_HP, speed=speed, gravity=1.0 if g.behavior == "bounce" else 0.0,
                       jump=560.0 if g.behavior == "bounce" else 0.0, life=life, respawn=(0.0, 0.15),
                       )
            ch["spawnOffset"] = 0.0 if g.behavior == "bounce" else 90.0  # a still ball floats at chest height
        if not life:
            ch["life"] = {"wide_swing": 2.6, "jiggle": 3.2, "run_through": 3.0}.get(g.behavior)
        dodge_for = {
            "still": None,
            "adad": _dodge(lr_time=lr),
            "crouch_spam": _dodge(lr_time=lr, crouch=0.45),
            "strafe_jump": _dodge(lr_time=lr, jump=0.35),
            "bounce": _dodge(lr_time=(0.2, 0.5), jump=0.6, alternate=False),
            "approach": _dodge(lr_time=lr, fb=True),
            "jiggle": _dodge(lr_time=(0.12, 0.26), pause=(0.0, 0.12), first_dir=g.first_dir),
            "wide_swing": _dodge(lr_time=(0.35, 0.7), pause=(0.18, 0.5), first_dir=g.first_dir),
            "run_through": _dodge(lr_time=(6.0, 6.0), first_dir=g.first_dir, alternate=False),
        }
        if g.kind in ("opening", "on") and g.behavior in ("adad", "crouch_spam", "jiggle"):
            short = (0.12, 0.3)  # small strafes inside a window or on a platform
            dodge_for.update(adad=_dodge(lr_time=short), crouch_spam=_dodge(lr_time=short, crouch=0.5),
                             jiggle=_dodge(lr_time=(0.1, 0.2)))
        names = []
        if g.kind == "behind" and g.behavior in NEEDS_COVER | {"adad", "crouch_spam", "strafe_jump"}:
            # each leaves by the nearer edge of what it hides behind
            sx = next((s for s in lay.solids if s.id == g.ref), None)
            cx = (sx.x0 + sx.x1) / 2 if sx else 0.0
            for sgn in (-1, 1):
                nm = f"G{g.i + 1}{'L' if sgn < 0 else 'R'}"
                dd = dict(dodge_for[g.behavior] or _dodge(lr_time=lr))
                if g.behavior in NEEDS_COVER:
                    dd["firstDir"] = sgn
                profiles[nm] = _profile(nm, dict(ch), dd)
                names.append(nm)
                for x, y, z in g.spawns:
                    if (x - cx) * sgn >= 0:
                        spawns.append([round(x, 1), round(y, 1), round(z, 1), 180.0, {"only": [nm]}])
        else:
            nm = f"G{g.i + 1}"
            profiles[nm] = _profile(nm, ch, dodge_for[g.behavior])
            names.append(nm)
            for x, y, z in g.spawns:
                spawns.append([round(x, 1), round(y, 1), round(z, 1), 180.0, {"only": [nm]}])
        for _ in range(g.count):
            slots.append({"profiles": names, "random": True, "lives": 0, "team": 2})
        for x, y, z in g.spawns:
            max_d = max(max_d, z)
            max_yaw = max(max_yaw, abs(math.degrees(math.atan2(x, z))))
            top = max(top, _head_y(g.model, y))
        for p in g.platforms:
            brushes.append(box(*p))
    for s in lay.solids:
        max_d = max(max_d, s.z1)
    depth = max_d + 300
    half_w = max(1500.0, depth * math.tan(math.radians(min(80.0, max_yaw + 20))))
    brushes = floor_and_backdrop(depth, half_w) + brushes

    # ----- the weapon and the scoring
    models = {g.model for g in lay.groups}
    if track:
        hold_ms = 900.0 + 900.0 * ctx.level
        for p in profiles.values():
            p["char"]["health"] = hold_ms / 10.0
            p["char"]["regen"] = 25.0
            p["char"]["regenDelay"] = 0.35
        weapon = {"name": "Beam", "type": "Hitscan", "auto": True, "category": "FullyAuto", "shots": 1, "damage": 1.0,
                  "between": 0.01, "delay": 0.0, "pierces": False, "headshot": True, "headMult": 1.5,
                  "speed": 100.0, "gravity": 0.0, "projRadius": 0.01, "explosive": False, "selfDamage": 0.0,
                  "range": 1e6, "bodyMult": 0.0 if plan.get("headshot_only") else 1.0}
    else:
        weapon = {"name": "Rifle", "type": "Hitscan", "auto": False, "category": "SemiAuto", "shots": 1,
                  "damage": RIFLE["damage"], "between": RIFLE["between"], "delay": 0.0, "pierces": False,
                  "headshot": True, "headMult": RIFLE["head"], "legMult": RIFLE["legs"],
                  "bodyMult": 0.0 if plan.get("headshot_only") else 1.0, "speed": 100.0, "gravity": 0.0,
                  "projRadius": 0.01, "explosive": False, "selfDamage": 0.0, "range": 1e6}
        if models == {"ball"}:
            weapon["damage"] = AGENT_HP  # one click pops it
            weapon["headshot"] = False
    scoring = plan.get("scoring", "kills")
    sce = {
        "format": 1, "id": "", "name": plan.get("name") or "Lakaim scene", "description": "", "authors": "Lakaim",
        "timelimit": float(duration_s), "timescale": 1.0, "lakaim": True,
        "score": {"perKill": 0.0 if track else 1.0, "perDamage": 0.01 if track else 0.0, "perTime": 0.0,
                  "multAccuracy": scoring == "accuracy", "multDamageEff": False, "multKillEff": False, "toWin": 1.0},
        "invincibleBots": False,
        "player": {"char": _char("Player", shape="Cylindrical", radius=30.0, height=PLAYER_H, head_r=0.0,
                                 head_off=0.0, health=100.0, speed=0.0) | {"camera": [0.0, 0.0, PLAYER_CAMERA_Z]},
                   "weapon": weapon},
        "profiles": profiles, "slots": slots,
        "map": {"scale": 1.0, "brushes": brushes, "playerSpawns": [[0.0, 0.0, 0.0, 0.0]], "botSpawns": spawns},
        "notes": [], "outline": plan.get("outline"),
        # the engine scales each new bot by the staircase value (width, head, speed, lifetime)
        "adapt": {"speed": [1.3, 0.4, SCALE_MIN, 0.6], "life": [0.7, 0.3]},
    }
    sce["id"] = "scene-" + hashlib.sha1(json.dumps([plan, round(ctx.distance)], sort_keys=True, default=str)
                                        .encode()).hexdigest()[:10]
    dists = sorted(g.distance or ctx.distance for g in lay.groups)
    d_med = dists[len(dists) // 2]
    r_main = AGENT_HEAD_R if models != {"ball"} else BALL_R
    radius_deg = math.degrees(math.atan2(r_main * size, d_med))
    ang_speed = max(speeds) if speeds else 0.0
    motion = ({"kind": "static"} if not ang_speed else
              {"kind": "strafe", "speed": round(ang_speed, 1), "minMs": int(lr[0] * 1000), "maxMs": int(lr[1] * 1000),
               "bob": 0})
    pitch = max(6.0, math.degrees(math.atan2(top - EYE_Y, max(300.0, d_med * 0.7))) + 4,
                math.degrees(math.atan2(EYE_Y, max(300.0, d_med * 0.6))))
    start = ctx.start_scale
    timeout = int(min(3500, max(1500, (lifetime or 2500) * life_mult(start))))
    adaptive = {"param": "scale", "start": start, "min": SCALE_MIN, "max": SCALE_MAX, "harderIs": "down",
                "step": 1.15, "fineStep": 1.06, "fineAfter": 4, "upAfter": 2, "trialTimeoutMs": timeout}
    meta = {"interaction": "track" if track else "click", "targets": sum(g.count for g in lay.groups),
            "radiusDeg": round(radius_deg, 3), "hpMs": 0,
            "box": {"yaw": round(min(85.0, max_yaw + 6), 1), "pitch": round(min(60.0, pitch), 1)},
            "minSpawnSepDeg": 0.0, "motion": motion, "accuracyWeighted": scoring == "accuracy" or None,
            "lifetimeMs": int(lifetime) if lifetime else None, "adaptive": adaptive}
    from .i18n import t

    en, pt = _describe(lay)
    rule = t(f"{en}; at ~{d_med / 100:.0f} m"
             + ("; only headshots count" if plan.get("headshot_only") else "")
             + ("; misses cut the score" if scoring == "accuracy" else "")
             + (f"; each one is gone after {int(lifetime)} ms" if lifetime else "")
             + "; the bots get bigger or smaller with how you do",
             f"{pt}; a ~{d_med / 100:.0f} m"
             + ("; só headshot conta" if plan.get("headshot_only") else "")
             + ("; errar reduz os pontos" if scoring == "accuracy" else "")
             + (f"; cada um some depois de {int(lifetime)} ms" if lifetime else "")
             + "; os bots crescem ou diminuem conforme você joga")
    est = {"at_start": estimate(lay, ctx, start), "easiest": estimate(lay, ctx, SCALE_MAX),
           "hardest": estimate(lay, ctx, SCALE_MIN)}
    return Built(sce=sce, meta={k: v for k, v in meta.items() if v is not None}, rules=rule, plan=plan, estimate=est)


def preview(scene: dict, ctx: SceneCtx) -> dict:
    """What the agent sees of its drawing: the problems, or the top view, each group's
    distance, head size, speed, visibility and the expected success of simulated players."""
    lay = layout(scene, ctx)
    if lay.problems:
        return {"ok": False, "problems": lay.problems,
                **({"top_view": top_view(lay)} if lay.solids or lay.groups else {})}
    b = compile_scene(scene, ctx)
    groups = []
    for g in lay.groups:
        dist = g.distance or ctx.distance
        yaws = [math.degrees(math.atan2(x, z)) for x, _, z in g.spawns]
        pitches = [math.degrees(math.atan2(_head_y(g.model, y) - EYE_Y, math.hypot(x, z))) for x, y, z in g.spawns]
        groups.append({
            "group": g.i + 1, "who": f"{g.count} × {g.model} {g.behavior}",
            "from": ANCHOR_EN[g.kind].format(side=g.anchor.get("side", ""), ref=g.ref or ""),
            "distance_m": round(dist / 100, 1),
            "yaw_deg": [round(min(yaws), 1), round(max(yaws), 1)], "pitch_deg": [round(min(pitches), 1), round(max(pitches), 1)],
            "head_deg_at_start": round(math.degrees(math.atan2(AGENT_HEAD_R * ctx.start_scale, dist)), 2),
            "speed_deg_s": round(math.degrees(_speed(g, ctx, dist, _f(lay.plan.get("speed_scale"), 1.0)) / dist), 1),
            "head_visible": f"{round(100 * g.visible)}% of the sampled positions",
        })
    return {"ok": True, "top_view": top_view(lay), "groups": groups, "trains": list(trains(scene, ctx)),
            "transfer": is_transfer(scene, ctx), "adaptive_start_scale": ctx.start_scale,
            "expected_success": b.estimate,
            "note": "success = a simulated player kills a bot in time; the phase adapts toward ~70%, so aim for "
                    "beginner ≥ 0.3 at 'easiest' and good ≤ 0.9 at 'hardest'"}


def playable(b: Built) -> list[str]:
    """The playability gate: refuse what even the easiest end cannot make playable for a beginner."""
    e = b.estimate
    if e and e["easiest"]["beginner"] < 0.2:
        return [f"too hard even when it adapts down: a simulated beginner gets {e['easiest']['beginner']:.0%} at the "
                "easiest (needs ≥ 20%) — give more exposure (bigger openings, longer lifetime), fewer bots, slower "
                "behaviors or a closer distance"]
    return []


def card() -> dict:
    """What the generator agent sees about scenes."""
    return {"structures": STRUCTURE_TYPES, "anchors": ANCHORS, "models": MODELS, "behaviors": BEHAVIORS,
            "styles": STYLES, "cover_behaviors": sorted(NEEDS_COVER)}
