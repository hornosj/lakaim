"""Composed scenarios: a drill of 1 to 3 phases, ≤ 60 s, built for the player's
technique gaps (ADR 0016, step 5).

Division of labour:
- the LLM (the generator agent) DECIDES the plan: HOW MANY phases (1 to 3, from the
  data: one dominant gap is one focused phase), which blocks from `BLOCKS`, the
  technique each one attacks, the reason (a number from the recording) and the KovaaK's
  map that inspired it;
- this module COMPUTES the numbers from the match (head size, strafe speed and rhythm,
  reaction, the duel angles) and VALIDATES the plan: 1 to 3 phases, the seconds
  within the range for that count, ≤ 60 s total, with more than one phase the last
  one a transfer block, no block twice, and not the same plan as one of the player's
  recent composed scenarios (novelty).

A block is a parametric phase recipe, written once and tested; the variety comes from
combining them for each player, not from free-form parameters the model would invent.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from typing import Callable

import numpy as np

from . import scenes, techniques
from .i18n import t

# The texts the player reads, in Portuguese (the phase is saved in the language of the
# request that generated it: the generator runs inside that request)
NAME_PT = {
    "Stop on it": "Pare no alvo", "Tight cluster": "Grupo apertado", "Gone if you wait": "Sumiu se esperar",
    "Head height": "Altura da cabeça", "On the head line": "Na linha da cabeça", "Your duels": "Seus duelos",
    "Your angles, fast": "Seus ângulos, rápido", "Ride the strafe": "Cole no strafe", "Read the turn": "Leia a virada",
    "Light hand": "Mão leve", "Across the wall": "De ponta a ponta",
    "Long flick, hard stop": "Flick longo, parada seca", "Hold it lightly": "Segure leve",
    "All the way across": "De um lado ao outro", "Glide between them": "Deslize entre eles",
    "Stop on their heads": "Pare na cabeça deles", "Two peekers": "Dois no peek",
}
WHAT_PT = {
    "micro_static": "um alvo minúsculo parado bem perto da mira (um ajuste curtinho); errar reduz os pontos",
    "cluster_precise": "três alvos minúsculos parados, juntos numa área pequena; errar reduz os pontos",
    "timed_flicks": "um alvo parado longe do anterior que some se você demorar (pouco mais que o dobro do seu tempo de reação)",
    "vertical_heads": "duas cabeças paradas em alturas bem diferentes; o flick precisa chegar na altura certa",
    "head_line": "cabeças que aparecem por um instante numa linha horizontal na altura da cabeça, perto da mira",
    "strafe_heads": "cabeças nos ângulos dos seus duelos, fazendo strafe na velocidade e no ritmo dos seus inimigos; o tamanho se adapta até a cabeça real",
    "duel_flicks": "cabeças paradas onde seus inimigos apareceram na partida; somem se você demorar (umas três reações); errar reduz os pontos",
    "strafe_track": "segure o tiro numa cabeça que faz strafe mais rápido que os seus inimigos, com trocas de lado curtas",
    "reactive_track": "segure o tiro num alvo que muda de direção de repente",
    "smooth_small": "segure o tiro num alvo pequeno deslizando em curvas lentas: um movimento contínuo e leve",
    "wide_switch": "três alvos distantes que precisam de um tiro segurado curto: chegue em cada um de uma vez",
    "far_stop": "um alvo pequeno parado longe da mira: o flick longo tem que parar exatamente nele; errar reduz os pontos",
    "hold_tiny": "segure o tiro num alvo minúsculo que quase não se mexe: fique nele com a mão solta, sem apertar",
    "long_flicks": "um alvo que pula de um lado ao outro da parede e some se você hesitar: cubra a distância de uma vez",
    "light_switch": "cinco alvos pequenos parados que morrem com um tiro segurado curto: deslize de um para o outro sem apertar",
    "duel_brake": "cabeças pequenas paradas nos ângulos dos seus duelos, onde só a cabeça conta e errar reduz os pontos: pare nela",
    "peek_switch": "duas cabeças nos ângulos dos seus duelos ao mesmo tempo, cada uma morre com um tiro segurado curto: pegue uma e deslize para a outra",
}
TECH_PT = {
    "reaction": "reação", "flick_start": "início do flick", "braking": "frenagem", "commit": "comprometer o flick",
    "micro": "microajuste", "shot_timing": "timing do tiro", "vertical": "controle vertical",
    "placement": "crosshair placement", "strafe_follow": "acompanhar strafe", "grip": "pegada leve (fluidez)",
    "smooth_tracking": "tracking suave", "switching": "troca de alvo", "arm_control": "controle de braço",
}

MAX_PHASES = 3
MAX_TOTAL_S = 60
# seconds per phase, by how many phases the drill has
PHASE_S = {1: (30, 60), 2: (15, 45), 3: (10, 30)}
NOVELTY_WINDOW = 5  # a plan may not repeat any of the player's last 5 composed scenarios


@dataclass(frozen=True)
class Ctx:
    """What the blocks need from the match, already measured (recording.py)."""

    head_r: float  # median head radius (°)
    strafe_speed: float  # median enemy speed (°/s)
    switch_ms: float  # typical time between the enemies' side switches
    reaction_ms: float
    flick_deg: float  # median distance from the crosshair to the head at the appearance
    offsets: list  # duel angles relative to the crosshair, mirrored: [[yaw, pitch], ...]
    level: float = 0.5  # lakaim.skill: 0 = beginner, 1 = elite (from the deathmatch; scales the scenes)
    start_shift: float = 0.0  # the scenes start bigger (+) or smaller (-) after the player's last drills

    def scene_ctx(self) -> scenes.SceneCtx:
        return scenes.SceneCtx(head_r=self.head_r, strafe_speed=self.strafe_speed, switch_ms=self.switch_ms,
                               reaction_ms=self.reaction_ms, flick_deg=self.flick_deg, offsets=self.offsets,
                               level=self.level, start_shift=self.start_shift)


def context(duels: list[dict], level: float = 0.5, start_shift: float = 0.0) -> Ctx:
    ds = [d for d in duels if d.get("flick_deg") is not None]
    med = lambda k, default: float(np.median([d[k] for d in ds if d.get(k) is not None])) if any(d.get(k) is not None for d in ds) else default  # noqa: E731
    seg = [d["duration_ms"] / (d["enemy_reversals"] + 0.5) for d in ds if d.get("enemy_reversals")]
    rts = [d["reaction_ms"] for d in ds if d.get("reaction_ms") is not None and not d.get("anticipated")]
    offsets = []
    for d in ds:
        y, p = round(d["offset_yaw"], 2), round(d["head_offset_pitch"], 2)
        if abs(y) <= 33 and abs(p) <= 12:  # inside the transfer blocks' area (35° × 14°)
            offsets += [[y, p], [-y, p]]
    return Ctx(
        head_r=float(np.clip(med("head_radius_deg", 0.3), 0.15, 1.2)),
        strafe_speed=float(np.clip(med("enemy_speed_deg_s", 10.0), 4.0, 60.0)),
        switch_ms=float(np.clip(np.median(seg) if seg else 900.0, 250.0, 2000.0)),
        reaction_ms=float(np.clip(np.median(rts) if rts else 250.0, 150.0, 450.0)),
        flick_deg=float(np.clip(med("flick_deg", 5.0), 1.5, 25.0)),
        offsets=offsets,
        level=float(np.clip(level, 0.0, 1.0)),
        start_shift=float(np.clip(start_shift, -0.6, 0.8)),
    )


def _phase(name, interaction, radius, motion, box, targets=1, hp_ms=0, sep=0.0, **mech) -> dict:
    return {"name": t(name, NAME_PT.get(name, name)), "interaction": interaction, "targets": targets, "radiusDeg": round(radius, 3),
            "hpMs": hp_ms, "box": {"yaw": round(box[0], 1), "pitch": round(box[1], 1)}, "minSpawnSepDeg": sep,
            "motion": motion, **{k: v for k, v in mech.items() if v is not None}}


def _adaptive_radius(r: float) -> dict:
    # the same staircase as the generated scenario: start big, shrink every two hits toward the real head
    return {"param": "radius", "start": round(float(np.clip(r * 3.0, 0.8, 2.4)), 3), "min": round(max(0.2, r * 0.8), 3),
            "max": 3.5, "harderIs": "down", "step": 1.15, "fineStep": 1.06, "fineAfter": 4, "upAfter": 2,
            "trialTimeoutMs": 2500}


@dataclass(frozen=True)
class Block:
    id: str
    what: str  # one line for the agent
    trains: tuple[str, ...]
    mechanics: tuple[str, ...]  # in the kvk_maps MECHANICS vocabulary
    transfer: bool  # Valorant-like: may close the drill
    build: Callable[[Ctx], dict]
    scene: dict | None = None  # a scene block: the recipe it compiles (scenes.py)


BLOCKS: tuple[Block, ...] = (
    Block("micro_static", "one tiny still target in a ring 2–8° around the crosshair; misses cut the score",
          ("braking", "micro", "shot_timing"), ("static", "spawn_near_crosshair", "accuracy_score", "tiny_target"), False,
          lambda c: _phase("Stop on it", "click", max(0.4, 1.6 * c.head_r), {"kind": "static"}, (20, 10),
                           spawnNear={"minDeg": 2.0, "maxDeg": round(max(6.0, min(c.flick_deg, 10.0)), 1)},
                           accuracyWeighted=True)),
    Block("cluster_precise", "three tiny still targets packed in a small area; misses cut the score",
          ("micro", "braking", "shot_timing", "switching"), ("static", "tight_cluster", "multiple_targets", "accuracy_score"), False,
          lambda c: _phase("Tight cluster", "click", max(0.35, 1.4 * c.head_r), {"kind": "static"}, (8, 5), targets=3,
                           sep=1.5, accuracyWeighted=True)),
    Block("timed_flicks", "one still target far from the last that vanishes if not hit in time (about 2.3× the reaction)",
          ("reaction", "commit", "flick_start"), ("static", "timed_targets", "wide_spread"), False,
          lambda c: _phase("Gone if you wait", "click", max(0.55, 2.0 * c.head_r), {"kind": "static"}, (30, 10), sep=10.0,
                           lifetimeMs=int(np.clip(2.3 * c.reaction_ms, 450, 900)))),
    Block("vertical_heads", "two still heads at very different heights; the flick has to land at the right height",
          ("vertical", "flick_start"), ("static", "vertical_spread", "multiple_targets", "accuracy_score"), False,
          lambda c: _phase("Head height", "click", max(0.45, 1.6 * c.head_r), {"kind": "static"}, (18, 14), targets=2,
                           sep=7.0, accuracyWeighted=True)),
    Block("head_line", "heads that appear for a moment along one horizontal line at head height, close to the crosshair",
          ("placement", "vertical", "reaction"), ("static", "timed_targets"), False,
          lambda c: _phase("On the head line", "click", max(0.45, 1.5 * c.head_r), {"kind": "static"}, (25, 1.5), sep=3.0,
                           lifetimeMs=int(np.clip(3.0 * c.reaction_ms, 600, 1200)),
                           spawn={"kind": "offsets", "offsets": [[o[0], 0.0] for o in c.offsets if abs(o[0]) <= 23] or [[4, 0], [-4, 0]], "jitterDeg": 1.0})),
    Block("strafe_heads", "heads at the angles of your duels, strafing at your enemies' speed and rhythm; size adapts toward the real head",
          ("strafe_follow", "shot_timing", "placement"), ("strafe", "head_hitbox"), False,
          lambda c: {**_phase("Your duels", "click", c.head_r,
                              {"kind": "strafe", "speed": round(c.strafe_speed, 1), "minMs": int(max(200, 0.6 * c.switch_ms)),
                               "maxMs": int(min(2500, 1.4 * c.switch_ms)), "bob": 0}, (35, 14),
                              spawn={"kind": "offsets", "offsets": c.offsets or [[5, 0], [-5, 0]], "jitterDeg": 1.5}),
                     "adaptive": _adaptive_radius(c.head_r)}),
    Block("duel_flicks", "still heads at the angles of your duels that vanish after about 3× your reaction; misses cut the score",
          ("shot_timing", "reaction", "placement", "commit", "flick_start"), ("static", "timed_targets", "head_hitbox"), False,
          lambda c: _phase("Your angles, fast", "click", max(0.45, 1.8 * c.head_r), {"kind": "static"}, (35, 14),
                           lifetimeMs=int(np.clip(3.0 * c.reaction_ms, 600, 1200)), accuracyWeighted=True,
                           spawn={"kind": "offsets", "offsets": c.offsets or [[5, 0], [-5, 0]], "jitterDeg": 1.5})),
    Block("strafe_track", "hold the fire on one head strafing faster than your enemies, with short side switches",
          ("strafe_follow", "smooth_tracking", "grip"), ("strafe", "tracking_score"), False,
          lambda c: _phase("Ride the strafe", "track", max(0.7, 2.5 * c.head_r),
                           {"kind": "strafe", "speed": round(min(60.0, 1.5 * c.strafe_speed + 8), 1),
                            "minMs": int(max(200, 0.5 * c.switch_ms)), "maxMs": int(min(1600, 1.1 * c.switch_ms)), "bob": 1.0},
                           (25, 8))),
    Block("reactive_track", "hold the fire on a target that changes direction abruptly",
          ("strafe_follow", "smooth_tracking", "reaction"), ("reactive_dodge", "tracking_score"), False,
          lambda c: _phase("Read the turn", "track", 0.9, {"kind": "erratic", "speed": 28.0, "minMs": 250, "maxMs": 650},
                           (25, 10))),
    Block("smooth_small", "hold the fire on a small target gliding on slow curves: one continuous, light movement",
          ("smooth_tracking", "grip", "micro"), ("tracking_score", "tiny_target"), False,
          lambda c: _phase("Light hand", "track", 0.55, {"kind": "smooth", "speed": 14.0, "turn": 90}, (18, 8))),
    Block("wide_switch", "three targets far apart that need a short hold to die: reach each one in one go",
          ("switching", "arm_control", "commit"), ("multi_hit", "wide_spread", "multiple_targets"), False,
          lambda c: _phase("Across the wall", "hold-kill", 1.0, {"kind": "static"}, (45, 12), targets=3, hp_ms=180,
                           sep=18.0)),
    Block("far_stop", "one small still target 25–40° away: the long flick has to stop exactly on it; misses cut the score",
          ("braking", "commit", "arm_control"), ("static", "wide_spread", "accuracy_score"), False,
          lambda c: _phase("Long flick, hard stop", "click", max(0.5, 1.8 * c.head_r), {"kind": "static"}, (40, 12),
                           sep=24.0, accuracyWeighted=True)),
    Block("hold_tiny", "hold the fire on a tiny target that barely drifts: stay on it with a loose hand, no squeezing",
          ("grip", "micro"), ("tracking_score", "tiny_target"), False,
          lambda c: _phase("Hold it lightly", "track", max(0.35, 1.3 * c.head_r), {"kind": "smooth", "speed": 3.0, "turn": 60},
                           (10, 6))),
    Block("long_flicks", "one target that jumps across the wall and vanishes if you hesitate: cover the distance in one go",
          ("commit", "flick_start", "arm_control", "reaction"), ("static", "timed_targets", "wide_spread"), False,
          lambda c: _phase("All the way across", "click", max(0.6, 2.0 * c.head_r), {"kind": "static"}, (40, 10), sep=30.0,
                           lifetimeMs=int(np.clip(3.0 * c.reaction_ms, 700, 1300)))),
    Block("light_switch", "five small still targets that die with a short hold: glide from one to the next without squeezing",
          ("grip", "switching", "micro"), ("multi_hit", "multiple_targets", "tight_cluster"), False,
          lambda c: _phase("Glide between them", "hold-kill", max(0.5, 1.6 * c.head_r), {"kind": "static"}, (22, 9),
                           targets=5, hp_ms=120, sep=5.0)),
    Block("duel_brake", "small still heads at the angles of your duels where only the head counts and misses cut the score: stop on it",
          ("braking", "micro", "shot_timing", "vertical"), ("static", "head_hitbox", "accuracy_score", "tiny_target"), False,
          lambda c: _phase("Stop on their heads", "click", max(0.35, 1.4 * c.head_r), {"kind": "static"}, (35, 14),
                           accuracyWeighted=True,
                           spawn={"kind": "offsets", "offsets": c.offsets or [[5, 0], [-5, 0]], "jitterDeg": 1.0})),
    Block("peek_switch", "two heads at the angles of your duels at once, each dying with a short hold: take one, glide to the other",
          ("switching", "grip", "commit"), ("multi_hit", "multiple_targets", "head_hitbox"), False,
          lambda c: _phase("Two peekers", "hold-kill", max(0.5, 1.6 * c.head_r), {"kind": "static"}, (35, 14), targets=2,
                           hp_ms=150, sep=4.0,
                           spawn={"kind": "offsets", "offsets": c.offsets or [[5, 0], [-5, 0]], "jitterDeg": 1.5})),
)


def with_seed(scene: dict) -> dict:
    """A layout-style scene (a block recipe, or the agent's {layout, ...}) gets a fresh seed,
    so its generator draws a different plan every time; a drawn plan is kept as it is."""
    if "structures" in scene or "groups" in scene or "seed" in scene:
        return scene
    import random

    return {**scene, "seed": random.randrange(1 << 30)}


def scene_phase(c: Ctx, scene: dict, name: str) -> dict:
    """A phase built from a scene (humanoids, walls): the compiled map and what the analysis reads.
    Refused when even its easiest adaptive end is unplayable for a beginner (scenes.playable)."""
    # a generated (seeded) layout that comes out unplayable or blocked is drawn again
    seeded = "seed" in scene and "structures" not in scene and "groups" not in scene
    tries = 8 if seeded else 1
    for k in range(tries):
        sc = {**scene, "seed": scene["seed"] + 7919 * k} if seeded and k else scene
        try:
            built = scenes.compile_scene(sc, c.scene_ctx())
        except scenes.SceneError:
            if k == tries - 1:
                raise
            continue
        bad = scenes.playable(built)
        if not bad:
            break
        if k == tries - 1:
            raise scenes.SceneError("; ".join(bad))
    return {"name": t(name, NAME_PT.get(name, name)), **built.meta, "scene": built.sce, "rule": built.rules,
            "plan": built.plan, "estimate": built.estimate}


def _scene_block(id: str, name: str, what: str, scene: dict) -> Block:
    return Block(id, what, scenes.trains(scene), (f"layout:{scene['layout']}", f"behavior:{scene['behavior']}",
                                                  f"model:{scene.get('model', 'agent')}"),
                 scenes.is_transfer(scene) and scenes.moving_agents(scene),
                 lambda c, sc=scene, n=name: scene_phase(c, with_seed(sc), n), scene)


# Scene recipes from docs/research/scenario-archetypes.md (F, G): Valorant-like agents in a layout.
# The agent can also describe its own scene (`scene` in a phase) from the same vocabulary.
SCENE_BLOCKS: tuple[Block, ...] = (
    _scene_block("wide_swings", "Wide swings", "2-3 agents wide-swing across an opening between two walls at your duel "
                 "distance: they run out, stop, go back", {"layout": "doorway", "behavior": "wide_swing", "bots": 2}),
    _scene_block("wall_jiggle", "Jiggle at the edge", "one agent jiggle-peeks from a wall edge: short fast peeks; "
                 "only shoot when the head is out", {"layout": "cover_edge", "behavior": "jiggle", "bots": 1}),
    _scene_block("adad_duel", "ADAD duel", "one agent strafing A-D-A-D in the open at your enemies' speed; only "
                 "headshots count and misses cut the score", {"layout": "open", "behavior": "adad", "bots": 1, "headshot_only": True,
                                                  "scoring": "accuracy"}),
    _scene_block("crouch_duel", "Crouch spam", "agents strafe behind chest-high crates and crouch at random: the head "
                 "drops", {"layout": "boxes", "behavior": "crouch_spam", "bots": 2}),
    _scene_block("window_pop", "Window pops", "heads pop up in windows at different heights for a moment",
                 {"layout": "windows", "behavior": "still", "bots": 1, "lifetime_ms": 900}),
    _scene_block("stair_heights", "Stairs", "agents standing on platforms from the floor to 4.5 m: flick to the "
                 "right height", {"layout": "heights", "behavior": "still", "bots": 2}),
    _scene_block("pokeball_frenzy", "Ball frenzy", "four big bouncing balls all over a wide yard: one click each, "
                 "as fast as you can (speed)", {"layout": "arena", "model": "ball", "behavior": "bounce", "bots": 4}),
    _scene_block("pillar_runner", "Behind the pillars", "hold the fire on an agent running behind a row of pillars: "
                 "pick it up again in every gap", {"layout": "pillars", "behavior": "run_through", "bots": 1,
                                                    "interaction": "track"}),
    _scene_block("dm_crowd", "Mini deathmatch", "three agents strafing over a yard with crates, near and far: pick, "
                 "kill, next", {"layout": "arena", "behavior": "adad", "bots": 3}),
    _scene_block("stair_strafers", "Strafers on the stairs", "agents strafing on platforms at different heights: "
                 "flick to the right height and catch the strafe", {"layout": "heights", "behavior": "adad", "bots": 2,
                                                                    "headshot_only": True}),
    _scene_block("distance_ladder", "Distance ladder", "still heads down a hallway from near to far; misses cut the "
                 "score", {"layout": "corridor", "behavior": "still", "bots": 2, "headshot_only": True,
                           "scoring": "accuracy"}),
)
NAME_PT.update({"Wide swings": "Wide swings", "Jiggle at the edge": "Jiggle na quina", "ADAD duel": "Duelo ADAD",
                "Crouch spam": "Agacha-agacha", "Window pops": "Janelas", "Stairs": "Escadaria",
                "Ball frenzy": "Frenesi de bolas", "Behind the pillars": "Atrás das pilastras",
                "Mini deathmatch": "Mini deathmatch", "Distance ladder": "Escada de distância",
                "Strafers on the stairs": "Strafe na escadaria", "Your scene": "Sua cena"})
WHAT_PT.update({
    "wide_swings": "2–3 agentes fazem wide swing por uma abertura entre duas paredes na distância dos seus duelos: saem correndo, param e voltam",
    "wall_jiggle": "um agente faz jiggle peek na quina de uma parede: atire só quando a cabeça estiver para fora",
    "adad_duel": "um agente em ADAD a céu aberto na velocidade dos seus inimigos; só headshot conta",
    "crouch_duel": "agentes fazem strafe atrás de caixas na altura do peito e agacham ao acaso: a cabeça cai",
    "window_pop": "cabeças aparecem por um instante em janelas de alturas diferentes",
    "stair_heights": "agentes em plataformas do chão até 4,5 m: o flick tem que chegar na altura certa",
    "pokeball_frenzy": "quatro bolas grandes quicando por um pátio largo: um clique cada, o mais rápido possível (velocidade)",
    "pillar_runner": "segure o tiro num agente correndo atrás de pilastras: pegue-o de novo em cada vão",
    "dm_crowd": "três agentes em strafe num pátio com caixas, perto e longe: escolha, mate, próximo",
    "distance_ladder": "cabeças paradas num corredor, de perto a longe; errar reduz os pontos",
    "stair_strafers": "agentes em strafe em plataformas de alturas diferentes: o flick chega na altura certa e pega o strafe; só headshot",
})
BLOCKS = BLOCKS + SCENE_BLOCKS
# what the PLAYER reads in English when the block's own text (which the agent reads) has degrees
WHAT_EN = {
    "micro_static": "one tiny still target right next to the crosshair (a short adjustment); misses cut the score",
    "timed_flicks": "one still target far from the last that vanishes if you take too long (a bit over twice your reaction time)",
    "duel_flicks": "still heads where your enemies showed up in the match; they vanish if you take too long (about three reactions); misses cut the score",
    "far_stop": "one small still target far from the crosshair: the long flick has to stop exactly on it; misses cut the score",
}
BY_ID = {b.id: b for b in BLOCKS}
ROTATE_AFTER = 2  # a block in each of the player's last 2 composed drills must rest


def _shape(ph: dict) -> tuple:
    """The (target model, motion, interaction) of a built phase: no two alike in one drill."""
    sc = ph.get("scene")
    model = "sphere"
    if sc:
        prof = next(iter(sc["profiles"].values()))["char"]
        model = {"Humanoid": "agent", "Spheroid": "ball"}.get(prof["shape"], "head")
    n = ph.get("targets", 1)
    count = "one" if n <= 1 else "few" if n <= 3 else "many"
    size = "small" if ph.get("radiusDeg", 1) < 0.6 else "big"
    return (model, ph["motion"]["kind"], ph["interaction"], count, size, bool(ph.get("lifetimeMs")))


def signature(spec: dict) -> tuple:
    return tuple(p.get("block") for p in spec.get("phases") or [])


def recent_blocks(recent: list[dict] | None) -> list[list[str]]:
    """The blocks of the player's last composed drills, newest first (what the agent should rotate away from)."""
    return [list(signature(s)) for s in reversed((recent or [])[-NOVELTY_WINDOW:])]


class PlanError(ValueError):
    pass


def targets(gaps: list[dict] | None) -> list[str]:
    """The techniques a drill may attack, worst first: the player's gaps at or above 0.3
    with high or medium confidence (or, if none, the top three at or above 0.2)."""
    rows = sorted(gaps or [], key=lambda r: -r["gap"])
    out = [r["technique"] for r in rows if r["gap"] >= 0.3 and r.get("confidence") != "low"]
    if not out:
        out = [r["technique"] for r in rows if r["gap"] >= 0.2][:3]
    return out[:MAX_PHASES + 1]


def compose(duels: list[dict], plan: dict, recent: list[dict] | None = None,
            recording_ids: list[str] | None = None, gaps: list[dict] | None = None, level: float = 0.5,
            start_shift: float = 0.0, require_drawing: bool = False) -> dict:
    """Builds the composed ScenarioSpec from the agent's plan, or raises PlanError
    explaining what to change. plan = {name, blurb, phases: [{block, technique, why,
    inspired_by, seconds}]}. `gaps` (techniques.diagnose rows): the plan must follow
    THIS player's gaps, so two players with different hands get different drills."""
    phases = plan.get("phases") or []
    problems = []
    allowed = targets(gaps) if gaps is not None else []
    if allowed:
        techs = [p.get("technique") for p in phases]
        if phases and techs[0] != allowed[0]:
            problems.append(f"the first phase attacks the player's biggest gap: {allowed[0]!r} (got {techs[0]!r})")
        if len(set(techs)) != len(techs):
            problems.append("each phase attacks a different technique")
        off = [x for x in techs if x not in allowed]
        if off:
            problems.append(f"{off} are not among this player's gaps; use only {allowed}, biggest first")
        if len(phases) > len(allowed):
            problems.append(f"only {len(allowed)} gap(s) deserve a phase ({allowed}): use at most {len(allowed)} phase(s)")
    if require_drawing and phases and not any(
            isinstance(p.get("scene"), dict) and ("structures" in p["scene"] or "groups" in p["scene"]) for p in phases):
        problems.append("draw at least one phase yourself: a scene with your own structures and groups (start from "
                        "propose_layouts if you like, then change it, and check it with preview_scene)")
    if not (1 <= len(phases) <= MAX_PHASES):
        problems.append(f"the drill has 1 to {MAX_PHASES} phases (got {len(phases)})")
    for p in phases:
        if p.get("scene") is not None:
            sc = with_seed(p["scene"] if isinstance(p["scene"], dict) else {})
            p["scene"] = sc
            bad = scenes.check(sc)
            if bad:
                problems.append(f"scene: {'; '.join(bad)}")
            p["block"] = scenes.signature(sc)
    ids = [p.get("block") for p in phases]
    unknown = [b for b in ids if b not in BY_ID and not str(b).startswith("scene:")]
    if unknown:
        problems.append(f"unknown blocks: {unknown} (use {', '.join(BY_ID)})")
    if len(set(ids)) != len(ids):
        problems.append("each block only once")
    secs = [int(p.get("seconds") or 20) for p in phases]
    lo, hi = PHASE_S.get(len(phases), (10, 30))
    if any(not (lo <= s <= hi) for s in secs):
        problems.append(f"with {len(phases)} phase(s) each lasts {lo}–{hi} s (got {secs})")
    if sum(secs) > MAX_TOTAL_S:
        problems.append(f"the drill lasts at most {MAX_TOTAL_S} s (got {sum(secs)})")
    last = phases[-1] if phases else {}
    if isinstance(last.get("scene"), dict):
        last_transfer = scenes.is_transfer(last["scene"]) and scenes.moving_agents(last["scene"])
    else:
        last_transfer = bool(phases) and ids[-1] in BY_ID and BY_ID[ids[-1]].transfer
    if len(phases) > 1 and not last_transfer:
        transfer = [b.id for b in BLOCKS if b.transfer]
        problems.append("the last phase brings it back to the game: Valorant-like agents that MOVE (adad, wide_swing, "
                        "jiggle, crouch_spam, strafe_jump, run_through, approach) and that you click — your own scene "
                        f"or a transfer block ({', '.join(transfer)})")
    for p in phases:
        if isinstance(p.get("scene"), dict):
            tr = scenes.trains(p["scene"])
            if p.get("technique") not in tr:
                problems.append(f"this scene does not train {p.get('technique')!r} (it trains {', '.join(tr)}): "
                                "change its layout, behavior or options")
            continue
        b = BY_ID.get(p.get("block"))
        if b and p.get("technique") not in b.trains:
            problems.append(f"{b.id} does not train {p.get('technique')!r} (it trains {', '.join(b.trains)})")
        if not (p.get("why") or "").strip():
            problems.append(f"{p.get('block')}: say why, with the player's number")
    if not problems:
        recent_sigs = [signature(s) for s in (recent or [])[-NOVELTY_WINDOW:]]
        if tuple(ids) in recent_sigs:
            problems.append("the player already has this exact drill: change at least one block")
        last_ones = [set(sig) for sig in recent_sigs[-ROTATE_AFTER:]]
        if len(last_ones) == ROTATE_AFTER:
            tired = [b for b in ids if all(b in s for s in last_ones)]
            if tired:
                problems.append(f"{tired} were in each of the player's last {ROTATE_AFTER} drills: rotate to another "
                                "block or a scene that trains the same technique (vary the surface, keep the target)")
    if problems:
        raise PlanError("; ".join(problems))
    ds = [d for d in duels if d.get("flick_deg") is not None]
    if len(ds) < 4:
        raise PlanError(f"too few duels ({len(ds)}); record a longer match")

    ctx = context(ds, level, start_shift)
    built, rules = [], []
    for p, s in zip(phases, secs):
        if isinstance(p.get("scene"), dict):
            try:
                ph = scene_phase(ctx, p["scene"], (p.get("name") or "").strip()[:40] or "Your scene")
            except scenes.SceneError as e:
                raise PlanError(f"scene: {e}") from e
            what = ph.pop("rule")
            bid = p["block"]
        else:
            b = BY_ID[p["block"]]
            try:
                ph = b.build(ctx)
            except scenes.SceneError as e:
                raise PlanError(f"{b.id}: {e}") from e
            # a scene block's geometry is drawn anew each time: its rule describes this one
            what = ph.pop("rule", None) if b.scene else None
            what = what or t(WHAT_EN.get(b.id, b.what), WHAT_PT.get(b.id, b.what))
            bid = b.id
        if ph.get("scene"):
            ph["scene"]["timelimit"] = float(s)
        ph.update(durationMs=s * 1000, technique=p["technique"], why=p["why"].strip()[:200], block=bid,
                  inspired_by=(p.get("inspired_by") or "")[:80])
        built.append(ph)
        tech = t(techniques.BY_ID[p["technique"]].name.lower(), TECH_PT.get(p["technique"], p["technique"]))
        rules.append(f"{ph['name']} ({s} s, {tech}): {what}")
    shapes = [_shape(ph) for ph in built]
    if len(set(shapes)) != len(shapes):
        dup = next(x for x in shapes if shapes.count(x) > 1)
        raise PlanError(f"two phases have the same target and motion {dup}: vary the surface - another model "
                        "(sphere, agent, head, ball), motion or interaction")
    box = {"yaw": max(p["box"]["yaw"] for p in built), "pitch": max(p["box"]["pitch"] for p in built)}
    first = built[0]
    digest = hashlib.sha1(json.dumps([ids, secs, round(ctx.head_r, 2), round(ctx.strafe_speed, 1)]).encode()).hexdigest()[:8]
    inter = [p["interaction"] for p in built]
    category = "tracking" if inter.count("track") >= 2 else "switching" if "hold-kill" in inter else "clicking"
    return {
        "id": f"composto-{digest}",
        "family": "gerado",
        "name": (plan.get("name") or t("Made for you", "Feito para você")).strip()[:60],
        "category": category,
        "subcategory": t("Composed from your duels", "Montado a partir dos seus duelos"),
        "tier": "gerado",
        "adaptive": None,
        "durationMs": sum(secs) * 1000,
        "interaction": first["interaction"],
        "targets": first["targets"],
        "radiusDeg": first["radiusDeg"],
        "hpMs": first["hpMs"],
        "box": box,
        "minSpawnSepDeg": first["minSpawnSepDeg"],
        "motion": first["motion"],
        "voltaic": [],
        "blurb": (plan.get("blurb") or "").strip()[:300],
        "phases": built,
        "source": {
            "recordings": recording_ids or [],
            "duels": len(ds),
            "focus": "+".join(p["technique"] for p in phases),
            "focus_duels": len(ds),
            "rules": rules,
            "created_at": time.strftime("%Y-%m-%d %H:%M"),
        },
    }


def validate(spec: dict) -> list[str]:
    """The checks a composed scenario passes before it is saved."""
    problems = []
    for p in spec.get("phases") or []:
        ad = p.get("adaptive")
        # an adaptive radius starts big and its goal is the real head: check where it starts
        r = ad["start"] if ad and ad.get("param") == "radius" else p["radiusDeg"]
        if not ((0.1 if p.get("scene") else 0.2) <= r <= 3.5):
            problems.append(f"{p['name']}: radius {r}")
        speed = p["motion"].get("speed", 0)
        if speed > 140:
            problems.append(f"{p['name']}: speed {speed}")
        for o in (p.get("spawn") or {}).get("offsets") or []:
            if abs(o[0]) > p["box"]["yaw"] or abs(o[1]) > p["box"]["pitch"]:
                problems.append(f"{p['name']}: spawn point {o} outside the area")
                break
        if p.get("lifetimeMs") is not None and not (300 <= p["lifetimeMs"] <= 3000):
            problems.append(f"{p['name']}: lifetime {p['lifetimeMs']} ms")
    if spec.get("durationMs", 0) > MAX_TOTAL_S * 1000:
        problems.append("longer than 60 s")
    return problems


def blocks_card() -> list[dict]:
    """What the agent sees about the blocks."""
    return [{"block": b.id, "what": b.what, "trains": list(b.trains), "mechanics": list(b.mechanics),
             "transfer": b.transfer, **({"scene": b.scene} if b.scene else {})} for b in BLOCKS]
