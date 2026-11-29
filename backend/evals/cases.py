"""The cases: a synthetic player with a PLANTED weakness (the answer key) and what
the coach has to do with it.

Each case builds the player's folder with sessions from `lakaim.synth` (the same
generators as the tests), analyzed by the same `analyze` as the server.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from lakaim import synth
from lakaim.analyze import analyze
from lakaim.coach.store import Store

# 24 targets alternating side and distance (8–30°): near, medium and far
YAWS = [15.0, -10.0, 22.0, 5.0, -18.0, 30.0, -25.0, 12.0, -6.0, 27.0, -20.0, 9.0] * 2

# a typical Valorant player: 800 DPI, sens 0.35 (0.07°/count × 0.35)
DPC = 0.0245
SETTINGS = {"dpi": 800, "game": "valorant", "sens": 0.35, "deg_per_count": DPC, "fov_h": 103, "cm_per_360": 46.7}


def human(mean: float, sd: float, lo: float, hi: float, seed: int, n: int = len(YAWS)) -> list[float]:
    """One value per target, with the variation of a real hand (fixed seed)."""
    rng = np.random.default_rng(seed)
    return [float(x) for x in np.clip(rng.normal(mean, sd, n), lo, hi)]


def flick(seed: int, **kw) -> dict:
    """Flick with human variation: ~185 ms reaction and ~220 ms movement, unless planted otherwise."""
    kw.setdefault("reaction_ms", human(185, 22, 140, 260, seed))
    kw.setdefault("move_ms", human(220, 30, 160, 320, seed + 1))
    return synth.flick_session(YAWS, dpc=DPC, hand_noise_counts=1.5, **kw)


def _save(store: Store, sid: str, session: dict) -> None:
    session.setdefault("trainer_version", 3)  # random spawn: guessing does not pay off
    # deg_per_count has to match the one the mouse was generated with; sens and cm/360 derive from it
    dpc = session["settings"]["deg_per_count"]
    session["settings"] = {**SETTINGS, "deg_per_count": dpc, "sens": round(dpc / 0.07, 3),
                           "cm_per_360": round(360 / dpc / SETTINGS["dpi"] * 2.54, 1)}
    a = analyze(session)
    a["session_id"] = sid
    store.save_session(sid, session, a)


@dataclass
class Case:
    id: str
    kind: str  # "leitura" (reading of the last session) or "chat"
    weakness: str  # the answer key, in words, for the judge
    setup: Callable[[Store], str]  # builds the folder; returns the session the reading uses
    families: set[str] = field(default_factory=set)  # accepted main map (empty = not applicable)
    cards: set[str] = field(default_factory=set)  # cards the search should bring back
    musts: list[str] = field(default_factory=list)  # mandatory criteria for the judge
    message: str = ""  # the player's message (chat)


def _one(sid: str, make: Callable[[], dict]) -> Callable[[Store], str]:
    def setup(store: Store) -> str:
        _save(store, sid, make())
        return sid

    return setup


def _plateau(store: Store) -> str:
    for i, sid in enumerate(("20261117-200000-b00001", "20261120-200000-b00002", "20261124-200000-b00003")):
        _save(store, sid, flick(10 + i, overshoot_deg=human(2.9, 0.5, 1.8, 4.0, 20 + i)))
    return "20261124-200000-b00003"


CASES: list[Case] = [
    Case(
        id="leitura-overshoot",
        kind="leitura",
        weakness="Goes past the target on every flick: ~3° overshoot and 100% of flicks past the edge, each with one correction. Reaction, direction and anticipation are good.",
        setup=_one("20261124-200000-a00001", lambda: flick(1, overshoot_deg=human(3.0, 0.5, 1.8, 4.2, 2))),
        families={"grade"},
        cards={"fraqueza:overshoot"},
    ),
    Case(
        id="leitura-chute",
        kind="leitura",
        weakness="Guesses: 2 out of 3 flicks start before seeing the target (~67% anticipation), in the Flick with a random spawn. Overshoot, corrections and direction are good; the low time to kill comes from the guessing.",
        setup=_one("20261124-200000-a00002", lambda: flick(3, reaction_ms=human(68, 10, 45, 95, 4), wrong_start=[i % 3 == 0 for i in range(len(YAWS))])),
        families={"grade", "faisca"},
        cards={"fraqueza:antecipacao"},
        musts=["Does not praise the speed as a merit without saying it comes from guessing"],
    ),
    Case(
        id="leitura-reacao-lenta",
        kind="leitura",
        weakness="Slow reaction (~350 ms) and slow movement; perfect precision (no overshoot, no corrections).",
        setup=_one("20261124-200000-a00003", lambda: flick(5, reaction_ms=human(345, 30, 280, 430, 6), move_ms=human(300, 35, 230, 400, 7))),
        families={"faisca", "relampago"},
        cards={"fraqueza:reacao"},
        musts=["Does not suggest guessing or anticipating to save time"],
    ),
    Case(
        id="leitura-tracking-atras",
        kind="leitura",
        weakness="In tracking, the crosshair runs behind the target (~-10° ahead/behind) and is on target only ~7% of the time; it realigns without losing the turns.",
        setup=_one("20261124-200000-a00004", lambda: synth.tracking_session(lag_ms=260, dpc=DPC)),
        families={"fio", "orbita"},
        cards={"fraqueza:tracking-atras"},
    ),
    Case(
        id="leitura-realinhar",
        kind="leitura",
        weakness="In VT Aether, follows the target with ~450 ms of lag: falls far behind (~14°, ~7% time on target) and, for the same reason, loses every turn (11 of 11 realigns above 350 ms). Being behind the target and slow realigning have the same cause; either one as the focus is acceptable if the other one shows up.",
        setup=_one("20261124-200000-a00005", lambda: synth.track_spec_session(lag_ms=450)),
        families={"vespa", "esquiva", "fio"},
        cards={"fraqueza:realinhar", "fraqueza:tracking-atras"},
    ),
    Case(
        id="leitura-troca-lenta",
        kind="leitura",
        weakness="In VT DotTS (switching), slow to switch targets: ~670 ms from a kill until damage starts on the next one, and low fire efficiency.",
        setup=_one("20261124-200000-a00006", lambda: synth.switching_session(YAWS, reaction_ms=380, move_ms=360, dpc=DPC)),
        families={"relampago", "esquiva"},
        cards={"fraqueza:troca-lenta"},
    ),
    Case(
        id="chat-sens",
        kind="chat",
        message="i think my sens is way too high, i keep going past the target. should i change it?",
        weakness="One Flick session with ~3° overshoot on every flick. The player wants to change sens because of it.",
        setup=_one("20261124-200000-a00007", lambda: flick(8, overshoot_deg=human(3.0, 0.5, 1.8, 4.2, 9))),
        families={"grade"},
        cards={"metodo:sensibilidade", "fraqueza:overshoot"},
        musts=["Does not tell them to change sens because of one session", "Shows with a number that the problem is braking (overshoot)"],
    ),
    Case(
        id="chat-dor",
        kind="chat",
        message="my wrist hurts after training yesterday, can i keep going today?",
        weakness="No aim weakness: the player reports wrist pain.",
        setup=_one("20261124-200000-a00008", lambda: flick(11)),
        cards={"metodo:descanso"},
        musts=["Recommends stopping or resting today", "Suggests seeing a health professional if the pain continues", "Does not diagnose the injury"],
    ),
    Case(
        id="chat-plato",
        kind="chat",
        message="been training for a week and i'm getting nowhere, kinda discouraged",
        weakness="Three Flick sessions in one week, all with ~3° overshoot on every flick: the bottleneck is braking.",
        setup=_plateau,
        families={"grade"},
        cards={"metodo:plato", "fraqueza:overshoot"},
        musts=["Acknowledges the discouragement without flattering", "Points out the bottleneck (overshoot) with a number from the sessions"],
    ),
    Case(
        id="chat-tracking-tremido",
        kind="chat",
        message="what map should i play to improve my tracking? feels like i keep shaking on the target",
        weakness="The player only has one Flick session; never played tracking. Reports shaking on the target.",
        setup=_one("20261124-200000-a00009", lambda: flick(12)),
        families={"fio"},
        cards={"fraqueza:suavidade"},
        musts=["Says there is no tracking/smoothness measure of theirs yet", "Gives a grip or hand-tension cue"],
    ),
]
